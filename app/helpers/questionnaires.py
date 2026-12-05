"""
app.helpers.questionnaires
--------------------------

Questionnaire/Survey data access helper.
Handles fetching and upserting questionnaire schemas and content.
"""

from typing import Any, Dict, Optional, List
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text as sqla_text
from sqlalchemy import select
from fastapi.encoders import jsonable_encoder
from ..models.models import Questionnaire
from ..models.schemas import QuestionItem, QuestionnairePayload

class QuestionnaireHelper:
    def __init__(self, db:AsyncSession):
        """  Initialze Questionnaire Helper
            @param db : Database Session
        """
        self.db = db
        
    async def get_async(self, questionnaire_id: str | int) -> Optional[Questionnaire]:
        """ Get questionnaire by id 
            @param questionnaire_id: Questionnaire id
            @return: Questionnaire object
        """
        try:
            if isinstance(questionnaire_id, str):
                questionnaire_id = int(questionnaire_id)
            smt = select(Questionnaire).where(Questionnaire.id == questionnaire_id)
            result = await self.db.execute(smt)
            q = result.scalar_one_or_none()
            
            return q
        except Exception as e:
            raise Exception(f"Error fetching questionnaire {questionnaire_id}: {str(e)}")
        
    async def upsert_async(self, questionnaire_id: str, version: int, questions, processed, now) -> Questionnaire:
        """ Insert or update a questionnaire 
            @param questionnaire_id: Questionnaire identifier
            @param version: Questionnaire version
            @param content: Questionnaire content JSON
            @param processed: Processed questions JSON
            @param now: Current timestamp
            @return: Questionnaire object
        """
        now = datetime.now(timezone.utc)
        q = await self.get_async(questionnaire_id)
        #processed = self.build_processed_questions(questions)
        if not q:
            q = Questionnaire(id=questionnaire_id,
                            version=version,
                            content_json=jsonable_encoder(questions),
                            created_at=now,
                            updated_at=now)
            self.db.add(q)
        else:
            q.version = version
            q.content_json = jsonable_encoder(questions)
            q.updated_at = now
        await self.db.commit()
        return q
        

    async def get_questionnaire_async(db:AsyncSession, questionnaire_id: str, only_content:bool = False) -> Optional[Questionnaire]:
        """ Get questionnaire by id 
            @param db: AsyncSession
            @param questionnaire_id: Questionnaire id
            @param only_content: Only content
            @return: Questionnaire object
        """
        h=QuestionnaireHelper(db)
        if not only_content:
            return await h.get_async(questionnaire_id)
        else:
            content = await h.get_async(questionnaire_id)
            # Remove private fields (weights) from nodes recursively
            content.content_json = h.remove_private(content.content_json)        
            return content
        
    


    def remove_private(self, items: Any) -> Any:
        """
        Remove private fields ('weight') from nodes recursively.
        Returns a new structure without the private keys.
        """
        if isinstance(items, dict):
            return {
                k: self.remove_private(v)
                for k, v in items.items()
                if k not in ('weight',)
            }
        elif isinstance(items, list):
            return [self.remove_private(i) for i in items]
        return items
    
    def build_processed_questions(self,questions: List[QuestionItem]) -> Dict[str, Any]:
        """
        Pre-calculate any question structures needed at runtime.
        For now, we simply mirror the content and ensure default coefficients are present.
        Expected content format example:
        {
        "questions": [
            {"code": "Q1", "label": "...", "values": [{"code": "A", "label": "..", "coef": 1.0}, ...]},
            ...
        ]
        }
        """
        try:
            processed = {"questions": []}
            for q in questions:
                pq = {
                    "code": q.code,
                    "label": q.label,
                    "values": []
                }
                for v in q.values:
                    pv = {
                        "code": v.code,
                        "label": v.label,
                        "weight": float(v.weight if v.weight else 1.0)
                    }
                    pq['values'].append(pv)
                processed['questions'].append(pq)
            return processed
        except Exception as e:
            raise Exception(f"Error processing questionnaire content: {str(e)}")