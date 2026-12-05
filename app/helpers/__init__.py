# Utility to create per-client responses table if it does not exist
from sqlalchemy import text as sqla_text
from ..models.models import Client, Questionnaire
from .responses import get_response_tablename
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
__version__="1.0.1"

async def ensure_job_table_async(db):
    """ Ensure the job table exists 
        @param db: AsyncSession
    """
    table_name = f"jobs"
    create_sql = f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id VARCHAR(100) PRIMARY KEY,
        function VARCHAR(25) NOT NULL,
        message VARCHAR(100) NULL,
        payload JSONB NOT NULL,
        result JSONB,
        runtime_status VARCHAR(50) NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
        updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
        completed_at TIMESTAMP WITH TIME ZONE,
        cancel BOOLEAN DEFAULT FALSE
    );
    """
    await db.execute(sqla_text(create_sql))
    await db.commit()

async def get_client_async(db:AsyncSession, client_id: int | str) -> Client:
    """ Get client by id 
        @param db: AsyncSession
        @param client_id: Client id
        @return: Client object
    """
    try:
        if isinstance(client_id, str):
            client_id = int(client_id)
        smt = select(Client).where(Client.id == client_id)
        result = await db.execute(smt)
        return result.scalars().first()
    except Exception as e:
        raise Exception(f"Error fetching client {client_id}: {str(e)}")    
    

