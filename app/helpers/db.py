"""
app.helpers.db
--------------

Database connection and session management.
Configures AsyncSession for SQLAlchemy.
"""

import os
from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession,async_sessionmaker
from .config import settings


try:
    engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True, echo=False, future=True)
    SessionLocal = async_sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False, class_=AsyncSession)
except Exception as e:
    raise RuntimeError(f"Failed to connect to database : {e}") from e

# Dependency to get DB session in FastAPI
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    db: AsyncSession = SessionLocal()
    try:
        yield db
    finally:
        await db.close() 
