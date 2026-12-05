
"""
app.helpers.auth
----------------

Authentication helpers and dependencies.
Provides functions for validating client and admin credentials.
"""

import re
from datetime import datetime,timezone
from fastapi import Header, HTTPException, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from .db import get_db
from ..models.models import Client, Parameter
from . import get_client_async

client_ID_PATTERN = re.compile(r'^[A-Za-z0-9_-]{1,100}$')

class AuthContext:
    """ Authentication context containing client info """
    def __init__(self, client_id: str, client: Client):
        """  Initialize AuthContext 
            @param client_id: Client identifier
            @param client: Client object
        """
        self.client_id = client_id
        self.client = client

async def require_client(x_client_id: str = Header(..., alias="X-client-ID", description="Id of client"),
                         x_api_key: str = Header(..., alias="X-API-Key", description="Client API Key"),
                         db: AsyncSession = Depends(get_db)) -> AuthContext:
    """ Authenticate client using client ID and API key
        @param x_client_id: Client identifier from header
        @param x_api_key: API key from header
        @param db: AsyncSession
        @return: AuthContext with client info
    """
    # Validate client id format to prevent SQL injection in dynamic table names
    try:
        if not client_ID_PATTERN.match(x_client_id or ""):
            raise HTTPException(status_code=400, detail="Invalid client id format")

        client = await get_client_async(db,x_client_id)
        if not client:
            raise HTTPException(status_code=401, detail="Unknown client")

        now = datetime.now(timezone.utc)
        valid = False
        if client.api_key1 and client.api_key1_enabled and (client.api_key1_expiration is None or client.api_key1_expiration > now):
            if x_api_key == client.api_key1:
                valid = True
        if not valid and client.api_key2 and client.api_key2_enabled and (client.api_key2_expiration is None or client.api_key2_expiration > now):
            if x_api_key == client.api_key2:
                valid = True
        if not valid:
            raise HTTPException(status_code=401, detail="Invalid or expired API key")

        return AuthContext(client_id=x_client_id, client=client)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Authentication error : {e}")

async def require_admin(x_admin_key: str = Header(..., alias="X-Admin-Key", description="Key for Admin operations"),
                        db: AsyncSession = Depends(get_db)) -> str:
    """ Authenticate admin using admin key
        @param x_admin_key: Admin key from header
        @param db: AsyncSession
        @return: Admin key if valid
    """
    smt = select(Parameter).where(Parameter.key.in_ (('admin_key_1', 'admin_key_2', 'admin_key')) )
    param = await db.execute(smt)
    keys = param.scalars().all()
    if keys:
        for key in keys:
            if x_admin_key == key.value:
                return x_admin_key            
    else:        
        raise HTTPException(status_code=500, detail="Admin key not configured")
    raise HTTPException(status_code=401, detail="Invalid admin key")
    
