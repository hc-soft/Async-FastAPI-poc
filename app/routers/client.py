
"""
app.routers.client
------------------

Client (Tenant) management endpoints.
Handles creation, update, and retrieval of client configurations and API keys.
"""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import  AsyncSession
from ..helpers.auth import require_admin
from ..helpers.db import get_db
from ..models.models import Client
from ..helpers.responses import ensure_response_table_async
from ..helpers import get_client_async
from ..models.schemas import ClientPayload

router = APIRouter(prefix="/client", tags=["client"])

@router.get("/{client_id}", summary="Get client details by ID",include_in_schema=True,
        description="""**Get client details by ID**  
        
Use this endpoint to get the details of a client by ID.  
Need Admin Key
        """)
async def get_client_details(client_id: str,    
                        _admin: str = Depends(require_admin),
                            db: AsyncSession = Depends(get_db)):
        client = await get_client_async(db,client_id)
        if not client:
            raise HTTPException(status_code=404, detail="Client not found")
        return {
            "id": client.id,
            "client_name": client.client_name,
            "contact_email": client.contact_email,
            "questionnaire_id": client.questionnaire_id,
            "description": client.description,
            "created_at": client.created_at,
            "updated_at": client.updated_at,
            "key1_enabled": client.api_key1_enabled,
            "key1_expiration": client   .api_key1_expiration,
            "key2_enabled": client.api_key2_enabled,
            "key2_expiration": client.api_key2_expiration
        }

@router.post("", summary="Create or update a client",include_in_schema=True,
        description="""**Create or update a client**  
        
Use this endpoint to create or update a client.  
Need Admin Key
        """)
async def upsert_client(body: ClientPayload,
                        _admin: str = Depends(require_admin),
                        db: AsyncSession = Depends(get_db)):
    """ Create or update a client
        @param body: ClientPayload with client details
        @param _admin: Admin authentication (unused)
        @param db: Session
        @return: Status and tenant ID
    """
    try:
        # Upsert client
        if body.id:
            client = await get_client_async(db, body.id)
        else:
            client=None
        now = datetime.now(timezone.utc)
        if not client:
            client = Client(client_name=body.client_name,
                            contact_email=body.contact_email,
                            api_key1=body.api_key1 if body.api_key1 else "",
                            api_key2=body.api_key2 if body.api_key2 else "",
                            questionnaire_id=body.questionnaire_id if body.questionnaire_id else None,
                            description=body.description,
                            created_at=now,
                            updated_at=now)
            db.add(client)
        else:
            client.client_name = body.client_name
            client.contact_email = body.contact_email
            client.api_key1 = body.api_key1 or client.api_key1
            client.api_key2 = body.api_key2 or client.api_key2
            client.questionnaire_id = body.questionnaire_id or client.questionnaire_id
            client.description = body.description or client.description
            client.updated_at = now
        # enabled flags and expirations if provided
        if body.api_key1_enabled is not None:
            client.api_key1_enabled = body.api_key1_enabled
        if body.api_key2_enabled is not None:
            client.api_key2_enabled = body.api_key2_enabled
            
        # NOTE: Expirations expected as ISO strings; simple parse if provided
        from dateutil import parser as dateparser  # Not available by default; avoid using external pkg.
        # Fallback: store strings not parsed. To avoid extra deps, accept only YYYY-MM-DDTHH:MM:SSZ format.
        
        def parse_ts(s: str):
            """
            Accept 'YYYY-MM-DDTHH:MM:SS' or 'YYYY-MM-DDTHH:MM:SSZ' or with '+/-HH:MM'.
            Always returns timezone-aware (UTC) datetime.
            """
            try:
                # Normalise le 'Z' en '+00:00'
                s_norm = s.replace('Z', '+00:00')
                dt = datetime.fromisoformat(s_norm)
                if dt.tzinfo is None:
                    # Si pas d'offset fourni, on considère que c'est de l'UTC naif → on le marque UTC
                    dt = dt.replace(tzinfo=timezone.utc)
                else:
                    # Convertit toute timezone en UTC
                    dt = dt.astimezone(timezone.utc)
                return dt
            except Exception:
                return None

        if body.api_key1_expiration:
            ts = parse_ts(body.api_key1_expiration)
            if ts:
                client.api_key1_expiration = ts
        if body.api_key2_expiration:
            ts = parse_ts(body.api_key2_expiration)
            if ts:
                client.api_key2_expiration = ts
        await db.commit()
        await db.refresh(client) 
        # Ensure response table exists for this client - create it if not
        await ensure_response_table_async(db, client.id)

        return {"status": "ok", "client_id": client.id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error inserting/updating client: {e}")
