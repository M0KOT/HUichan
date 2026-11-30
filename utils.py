import base64
import hashlib
import re
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException, Request, UploadFile
from markupsafe import Markup, escape
from PIL import Image
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import board_cfg
from db import Ban

UPLOAD_DIR = Path("static/uploads")
THUMB_DIR = Path("static/thumbs")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
THUMB_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_TYPES = {
    # Картинки (для них создается превью через Pillow)
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/gif",
    "image/bmp",

    # Аудио (встроенный <audio> плеер)
    "audio/mpeg",       # .mp3
    "audio/mp3",        # .mp3 (в некоторых браузерах)
    "audio/ogg",        # .ogg, .oga
    "audio/wav",        # .wav
    "audio/x-wav",      # .wav
    "audio/flac",       # .flac
    "audio/x-flac",     # .flac
    "audio/aac",        # .aac
    "audio/mp4",        # .m4a
    "audio/x-m4a",      # .m4a
    "audio/webm",       # .weba

    # Видео (встроенный <video> плеер)
    "video/mp4",        # .mp4
    "video/webm",       # .webm
    "video/ogg",        # .ogv
    "video/quicktime",  # .mov
    "video/x-matroska", # .mkv
    "video/x-msvideo",  # .avi

    # Документы и текст (кнопка скачивания)
    "application/pdf",                                                          # .pdf
    "text/plain",                                                               # .txt, .log, .py, .md
    "text/csv",                                                                 # .csv
    "application/json",                                                         # .json
    "application/msword",                                                       # .doc
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # .docx
    "application/vnd.ms-excel",                                                 # .xls
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",        # .xlsx
    "application/rtf",                                                          # .rtf

    # Архивы и бинарные файлы (кнопка скачивания)
    "application/zip",                  # .zip
    "application/x-zip-compressed",     # .zip (Windows)
    "application/x-rar-compressed",     # .rar
    "application/vnd.rar",              # .rar
    "application/x-7z-compressed",      # .7z
    "application/x-tar",                # .tar
    "application/gzip",                 # .gz
}



async def save_attachment(file: UploadFile) -> dict:
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail=f"Формат {file.content_type} не поддерживается")

    content = await file.read()
    ext = Path(file.filename).suffix.lower()
    unique_name = f"{uuid.uuid4().hex}{ext}"

    orig_path = UPLOAD_DIR / unique_name
    orig_path.write_bytes(content)

    thumb_rel_path = None
    if file.content_type.startswith("image/"):
        thumb_path = THUMB_DIR / f"thumb_{unique_name}"
        with Image.open(orig_path) as img:
            img.thumbnail((200, 200))
            img.save(thumb_path)
        thumb_rel_path = f"thumbs/thumb_{unique_name}"

    return {
        "original_name": (file.filename or "file")[:255],
        "file_path": f"uploads/{unique_name}",
        "thumb_path": thumb_rel_path,
        "file_size": len(content),
        "mime_type": file.content_type,
    }


def get_ip_hash(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        client_ip = forwarded.split(",")[0].strip()
    else:
        client_ip = request.client.host if request.client else "127.0.0.1"

    raw = f"{client_ip}:{board_cfg['salt']}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


async def check_ban(db: AsyncSession, ip_hash: str, board_id: int) -> None:
    stmt = select(Ban).where(
        Ban.ip_hash == ip_hash,
        Ban.expires_at > datetime.now(),
        or_(Ban.board_id == None, Ban.board_id == board_id),
    )
    ban = (await db.execute(stmt)).scalar_one_or_none()
    if ban:
        until = ban.expires_at.strftime("%d.%m.%Y %H:%M")
        raise HTTPException(
            status_code=403,
            detail=f"Вы забанены до {until}. Причина: {ban.reason}",
        )


def parse_name_and_tripcode(raw_name: str) -> tuple[str, str | None]:
    clean_name = raw_name.strip()
    if "#" not in clean_name:
        return (clean_name or "Аноним"), None

    name_part, password = clean_name.split("#", 1)
    author_name = name_part.strip() or "Аноним"
    if not password:
        return author_name, None

    raw_hash = hashlib.sha256((password + board_cfg["salt"]).encode("utf-8")).digest()
    trip = "!" + base64.b64encode(raw_hash).decode("ascii")[:10]
    return author_name, trip


def render_single_attachment(att, inline: bool = False) -> str:
    url = f"/static/{att.file_path}"
    cls = "att-inline" if inline else "att-side"
    safe_name = escape(att.original_name)

    if att.mime_type.startswith("image/"):
        thumb = f"/static/{att.thumb_path}"
        return f'<a href="{url}" target="_blank" title="{safe_name}"><img src="{thumb}" class="{cls}" alt="{safe_name}"></a>'
    elif att.mime_type.startswith("audio/"):
        return f'<div class="{cls}"><small>🎵 {safe_name}</small><br><audio controls preload="none" src="{url}"></audio></div>'
    elif att.mime_type.startswith("video/"):
        return f'<div class="{cls}"><video controls preload="metadata" src="{url}" style="max-width: 320px;"></video></div>'
    else:
        size_kb = round(att.file_size / 1024, 1)
        return f'<div class="{cls}"><a href="{url}" download="{safe_name}" class="file-link">📎 {safe_name} ({size_kb} КБ)</a></div>'


def render_post_content(post) -> tuple[Markup, list]:
    attachments = post.attachments or []
    used_indices: set[int] = set()
    safe_text = str(escape(post.text))

    def replace_file(match: re.Match) -> str:
        idx = int(match.group(1)) - 1
        if 0 <= idx < len(attachments):
            used_indices.add(idx)
            return render_single_attachment(attachments[idx], inline=True)
        return match.group(0)

    # 1. Вставка вложений [file:1], [file:2]...
    safe_text = re.sub(r"\[file:(\d+)\]", replace_file, safe_text)

    # 2. Markdown + разметка имиджборда
    safe_text = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", safe_text)
    safe_text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe_text)
    safe_text = re.sub(r"\*(.+?)\*", r"<i>\1</i>", safe_text)
    safe_text = re.sub(r"~~(.+?)~~", r"<s>\1</s>", safe_text)
    safe_text = re.sub(r"\|\|(.+?)\|\|", r'<span class="spoiler">\1</span>', safe_text)
    safe_text = re.sub(r"&gt;&gt;(\d+)", r'<a href="#post-\1" class="quote-link">&gt;&gt;\1</a>', safe_text)
    safe_text = re.sub(r"(^|\n)(&gt;(?!&gt;).*)", r'\1<span class="greentext">\2</span>', safe_text)
    safe_text = safe_text.replace("\n", "<br>")

    # 3. Оставшиеся вложения, которые не вставили в текст
    leftover = [att for i, att in enumerate(attachments) if i not in used_indices]
    return Markup(safe_text), leftover