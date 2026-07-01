
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

settings = get_settings()

# settings.database_url is "sqlite:///./school_erp.db" (sync-style URL, kept
# that way in .env for readability); translate to the async driver URL here.
ASYNC_DATABASE_URL = settings.database_url.replace("sqlite://", "sqlite+aiosqlite://", 1)

engine = create_async_engine(
    ASYNC_DATABASE_URL,
    echo=settings.environment == "development",   
    connect_args={"check_same_thread": False},     # needed for SQLite + async
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency — yields an async session, always closes it."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()