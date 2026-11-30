from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import board_cfg
from db import Attachments, Ban, Boards, Posts, Threads, close_db, get_session, init_db
from utils import (
    check_ban,
    get_ip_hash,
    parse_name_and_tripcode,
    render_post_content,
    render_single_attachment,
    save_attachment,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield
    await close_db()


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")
templates.env.globals["render_post"] = render_post_content
templates.env.globals["render_att"] = render_single_attachment


# --- Зависимости (Depends) ---

async def get_open_boards(db: AsyncSession = Depends(get_session)) -> list[Boards]:
    stmt = select(Boards).where(Boards.opened == True).order_by(Boards.id)
    result = await db.execute(stmt)
    return list(result.scalars().all())


def is_moderator(mod_token: str | None = Cookie(default=None)) -> bool:
    return mod_token == board_cfg["mod_password"]


async def get_board_or_404(db: AsyncSession, board_slug: str, is_mod: bool) -> Boards:
    stmt = select(Boards).where(Boards.slug == board_slug)
    if not is_mod:
        stmt = stmt.where(Boards.opened == True)
    board = (await db.execute(stmt)).scalar_one_or_none()
    if not board:
        raise HTTPException(status_code=404, detail="Доска не найдена или закрыта")
    return board


# --- Модерация: вход, выход, управление досками, тредами, постами и банами ---

@app.get("/mod/login", response_class=HTMLResponse)
async def mod_login_page():
    return """
    <!DOCTYPE html>
    <html lang="ru">
    <head><meta charset="UTF-8"><title>Вход для модераторов</title></head>
    <body style="font-family: Arial; background: #EEF2FF; padding: 40px;">
        <form action="/mod/login" method="post" style="background: #D6DAF0; padding: 20px; max-width: 300px; margin: auto; border: 1px solid #B7C5D9;">
            <h3>Панель модератора</h3>
            <input type="password" name="password" placeholder="Пароль" required style="width: 100%; margin-bottom: 10px; padding: 5px; box-sizing: border-box;">
            <button type="submit">Войти</button>
            <a href="/" style="margin-left: 10px; font-size: 13px;">На главную</a>
        </form>
    </body>
    </html>
    """


@app.post("/mod/login")
async def mod_login(password: str = Form(...)):
    if password != board_cfg["mod_password"]:
        raise HTTPException(status_code=403, detail="Неверный пароль модератора")

    response = RedirectResponse(url="/", status_code=303)
    response.set_cookie(key="mod_token", value=password, httponly=True)
    return response


@app.get("/mod/logout")
async def mod_logout():
    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie(key="mod_token")
    return response


@app.post("/mod/create_board")
async def mod_create_board(
    slug: str = Form(...),
    name: str = Form(...),
    opened: bool = Form(False),
    db: AsyncSession = Depends(get_session),
    is_mod: bool = Depends(is_moderator),
):
    if not is_mod:
        raise HTTPException(status_code=403, detail="Доступ запрещен")

    clean_slug = slug.strip().lower().strip("/")
    exists = (await db.execute(select(Boards).where(Boards.slug == clean_slug))).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=400, detail="Доска с таким адресом уже существует")

    db.add(Boards(slug=clean_slug, name=name.strip(), opened=opened))
    await db.commit()
    return RedirectResponse(url="/", status_code=303)


@app.post("/mod/toggle_board/{board_id}")
async def mod_toggle_board(
    board_id: int,
    db: AsyncSession = Depends(get_session),
    is_mod: bool = Depends(is_moderator),
):
    if not is_mod:
        raise HTTPException(status_code=403, detail="Доступ запрещен")

    board = (await db.execute(select(Boards).where(Boards.id == board_id))).scalar_one_or_none()
    if not board:
        raise HTTPException(status_code=404, detail="Доска не найдена")

    board.opened = not board.opened
    await db.commit()
    return RedirectResponse(url="/", status_code=303)


@app.post("/mod/delete_board/{board_id}")
async def mod_delete_board(
    board_id: int,
    db: AsyncSession = Depends(get_session),
    is_mod: bool = Depends(is_moderator),
):
    if not is_mod:
        raise HTTPException(status_code=403, detail="Доступ запрещен")

    board = (await db.execute(select(Boards).where(Boards.id == board_id))).scalar_one_or_none()
    if board:
        await db.delete(board)
        await db.commit()
    return RedirectResponse(url="/", status_code=303)


@app.post("/mod/toggle_pin/{thread_id}")
async def mod_toggle_pin(
    request: Request,
    thread_id: int,
    db: AsyncSession = Depends(get_session),
    is_mod: bool = Depends(is_moderator),
):
    if not is_mod:
        raise HTTPException(status_code=403, detail="Доступ запрещен")

    thread = (await db.execute(select(Threads).where(Threads.id == thread_id))).scalar_one_or_none()
    if not thread:
        raise HTTPException(status_code=404, detail="Тред не найден")

    thread.pinned = not thread.pinned
    await db.commit()
    return RedirectResponse(url=request.headers.get("referer") or "/", status_code=303)


