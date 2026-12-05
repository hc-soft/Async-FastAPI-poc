"""
app.helpers.jobs
----------------

Google Cloud utility functions and Job management helper.
Handles job creation, status updates, and interaction with Cloud Tasks and Cloud Storage.
"""

import os, json, uuid
from typing import List, Dict, Any, Optional
from google.cloud import tasks_v2
from google.oauth2 import service_account
from sqlalchemy import text as sqla_text,select
from sqlalchemy.ext.asyncio import AsyncSession
from ..models.models import Job
from urllib.parse import quote
from fastapi import BackgroundTasks
import httpx

from .config import settings

class JobHelper:
    """ JobHelper class 
    
    Helper class for managing asynchronous jobs, including creation, status updates,
    and interaction with Google Cloud Tasks.
    """
    STATUS_PENDING = "PENDING"
    STATUS_RUNNING = "RUNNING"
    STATUS_SUCCESS = "SUCCESS"
    STATUS_ERROR = "ERROR"
    STATUS_RETRY = "RETRY"
    STATUS_CANCELLED = "CANCELED"
    
    
    def __init__(self, db: AsyncSession, base_url:str=None,function:str=None,worker_endpoint:str=None, job_id:str=None):
        """ Initialize JobHelper object 
            @param db: AsyncSession
            @param base_url: Base URL for job URLs
            @param function: Function name
            @param worker_endpoint: Worker endpoint
            @param job_id: Job ID
        """
        self.db=db
        self.base_url = base_url
        self.function=function
        if base_url and worker_endpoint:
            self.worker_endpoint=base_url+'/'+worker_endpoint
        else:
            self.worker_endpoint=None
        self._job_id = job_id if job_id else str(uuid.uuid4())
        try:
            credentials_json = settings.GOOGLE_APPLICATION_CREDENTIALS
            if not credentials_json and settings.ENV != "cloud":
                # Local without GCP credentials: async jobs run in-process (BackgroundTasks)
                self._tasks_client = None
            elif not credentials_json or credentials_json.lower().endswith(".json"):
                # Cloud Run service identity (ADC) or key file path
                self._tasks_client = tasks_v2.CloudTasksClient()
            else:
                credentials_info = json.loads(credentials_json)
                credentials = service_account.Credentials.from_service_account_info(credentials_info)

                self._tasks_client = tasks_v2.CloudTasksClient(credentials=credentials)
        except Exception as e:
            print(f"WARNING: Google Cloud Tasks Client not initialized (missing credentials?): {e}")
            self._tasks_client = None
        self._job=None
        
    def urls(self) -> dict:
        """ Generate job-related URLs """
        jid = quote(self.job_id, safe="")
        return {
            "id": self.job_id,
            "statusQueryGetUri": f"{self.base_url}/jobs/{jid}/status",
            "resultGetUri": f"{self.base_url}/jobs/{jid}/result",
            "terminatePostUri": f"{self.base_url}/jobs/{jid}/terminate",
            "purgePostUri": f"{self.base_url}/jobs/{jid}/purge",
        }

    @property
    def status_url(self)->str:
        """ Get job status URL """
        return self.urls()["statusQueryGetUri"]

    @property
    def job_id(self)->str:
        """ Get Job Id """
        return self._job_id

    @property
    def job(self)->Job:
        """ Get Job """
        return self._job
    
    @job.setter
    def job(self, value: Job):
        self._job = value


    @property
    def runtime_status(self) -> str:
        """ Get Job Runtime Status """
        if self.job:
            return self.job.runtime_status
        return JobHelper.STATUS_ERROR

    @property
    def status_code(self) -> int:
        """ Get HTTP Status Code based on runtime status """
        status = self.runtime_status
        if status == JobHelper.STATUS_SUCCESS:
            return 200
        elif status in [JobHelper.STATUS_PENDING, JobHelper.STATUS_RUNNING, JobHelper.STATUS_RETRY]:
            return 202
        elif status == JobHelper.STATUS_CANCELLED:
            return 410 # Gone
        else:
            return 500

    @property
    def tasks_client(self):
        return self._tasks_client

    async def create_job_async(self,payload: dict) -> str:
        """ Create a new job record with PENDING status 
            @param payload: Job payload
            @return job_id
        """
        try:
            # Insert or ignore
            sql = sqla_text(f"""
                INSERT INTO {Job.__tablename__} (id,function_name,payload,result,runtime_status,created_at,updated_at, base_url)
                VALUES (:id,:function,:payload,:result,:runtime_status, NOW(), NOW(), :base_url)
                ON CONFLICT (id) DO UPDATE SET
                    runtime_status = EXCLUDED.runtime_status,
                    result = EXCLUDED.result,
                    updated_at = NOW();
            """)
            await self.db.execute(sql, {
                'id': self.job_id, 'function':self.function, 'payload': json.dumps(payload),
                'runtime_status':JobHelper.STATUS_PENDING, 'result': None, 'base_url':self.base_url
                })
            await self.db.commit()
            self.job = await self.get_job_async()
            return self.job_id
        except Exception as e:
            raise Exception(f"Error creating job {self.function}.{self.job_id}: {str(e)}")

    
    def custom_serializer(obj):
        if hasattr(obj, '__dict__'):
            return obj.__dict__
        return str(obj)

    async def update_job_status_async(self,status:str,result:dict=None, message:str=None):
        """ Update job status 
            @param status: New status
            @param result: Result payload (optional)
            @param message: Message (optional)
        """
        try:    
            sql = sqla_text(f"""
                UPDATE {Job.__tablename__}
                SET runtime_status = :runtime_status,
                    result = COALESCE(:result, result),
                    msg = COALESCE(:message, msg),
                    updated_at = NOW(),
                    completed_at = CASE WHEN CAST(:runtime_status AS varchar) IN ('SUCCESS','FAILED','CANCELLED') THEN NOW() ELSE completed_at END
                WHERE id = :id""")
            
            await self.db.execute(sql, {
                'id': self.job_id,
                'runtime_status': status,
                'result': json.dumps(result, default=JobHelper.custom_serializer) if result is not None else None
                ,'message': message 
            })
            await self.db.commit()
        except Exception as e:
            print(f"Error updating job {self.job_id} status to {status}: {str(e)}")
            raise Exception(f"Error updating job {self.job_id} status to {status}: {str(e)}")

    async def get_job_async(self) -> Job:
        """ Get job by id 
            @return: Job object
        """
        try:
            smt = select(Job).where(Job.id == self.job_id)
            result = await self.db.execute(smt)
            return result.scalars().first()
        except Exception as e:
            raise Exception(f"Error fetching job {self.job_id}: {str(e)}")
        
    def is_runtime_status(self, status:List | str)->bool:
        if isinstance(status, str):
            return self.job.runtime_status.lower() == status.lower()
        elif isinstance(status, List):
            for s in status:
                if self.job.runtime_status.lower() == s.lower():
                    return True
            return False
        else:
            raise Exception("Bad Status Type, str or List[str] expected")

    @property
    def is_running(self) ->bool:
        return self.is_runtime_status([JobHelper.STATUS_PENDING, JobHelper.STATUS_RUNNING, JobHelper.STATUS_RETRY])
    
    @property
    def is_success(self) -> bool:
        return self.is_runtime_status(JobHelper.STATUS_SUCCESS)
    
    @property
    def is_error(self) -> bool:
        return self.is_runtime_status(JobHelper.STATUS_ERROR)

    @property
    def cancel(self)->bool:
        if self.job:
            return self.job.cancel
        return False

    

    async def cancel_job_async(self) -> bool:
        """ Mark job as cancelled 
            @return: True if job was updated
        """
        try:
            sql = sqla_text(f"""
                UPDATE {Job.__tablename__} SET cancel = TRUE, updated_at = NOW() WHERE id = :id AND runtime_status IN ('PENDING','RUNNING','RETRY')
            """)
            result =await self.db.execute(sql, {'id': self.job_id})
            await self.db.commit()
            return result.rowcount > 0
        except Exception as e:
            raise Exception(f"Error cancelling job {self.function}.{self.job_id}: {str(e)}")

    async def purge_job_async(self) -> bool:
        """ Delete job record from Jobs table
            @return: True if job was deleted
        """
        try:
            sql = sqla_text(f"""
                DELETE FROM {Job.__tablename__} WHERE id = :id
            """)
            result =await self.db.execute(sql, {'id': self.job_id})
            await self.db.commit()
            return result.rowcount > 0
        except Exception as e:
            raise Exception(f"Error purging job {self.function}.{self.job_id}: {str(e)}")

    async def trigger_worker_locally(self, payload: dict):
        """ Trigger worker locally using httpx """
        try:
             # Re-construct body 
             body = {"job_id": self.job_id, "payload": payload, "client_id": payload.get("client_id") if payload else None}
             
             headers = {"Content-Type": "application/json"}
             SECRET = os.environ.get("INTERNAL_SECRET", "")
             if SECRET:
                 headers["X-Internal-Secret"] = SECRET
                 
             async with httpx.AsyncClient() as client:
                 # Use a generous timeout for the worker to start processing
                 await client.post(self.worker_endpoint, json=body, headers=headers, timeout=10.0)
        except Exception as e:
             print(f"Error triggering local worker for job {self.job_id}: {e}")

    def enqueue_worker(self,payload: dict, background_tasks: BackgroundTasks = None):
        """ Enqueue a Cloud Task to process the job 
            @param job_id: Job identifier
            @param payload: Payload to send to worker
            @param base_url: Worker endpoint URL
            @return: Created Task object
        """
        try:
            # Get information from environment
            PROJECT = os.environ.get("GCP_PROJECT_ID", "local")
            LOCATION = os.environ.get("GCP_LOCATION", "us-central1")
            QUEUE = os.environ.get("TASKS_QUEUE", "default")
            #BASE_URL = base_url  #os.environ["CLOUD_RUN_BASE_URL"]
            SA_EMAIL = os.environ.get("TASKS_SERVICE_ACCOUNT")
            SECRET = os.environ.get("INTERNAL_SECRET", "")

            body = {"job_id": self.job_id, "payload": payload, "client_id": payload.get("client_id") if payload else None}
            # For the worker we need to reconstruct the client_id as it is not in the playload generally but for safety 
            # In matching.py, the payload passed to start_job_async is:
            # { "client_id": auth.client_id, "ids": ..., "page": ..., "row_by_page": ... }
            # So client_id is in payload.

            if not self.tasks_client:
                 if background_tasks:
                     print(f"Triggering worker locally via BackgroundTasks...")
                     background_tasks.add_task(self.trigger_worker_locally, payload)
                     return None
                 
                 print(f"\n[MANUAL TRIGGER NEEDED] Cloud Tasks Client not available.")
                 print(f"Run this command to trigger the worker manually:")
                 print(f"curl -X POST {self.worker_endpoint} \\")
                 print(f"  -H 'Content-Type: application/json' \\")
                 if SECRET:
                    print("  -H 'X-Internal-Secret: <INTERNAL_SECRET>' \\")
                 print(f"  -d '{json.dumps(body)}'")
                 return None

            parent = self._tasks_client.queue_path(PROJECT, LOCATION, QUEUE)
            
            headers = {"Content-Type": "application/json"}
            if SECRET:
                headers["X-Internal-Secret"] = SECRET
            task = {
                "http_request": {
                    "http_method": tasks_v2.HttpMethod.POST,
                    "url": self.worker_endpoint,
                    "headers": headers,
                    "body": json.dumps(body or {}).encode(),
                }
            }
            # Add OIDC if service account provided (optional) AND url is https
            if SA_EMAIL and self.base_url.startswith("https://"):
                task["http_request"]["oidc_token"] = {"service_account_email": SA_EMAIL}
            return self.tasks_client.create_task(request={"parent": parent, "task": task})
        except Exception as e:
             print(f"Error enqueueing job {self.function}.{self.job_id} in Queue {QUEUE} : {str(e)}")
             print(f"\n[FALLBACK] Run this command to trigger the worker manually:")
             
             # Re-construct body for print
             body = {"job_id": self.job_id, "payload": payload, "client_id": payload.get("client_id") if payload else None}
             
             print(f"curl -X POST {self.worker_endpoint} \\")
             print(f"  -H 'Content-Type: application/json' \\")
             if SECRET:
                print("  -H 'X-Internal-Secret: <INTERNAL_SECRET>' \\")
             print(f"  -d '{json.dumps(body)}'")
             # Do not raise exception to allow local testing flow to continue
             return None
    
    async def start_async(self, payload, background_tasks: BackgroundTasks = None):
        
        # 2 Create Job in Database
        await self.create_job_async(payload)
            
        # 3 Enqueue task
        self.enqueue_worker(payload, background_tasks)
        
        

async def start_job_async(db:AsyncSession,function:str, base_url:str,worker_endpoint:str, payload, job_id:str=None, background_tasks: BackgroundTasks = None)-> JobHelper:
    """ Start a job 
        @param db: AsyncSession
        @param function: Function name
        @param base_url: Base URL of the application
        @param worker_endpoint: Relative Worker endpoint
        @param payload: Payload to send to worker
        @param job_id: Job identifier
        @return: JobHelper object
    """
    
    # 1 Create Job object
    job= JobHelper(db, base_url,function,worker_endpoint, job_id)
    
    # 2 Create Job in Database
    await job.start_async(payload=payload, background_tasks=background_tasks)
    
    return job

async def get_job_async(db:AsyncSession, job_id:str)-> JobHelper:
    """ Get job from database 
        @param db: AsyncSession
        @param job_id: Job identifier
        @return: JobHelper object
    """
    job_helper= JobHelper(db, job_id=job_id)
    job_helper.job =  await job_helper.get_job_async()
    job_helper.base_url = job_helper.job.base_url
    job_helper.function = job_helper.function
    return job_helper