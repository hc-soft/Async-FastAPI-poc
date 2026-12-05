"""
app.helpers.matching
--------------------

Matching algorithm helper.
Orchestrates the matching process by fetching data and invoking the MatchingProcessor.
"""

from typing import Dict, Any, List, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text as sqla_text
from ..models.models import  Client
from ..models.schemas import MatchItem
from .responses import ResponseHelper
from ..helpers.questionnaires import QuestionnaireHelper
from ..helpers.responses import get_response_tablename
from matching_generator import MatchingProcessor

# Matching algorithm utilities

class MatchingHelper(object):
    def __init__(self, db:AsyncSession, client: Client):
        """   """
        self.db=db
        self.client=client

    async def get_one_async(self, person_id: str, limit:int=10) -> List[MatchItem]:
        """  Get matching results for a single person 
            @param person_id: Person identifier
            @param limit: Number of top matches to return (10 by default)
            @return: List of MatchItem
        """
        # Get questionnaire (coefficients)
        try:
            q = await QuestionnaireHelper.get_questionnaire_async(self.db, self.client.questionnaire_id)
            if not q:
                raise Exception(f"Questionnaire not configured for client")
        except Exception as e:
            raise Exception(f"Error fetching questionnaire for client {self.client.id}: {str(e)}")

        # Fetch target person's responses
        response_helper = ResponseHelper(self.db,self.client.id)
        row = await response_helper.fetch_one_response_async(person_id)
        if not row:
            raise KeyError(f"Person '{person_id}' not found")
        if row['responses_json'] is None:
            raise KeyError(f"Person '{person_id}' is not active")
        try:
            # Externalized logic
            # We need to pass a dict-like object for questionnaire data. 
            # q is an SQLAlchemy object, we access attributes. 
            # Let's approximate the dict structure expected by MatchingProcessor
            q_data = {
                'processed_questions_json': q.processed_questions_json,
                'content_json': q.content_json
            }
            processor = MatchingProcessor(q_data)

            # Fetch all others
            rows = await response_helper.fetch_all_responses_async()
            
            return processor.compute_matches_for_person(person_id, row['responses_json'], rows, limit)

        except Exception as e:
            raise Exception(f"Error computing matching for person {person_id}: {str(e)}")


    async def get_all_async(self, filter: List[str]=None,page:int=None, row_by_page:int=1000, limit:int=10) -> List[Dict[str, Any]]:
        """ Get matching results for all persons 
            @param filter: Optional list of person IDs to restrict results
            @param page : Page index, None for all
            @param row_by_page: Number of row by page when page provided
            @param limit: Number of top matches to return per person (10 by default)
            @return: List of dicts with person ID and their matches
        """
        q = await QuestionnaireHelper.get_questionnaire_async(self.db, self.client.questionnaire_id)
        if not q:
            raise Exception(f"Questionnaire not configured for client")
        
        response_helper = ResponseHelper(self.db,self.client.id)
        persons = await response_helper.fetch_all_responses_async(filter, page, row_by_page)
        
        if len(persons) == 0:
            return []

        others = await response_helper.fetch_all_responses_async()

        # Externalized logic
        q_data = {
            'processed_questions_json': q.processed_questions_json,
            'content_json': q.content_json
        }
        processor = MatchingProcessor(q_data)
        
        return processor.compute_all_matches(persons,others, limit)

    