@app.post("/mod/toggle_archive/{thread_id}")
async def mod_toggle_archive(
    request: Request,
    thread_id: int,
    db: AsyncSession = Depends(get_session),
    is_mod: bool = Depends(is_moderator),
):
    if not is_mod:
        raise HTTPException(status_code=403, detail="Доступ запрещен")

    thread = (await db.execute(select(Threads).where(Threads.id == thread_id))).scalar_one_or_none()
    if not thread:
        raise HTTPException(status_code=404, detail="Тред не найден")

    thread.archived = not thread.archived
    await db.commit()
    return RedirectResponse(url=request.headers.get("referer") or "/", status_code=303)


@app.post("/mod/delete_post/{post_id}")
async def mod_delete_post(
    request: Request,
    post_id: int,
    db: AsyncSession = Depends(get_session),
    is_mod: bool = Depends(is_moderator),
):
    if not is_mod:
        raise HTTPException(status_code=403, detail="Доступ запрещен")

    stmt = select(Posts).where(Posts.id == post_id).options(selectinload(Posts.thread))
    post = (await db.execute(stmt)).scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="Пост не найден")

    board_id = post.thread.board_id
    if post.is_op:
        await db.delete(post.thread)
        await db.commit()
        board = (await db.execute(select(Boards).where(Boards.id == board_id))).scalar_one_or_none()
        return RedirectResponse(url=f"/{board.slug}/" if board else "/", status_code=303)

    await db.delete(post)
    await db.commit()
    return RedirectResponse(url=request.headers.get("referer") or "/", status_code=303)


@app.post("/mod/ban/{post_id}")
async def mod_ban_user(
    request: Request,
    post_id: int,
    reason: str = Form(...),
    hours: int = Form(24),
    is_global: bool = Form(False),
    db: AsyncSession = Depends(get_session),
    is_mod: bool = Depends(is_moderator),
):
    if not is_mod:
        raise HTTPException(status_code=403, detail="Доступ запрещен")

    stmt = select(Posts).where(Posts.id == post_id).options(selectinload(Posts.thread))
    post = (await db.execute(stmt)).scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="Пост не найден")

    ban = Ban(
        board_id=None if is_global else post.thread.board_id,
        ip_hash=post.ip_hash,
        reason=reason.strip() or "Нарушение правил",
        expires_at=datetime.now() + timedelta(hours=hours),
    )
    db.add(ban)
    await db.commit()

    return RedirectResponse(url=request.headers.get("referer") or "/", status_code=303)


@app.get("/mod/bans", response_class=HTMLResponse)
async def mod_bans_page(
    request: Request,
    db: AsyncSession = Depends(get_session),
    all_boards: list[Boards] = Depends(get_open_boards),
    is_mod: bool = Depends(is_moderator),
):
    if not is_mod:
        raise HTTPException(status_code=403, detail="Доступ запрещен")

    stmt = (
        select(Ban)
        .where(Ban.expires_at > datetime.now())
        .order_by(desc(Ban.id))
        .options(selectinload(Ban.board))
    )
    bans = list((await db.execute(stmt)).scalars().all())

    return templates.TemplateResponse(
        request=request,
        name="bans.html",
        context={"all_boards": all_boards, "bans": bans, "is_mod": is_mod},
    )


@app.post("/mod/unban/{ban_id}")
async def mod_unban(
    ban_id: int,
    db: AsyncSession = Depends(get_session),
    is_mod: bool = Depends(is_moderator),
):
    if not is_mod:
        raise HTTPException(status_code=403, detail="Доступ запрещен")

    ban = (await db.execute(select(Ban).where(Ban.id == ban_id))).scalar_one_or_none()
    if ban:
        await db.delete(ban)
        await db.commit()
    return RedirectResponse(url="/mod/bans", status_code=303)


# --- Основные роуты имиджборда ---

@app.get("/", response_class=HTMLResponse)
async def index(
    request: Request,
    db: AsyncSession = Depends(get_session),
    all_boards: list[Boards] = Depends(get_open_boards),
    is_mod: bool = Depends(is_moderator),
):
    if is_mod:
        manage_boards = list((await db.execute(select(Boards).order_by(Boards.id))).scalars().all())
    else:
        manage_boards = all_boards

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "all_boards": all_boards,
            "manage_boards": manage_boards,
            "is_mod": is_mod,
        },
    )


