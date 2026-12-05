"""
app.models.models
-----------------

SQLAlchemy database models.
Defines the database schema for Clients, Questionnaires, Jobs, Parameters, and Responses.
"""

from sqlalchemy import Column, String, Boolean, TIMESTAMP, JSON, text, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class Client(Base):
    """  Client record """
    __tablename__ = 'clients'
    id = Column(Integer, primary_key=True )
    client_name = Column(String(255), nullable=False)
    contact_email = Column(String(255))
    api_key1 = Column(String(255))
    api_key1_expiration = Column(TIMESTAMP(timezone=True))
    api_key1_enabled = Column(Boolean, default=True)
    api_key2 = Column(String(255))
    api_key2_expiration = Column(TIMESTAMP(timezone=True))
    api_key2_enabled = Column(Boolean, default=True)
    questionnaire_id = Column(Integer)
    description = Column(String)
    created_at = Column(TIMESTAMP(timezone=True), server_default=text('NOW()'))
    updated_at = Column(TIMESTAMP(timezone=True), server_default=text('NOW()'))

class Questionnaire(Base):
    """  Questionnaire record """
    __tablename__ = 'questionnaires'
    id = Column(Integer, primary_key=True)
    version = Column(String(50), nullable=False)
    content_json = Column(JSONB, nullable=False)
    processed_questions_json = Column(JSONB)
    created_at = Column(TIMESTAMP(timezone=True), server_default=text('NOW()'))
    updated_at = Column(TIMESTAMP(timezone=True), server_default=text('NOW()'))

class Parameter(Base):
    """  Parameter record """
    __tablename__ = 'parameters'
    key = Column(String(100), primary_key=True)
    value = Column(String, nullable=False)
    updated_at = Column(TIMESTAMP(timezone=True), server_default=text('NOW()'))

class Job(Base):
    """  Background job record """
    __tablename__ = 'jobs'
    id = Column(String(100), primary_key=True)
    function_name = Column("function_name", String(30), nullable=False)
    payload = Column(JSONB)
    result = Column(JSONB)
    runtime_status = Column(String(10), nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=text('NOW()'))
    updated_at = Column(TIMESTAMP(timezone=True), server_default=text('NOW()'))
    completed_at = Column(TIMESTAMP(timezone=True))
    cancel = Column(Boolean, default=False)
    msg = Column(String(200))
    base_url = Column(String(200))


class ResponseRecord(Base):
    __tablename__ = "response"
    id = Column(String(100), primary_key=True)
    responses_json = Column(JSONB, nullable=True)
    processed_questions_json = Column(JSONB, nullable=True)
    created_at =Column(TIMESTAMP(timezone=True), server_default=text('NOW()'))
    updated_at = Column(TIMESTAMP(timezone=True), server_default=text('NOW()'))
    
    