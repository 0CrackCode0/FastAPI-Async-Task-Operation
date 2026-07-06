"""
database.py
-----------
Sets up an ASYNC database connection using SQLAlchemy's asyncio engine.

Concept being demonstrated: Async Programming (asyncio)
Instead of blocking the whole server while waiting for a database query,
we use `async def` + `await` so the server can handle OTHER requests
while this one is waiting on the database (I/O-bound operation).
"""

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base

# SQLite here for simplicity - in production this would be Postgres/MySQL,
# but the async pattern stays the same.
DATABASE_URL = "sqlite+aiosqlite:///./tasks.db"

engine = create_async_engine(DATABASE_URL, echo=False)

# async_sessionmaker gives us a factory for async database sessions
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

Base = declarative_base()


async def init_db():
    """Create tables on startup. Runs once, asynchronously."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db():
    """
    Dependency function FastAPI calls for every request that needs a DB session.
    This is FastAPI's "Dependency Injection" pattern - very common in interviews.
    """
    async with AsyncSessionLocal() as session:
        yield session
