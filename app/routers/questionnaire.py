
"""
app.routers.questionnaire
-------------------------

Questionnaire management endpoints.
Handles retrieval and updates of questionnaire definitions (structure and content).
"""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from ..helpers.auth import require_admin, AuthContext, require_client, Client
from ..helpers.db import get_db
from ..models.models import Questionnaire
from ..models.schemas import QuestionnairePayload
from ..helpers.questionnaires import QuestionnaireHelper

router = APIRouter(prefix="/questionnaire", tags=["questionnaire"])

@router.get("/{questionnaire_id}", summary="Get questionnaire details by ID",include_in_schema=True,
        description="""**Get questionnaire details by ID**  
        
Use this endpoint to get the details of a questionnaire by ID.  
Need Admin Key
        """)
async def get_questionnaire(questionnaire_id: str,
                            _admin: str = Depends(require_admin),
                            db: AsyncSession = Depends(get_db)):
    """ Get questionnaire details by ID
        @param questionnaire_id: Questionnaire identifier
        @param _admin: Admin authentication (unused)
        @param db: AsyncSession
        @return: Questionnaire details
    """
    try:
        q = await QuestionnaireHelper.get_questionnaire_async(db,questionnaire_id)
        if not q:
            return {"error": "Questionnaire not found"}
        return {
            "id": q.id,
            "version": q.version,
            "content": q.content_json,
            "processed_questions": q.processed_questions_json,
            "created_at": q.created_at,
            "updated_at": q.updated_at,
            "content": q.content_json
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching questionnaire: {e}")

@router.get("/", summary="Get questionnaire details for client",include_in_schema=True,
        description="""**Get questionnaire details for client**  
        
Use this endpoint to get the details of a questionnaire for the authenticated client.  
Need Client Key
        """)
async def get_questionnaire(auth: AuthContext = Depends(require_client),
                            db: AsyncSession = Depends(get_db)):
    """ Get questionnaire details for the authenticated client
        @param auth: AuthContext with client info
        @param db: AsyncSession
        @return: Questionnaire details
    """
    client = auth.client
    if not client:
        raise HTTPException(status_code=404, detail="client not found")
    
    q =await QuestionnaireHelper.get_questionnaire_async(db,client.questionnaire_id, True)
    if not q:
        return {"error": f"Questionnaire '{client.questionnaire_id}' not found"}
    return {
        "id": q.id,
        "version": q.version,
        "content": q.content_json,
        "created_at": q.created_at,
        "updated_at": q.updated_at
    }
               

@router.post("",summary="Create or update a questionnaire",include_in_schema=True,
        description="""**Create or update a questionnaire**  
        
Use this endpoint to create or update a questionnaire.  
Need Admin Key

Questionnaire format is :
        
```json
{
  "questionnaire_id": 1,
  "version": "1.0",
  "questions": [
    {
      "id": 1,
      "code": "1",
      "label": "Favourite season",
      "values": [
        { "id": 1, "code": "1", "label": "Spring" },
        { "id": 2, "code": "2", "label": "Summer" }
      ]
    }
  ]
}
```
        """)
async def upsert_questionnaire(body: QuestionnairePayload,
                               _admin: str = Depends(require_admin),
                               db: AsyncSession = Depends(get_db)):
    """ Create or update a questionnaire
        @param body: QuestionnairePayload with questionnaire details
        @param _admin: Admin authentication (unused)
        @param db: AsyncSession
        @return: Status and questionnaire ID
    """
    try:
        qh = QuestionnaireHelper(db)
        now = datetime.now(timezone.utc)
        await qh.upsert_async(body.questionnaire_id, body.version, body, {}, now)
        return {"status": "ok", "questionnaire_id": body.questionnaire_id, "version": body.version}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error upserting questionnaire: {e}")

