# database.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from config import DATABASE_URL

engine = create_async_engine(DATABASE_URL, echo=False, future=True)
AsyncSessionLocal = sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
#bu bot bahodirov rozimurod tomonidan ishlab chiqilgan
async def init_db():
    """
    Create database tables. Call at startup.
    """
    from models import Base  # local import to avoid circular import at module load
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
