from datetime import datetime
from typing import AsyncGenerator
from sqlalchemy import String, Text, ForeignKey, Index, func, URL
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from config import DATABASE_URL

engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Boards(Base):
    __tablename__ = "boards"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(32), unique=True, index=True)  # Например: "b", "tech"
    name: Mapped[str] = mapped_column(String(255))
    opened: Mapped[bool] = mapped_column(default=False)

    threads: Mapped[list["Threads"]] = relationship(
        back_populates="board", cascade="all, delete-orphan"
    )
    bans: Mapped[list["Ban"]] = relationship(
        back_populates="board", cascade="all, delete-orphan"
    )


class Threads(Base):
    __tablename__ = "threads"

    id: Mapped[int] = mapped_column(primary_key=True)
    board_id: Mapped[int] = mapped_column(ForeignKey("boards.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))
    archived: Mapped[bool] = mapped_column(default=False)
    pinned: Mapped[bool] = mapped_column(default=False)
    
    # Отдельное поле для поднятия треда (не сбивается при закреплении)
    bumped_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )

    board: Mapped["Boards"] = relationship(back_populates="threads")
    posts: Mapped[list["Posts"]] = relationship(
        back_populates="thread", cascade="all, delete-orphan",
        order_by="Posts.id",
    )

    # Составной индекс для быстрой сортировки тредов на главной странице доски
    __table_args__ = (
        Index("ix_board_pinned_bumped", "board_id", "pinned", "bumped_at"),
    )


class Posts(Base):
    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    thread_id: Mapped[int] = mapped_column(ForeignKey("threads.id", ondelete="CASCADE"))
    head: Mapped[str | None] = mapped_column(String(255), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(String(128), default="Аноним")
    tripcode: Mapped[str | None] = mapped_column(String(100), nullable=True)
    ip_hash: Mapped[str] = mapped_column(String(64), index=True)
    poster_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_op: Mapped[bool] = mapped_column(default=False)
    is_sage: Mapped[bool] = mapped_column(default=False)
    capcode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    create_time: Mapped[datetime] = mapped_column(server_default=func.now())

    thread: Mapped["Threads"] = relationship(back_populates="posts")
    attachments: Mapped[list["Attachments"]] = relationship(
        back_populates="post",
        cascade="all, delete-orphan",
        order_by="Attachments.id",
    )


class Attachments(Base):
    __tablename__ = "attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    original_name: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(255))
    thumb_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_size: Mapped[int]
    mime_type: Mapped[str] = mapped_column(String(128))

    post: Mapped["Posts"] = relationship(back_populates="attachments")

class Ban(Base):
    __tablename__ = "bans"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Если NULL — бан глобальный на весь сайт; если указан ID — только на конкретную доску
    board_id: Mapped[int | None] = mapped_column(
        ForeignKey("boards.id", ondelete="CASCADE"), nullable=True
    )
    ip_hash: Mapped[str] = mapped_column(String(64), index=True)
    reason: Mapped[str] = mapped_column(String(255))
    expires_at: Mapped[datetime]

    board: Mapped["Boards | None"] = relationship(back_populates="bans")


class Moderator(Base):
    __tablename__ = "moderators"

    id: Mapped[int] = mapped_column(primary_key=True)
    tripcode_hash: Mapped[str] = mapped_column(String(128), unique=True)
    role: Mapped[str] = mapped_column(String(20))  # "janitor", "mod", "admin"


# --- Функции управления БД ---

async def init_db() -> None:
    """Создает все таблицы при запуске приложения."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all, checkfirst=True)


async def close_db() -> None:
    """Закрывает пул соединений при остановке сервера."""
    await engine.dispose()


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Зависимость (Depends) для получения сессии в роутах FastAPI."""
    async with async_session() as session:
        yield session