@app.get("/{board_slug}/", response_class=HTMLResponse)
async def view_board(
    request: Request,
    board_slug: str,
    db: AsyncSession = Depends(get_session),
    all_boards: list[Boards] = Depends(get_open_boards),
    is_mod: bool = Depends(is_moderator),
):
    board = await get_board_or_404(db, board_slug, is_mod)
    threads_stmt = (
        select(Threads)
        .where(Threads.board_id == board.id)
        .order_by(desc(Threads.pinned), desc(Threads.bumped_at), desc(Threads.id))
        .options(selectinload(Threads.posts).selectinload(Posts.attachments))
    )
    threads = list((await db.execute(threads_stmt)).scalars().all())
    return templates.TemplateResponse(
        request=request,
        name="board.html",
        context={
            "all_boards": all_boards,
            "board": board,
            "threads": threads,
            "is_mod": is_mod,
        },
    )


@app.post("/{board_slug}/create_thread")
async def create_thread(
    request: Request,
    board_slug: str,
    db: AsyncSession = Depends(get_session),
    is_mod: bool = Depends(is_moderator),
    name: str = Form("Аноним"),
    files: list[UploadFile] = File(default=[]),
    head: str | None = Form(None),
    text: str = Form(...),
):
    board = await get_board_or_404(db, board_slug, is_mod)
    user_ip_hash = get_ip_hash(request)
    await check_ban(db, user_ip_hash, board.id)

    valid_files = [f for f in files if f.filename]
    if len(valid_files) > board_cfg["max_files_per_post"]:
        raise HTTPException(
            status_code=400,
            detail=f"Максимум {board_cfg['max_files_per_post']} файла(ов) на пост",
        )

    author_name, tripcode = parse_name_and_tripcode(name)
    thread_title = (head.strip() if head else "") or text[:30]

    thread = Threads(board_id=board.id, name=thread_title)
    post = Posts(
        thread=thread,
        head=head,
        text=text,
        name=author_name,
        tripcode=tripcode,
        ip_hash=user_ip_hash,
        is_op=True,
    )

    for file in valid_files:
        file_data = await save_attachment(file)
        db.add(Attachments(post=post, **file_data))

    db.add(thread)
    db.add(post)
    await db.commit()
    return RedirectResponse(url=f"/{board_slug}/", status_code=303)


@app.get("/{board_slug}/thread/{thread_id}", response_class=HTMLResponse)
async def view_thread(
    request: Request,
    board_slug: str,
    thread_id: int,
    db: AsyncSession = Depends(get_session),
    all_boards: list[Boards] = Depends(get_open_boards),
    is_mod: bool = Depends(is_moderator),
):
    board = await get_board_or_404(db, board_slug, is_mod)
    stmt = (
        select(Threads)
        .where(Threads.id == thread_id, Threads.board_id == board.id)
        .options(selectinload(Threads.posts).selectinload(Posts.attachments))
    )
    thread = (await db.execute(stmt)).scalar_one_or_none()
    if not thread:
        raise HTTPException(status_code=404, detail="Тред не найден")

    return templates.TemplateResponse(
        request=request,
        name="thread.html",
        context={
            "all_boards": all_boards,
            "board": board,
            "thread": thread,
            "is_mod": is_mod,
        },
    )


@app.post("/{board_slug}/thread/{thread_id}/reply")
async def create_post(
    request: Request,
    board_slug: str,
    thread_id: int,
    db: AsyncSession = Depends(get_session),
    is_mod: bool = Depends(is_moderator),
    is_sage: bool = Form(False),
    files: list[UploadFile] = File(default=[]),
    name: str = Form("Аноним"),
    head: str | None = Form(None),
    text: str = Form(...),
):
    board = await get_board_or_404(db, board_slug, is_mod)
    user_ip_hash = get_ip_hash(request)
    await check_ban(db, user_ip_hash, board.id)

    stmt = select(Threads).where(Threads.id == thread_id, Threads.board_id == board.id)
    thread = (await db.execute(stmt)).scalar_one_or_none()
    if not thread:
        raise HTTPException(status_code=404, detail="Тред не найден")
    if thread.archived:
        raise HTTPException(status_code=403, detail="Тред в архиве")

    valid_files = [f for f in files if f.filename]
    if len(valid_files) > board_cfg["max_files_per_post"]:
        raise HTTPException(
            status_code=400,
            detail=f"Максимум {board_cfg['max_files_per_post']} файла(ов) на пост",
        )

    author_name, tripcode = parse_name_and_tripcode(name)
    post = Posts(
        thread_id=thread.id,
        head=head,
        text=text,
        name=author_name,
        tripcode=tripcode,
        ip_hash=user_ip_hash,
        is_op=False,
        is_sage=is_sage,
    )

    for file in valid_files:
        file_data = await save_attachment(file)
        db.add(Attachments(post=post, **file_data))

    db.add(post)

    count_stmt = select(func.count(Posts.id)).where(Posts.thread_id == thread.id)
    posts_count = (await db.execute(count_stmt)).scalar() or 0
    if not is_sage and posts_count < board_cfg["bump_limit"]:
        thread.bumped_at = func.now()

    await db.commit()
    return RedirectResponse(url=f"/{board_slug}/thread/{thread_id}", status_code=303)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)