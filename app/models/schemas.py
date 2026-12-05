"""
app.models.schemas
------------------

Pydantic schemas.
Defines data validation models for API payloads and responses.
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any


class AnswerLight(BaseModel):
    """ Record of a single answer """
    q: int = Field(..., description="Question Id")
    r: int = Field(..., description="Value Id")
    
class PersonResponses(BaseModel):
    """ Person's responses to a questionnaire """
    id: str= Field(..., description="Id of Person")
    responses: Dict[str,str|int] = Field( ..., description="Map question_code -> answer_code. Keys '1'..'27', values 1..n.", 
            json_schema_extra={
            "examples": [
                               {"resp1": 1, "resp2": 3, "resp3": "YES"},
            ]
        })


# Responses
class SuccessResponseSingle(BaseModel):
    status: str= Field(..., description="Status of response 200 OK")
    id: str= Field(...,description="Id of person uploaded")
    duration: int = Field(..., description="Upload duration in second")

class SuccessResponseBatch(BaseModel):
    status: str= Field(...,description="Status of response = ok")
    count: int = Field(..., description="Number of row(s) inserted")
    duration: int = Field(..., description="Upload duration in second")

class AcceptedContent(BaseModel):
    runtime_status:str = Field(...,description="Status of runtime (Pending, PROGRESS,...)")
    urls:List[str] = Field(...,description="List of Job URL")

class AcceptedResponseAsync(BaseModel):
    status_code:int = Field(...,description="Accepted Code = 202")
    content:AcceptedContent = Field(..., description="Async informations")
#
# Job / Async
#
class JobStatusResponse(BaseModel):
    runtime_status:str = Field(...,description="Status of runtime (Pending, PROGRESS,...)")
    details:Dict = Field(...,description="Job Status informations")
    
class JobResultResponse(BaseModel):
    runtime_status:str = Field(...,description="Status of runtime (Pending, PROGRESS,...)")
    details:Dict = Field(...,description="Job Status informations")

#
# Responses
#    
class QuestionnaireUploadResponse(BaseModel):
    status:str = Field(...,description="Status of upload (ok)")
    questionnaire_id:int = Field(..., description="Id of Questionnaire")
    version: str=Field(...,description="Version of questionnaire uploaded") 
    
class ErrorResponse(BaseModel):
    status_code: int= Field(...,description="Status code of error = 400, 500")
    detail: str= Field(..., description="Error message")


class BatchRequest(BaseModel):
    """  Batch request payload """
    ids: Optional[List[str]] = Field(None,description="List of Id to filter")
    page:Optional[int] = Field(None, description="Page index")
    row_by_page:Optional[int]=Field(1000, description="Number of rows per page")

#
# Questionnaire
#
class QuestionValueItem(BaseModel):
    """  Question value info """
    id:Optional[int]= Field(None,description="Id of Value")
    code:Optional[str]= Field(None,description="Code of Value")
    label:Optional[str]=Field(None,description="Label of value")
    weight:Optional[float] = Field(None,description="Optional weight (private, hidden from clients)")

class QuestionItem(BaseModel):
    """  Question item info """
    id:int= Field(...,description="Id of Question")
    code:str= Field(...,description="Code of Question")
    label:str=Field(...,description="Label of question")
    weight:Optional[float] = Field(None,description="Optional weight (private, hidden from clients)")
    values: List[QuestionValueItem] = Field(...,description="List of possible values")


class QuestionnairePayload(BaseModel):
    """  Questionnaire payload """
    questionnaire_id: int = Field(...,description="Id of questionnaire, as used in Client")
    version: str = Field(...,description="Version of questionnaire")
    questions: List[QuestionItem] = Field(...,description="List of questions")

#
# Client
#
class ClientPayload(BaseModel):
    """  Client payload """
    id: Optional[int] = Field(None, description="Id of client")
    client_name: str = Field(...,description="Name of client")
    contact_email: Optional[str] = Field(None,description="Email of client contact")
    api_key1: Optional[str] = Field(None,description="First API Key")
    api_key1_expiration: Optional[str] = Field(None,description="Expiration date of First API Key ('YYYY-MM-DDTHH:MM:SS')")
    api_key1_enabled: Optional[bool] = Field(True, description="Enable/Disable First API Key")
    api_key2: Optional[str] = Field(None,description="Second API Key")
    api_key2_expiration: Optional[str] = Field(None,description="Expiration date of Second API Key ('YYYY-MM-DDTHH:MM:SS')")
    api_key2_enabled: Optional[bool] = Field(True, description="Enable/Disable Second API Key")
    questionnaire_id: Optional[int] = Field(None, description="Id of questionnaire to use for the client")
    description: Optional[str] = Field(None, description="Description, Comment for the client")

#
# Matching
#
class MatchItem(BaseModel):
    """  Single match item """
    id: str
    score: float
    explanations: List[str]
    breakdown: Dict[str, float]

class MatchResult(BaseModel):
    """  Match result for a single person """
    id: str
    matches: List[MatchItem]
    duration: float

class BatchMatchResult(BaseModel):
    """ Batch match results """
    matches: List[MatchResult]
    duration: float
    count:int

#
# Health
#
class HealthResponse(BaseModel):
    """ Health check response """
    status: str
    version: str
    environment: str
