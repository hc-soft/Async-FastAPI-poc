
"""
app.routers.responses
---------------------

Response ingestion endpoints.
Handles uploading of survey responses (JSON, CSV, ZIP) both synchronously and asynchronously.
"""

import json, uuid, os, time
import zipfile
from io import BytesIO, TextIOWrapper
from datetime import datetime, timezone
from typing import List, Dict, Any

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException,status, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text as sqla_text,select
from sqlalchemy.ext.asyncio import AsyncSession

from google.cloud import storage

from ..helpers.auth import require_client, AuthContext
from ..helpers.db import get_db
from ..models.models import Questionnaire, Client
from ..models.schemas import PersonResponses, SuccessResponseBatch,SuccessResponseSingle,ErrorResponse,AcceptedResponseAsync, AcceptedContent, JobStatusResponse, JobResultResponse
from ..helpers.jobs import JobHelper, start_job_async, get_job_async
from ..helpers.responses import ResponseHelper, get_response_tablename,ensure_response_table_async
from ..helpers.questionnaires import QuestionnaireHelper
from ..helpers import get_client_async


router = APIRouter(prefix="/responses", tags=["responses"])


@router.post("/upload", summary="Upload a file containing multiple responses",include_in_schema=True,
             description="""**Upload a file containing multiple responses in JSON/CSV format in Zip or not**  
               
- JSON Format : Extension must be .json  
    List of response of persons :    
```[{"id":"AZER","responses":{"resp1":1,"resp2":3, ...} }]```  

- CSV Fromat : Extension must be .csv  
    List of response of persons :  
```[{"id":"AZER","responses":{"resp1":1,"resp2":3, ...} }]```  

- ZIP Fromat : Extension must be .zip  
    Archive must contain only one file with extension .json or .csv (see JSON or CSV format)  

- Provide empty responses for persons not active (excluded from matching)  
- If provide same Id, existing responses will be updated  
""",
             response_model=SuccessResponseBatch, responses={400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}})
async def upload(file: UploadFile = File(...),
                   auth: AuthContext = Depends(require_client),
                   db: AsyncSession = Depends(get_db)):
    """ Upload a ZIP file containing multiple responses in JSON format
        @param file: Uploaded ZIP file
        @param auth: AuthContext with client info
        @param db: AsyncSession
        @return: Status and count of responses processed
    """
    try:
        start=time.time()
        n= await upload_file_async(file.file, auth.client_id, db, file.filename)    
        result = SuccessResponseBatch(status="ok", count=n,duration=int(time.time()-start))
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"{e}")


@router.post("/upload-json", summary="Upload a List of responses in JSON format", 
             description="""**Upload a List of responses in JSON format from body**.   
               
Format is ``` { "id":"AZER", "responses":{ "resp1":1,"resp2":3}}```  
               
- Provide empty responses for persons not active (excluded from matching)  
- If provide same Id, existing responses will be updated  
             """,
             response_model=SuccessResponseBatch, responses={400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}})
async def upload_json(data: List[PersonResponses],
                   auth: AuthContext = Depends(require_client),
                   db: AsyncSession = Depends(get_db)):
    """ Upload a List of responses in JSON format
        @param data: List of PersonResponses
        @param auth: AuthContext with client info
        @param db: AsyncSession
        @return: Status and count of responses processed
    """
    start=time.time()
    
    try:
        q = await QuestionnaireHelper.get_questionnaire_async(db, auth.client.questionnaire_id)
        if not q:
            raise HTTPException(status_code=400, detail="Questionnaire not configured for client")
        processed =  q.processed_questions_json or q.content_json
    except Exception as e:
        raise HTTPException(status_code=500, detail="Failed to load questionnaire") from e
    
    
    try:
        helper = ResponseHelper(db, auth.client_id)
        await helper.initialize_temp_table_async()
        if isinstance(data, dict) and 'items' in data:
            items = data['items']
        elif isinstance(data, list):
            items = data
        else:
            raise HTTPException(status_code=400, detail="Invalid JSON structure")
        for entry in items:
            await helper.insert_response_async(entry)
        await helper.finalize_async()
        result = SuccessResponseBatch(status="ok", count=len(items),duration=int(time.time()-start))
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error uploading JSON : {e}")

@router.post("/upload-one",summary="Submit or update responses for a single person", 
             description="""**Submit or update responses for a single person providing info in body**.  
               
Format is ``` { "id":"AZER", "responses":{ "resp1":1,"resp2":3}}```  
               
- Provide empty responses for persons not active (excluded from matching)  
- If provide same Id, existing responses will be updated  
             """,  
             response_model=SuccessResponseSingle, responses={400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}})
async def upload_one(body: PersonResponses,
                      auth: AuthContext = Depends(require_client),
                      db: AsyncSession = Depends(get_db)):
    """ Submit or update responses for a single person
        @param body: PersonResponses payload
        @param auth: AuthContext with client info
        @param db: AsyncSession
        @return: Status and response ID
    """
    start=time.time()
    try:
        await ensure_response_table_async(db, auth.client_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail="Failed to ensure response table") from e
    
    # Load questionnaire selected by client
    try:
        q = await QuestionnaireHelper.get_questionnaire_async(db, auth.client.questionnaire_id)
        if not q:
            raise HTTPException(status_code=400, detail="Questionnaire not configured for client")
    except Exception as e:
        raise HTTPException(status_code=500, detail="Failed to load questionnaire") from e
    try:
        helper = ResponseHelper(db, auth.client_id)
        await helper.upsert_response_async(body.model_dump())
        return SuccessResponseSingle(status="ok", id=body.id, duration=int(time.time()-start))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to upsert response {e}") from e
    

@router.post("/upload-batch-async", status_code=status.HTTP_202_ACCEPTED, response_model=AcceptedResponseAsync,
            summary="Upload a file asynchronously",
            description="""**Upload a file containing multiple responses in JSON/CSV format in Zip or not Asynchronously**  
              
- JSON Format : Extension must be .json  
    List of response of persons :  
```[{"id":"AZER","responses":{"resp1":1,"resp2":3, ...} }]```  
- CSV Fromat : Extension must be .csv  
    List of response of persons :   
```[{"id":"AZER","responses":{"resp1":1,"resp2":3, ...} }]```  
- ZIP Fromat : Extension must be .zip  
    Archive must contain only one file with extension .json or .csv (see JSON or CSV format)  
  
Provide empty responses for persons not active (excluded from matching)  
If provide same Id, existing responses will be updated

Use status URL to get status RUNNING/SUCCESS/ERROR and result URL to get result   
      
Process :  
- 1. Call responses/upload-batch-async and get status URL (from Location header or body) and result URL from body  
- 2. Loop using status URL (responses/jobs/{job_id}/status) to get status RUNNING/SUCCESS/ERROR. Loop until status not PENDING and not RUNNING  
- 3. Use result URL to get result (responses/jobs/{job_id}/result)  
            
Extra endpoints :  
- Use purge URL to purge job (responses/jobs/{job_id}/purge)  
- Use terminate URL to terminate job (jobs/{job_id}/terminate) 
""",
            responses={202: {"model": AcceptedResponseAsync}, 400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},include_in_schema=False)
async def start_job(file: UploadFile = File(...),
                   auth: AuthContext = Depends(require_client),
                   db: AsyncSession = Depends(get_db),
                   request: Request = None):
    """ Start an asynchronous job to upload a batch of responses from a file
        @param file: Uploaded file (JSON or ZIP)
        @param auth: AuthContext with client info
        @param db: AsyncSession
        @param request: Request object for base URL
        @return: Job info with status URLs
    """
    
    base_url=f"{request.base_url}/responses/internal/worker"
    job_helper= JobHelper(db, base_url,'upload_batch_async' )
    
    # 1) Store file in Cloud Storage
    BUCKET = os.environ.get("BUCKET")
    storage_client = storage.Client()
    bucket = storage_client.bucket(BUCKET)
    blob = bucket.blob(f"uploads/{job_helper.job_id}_{file.filename}")
    blob.upload_from_file(file.file)  # stream direct vers GCS
    gcs_path = f"gs://{BUCKET}/uploads/{file.filename}"
    payload={'temp_filename': gcs_path, 'client_id': auth.client_id, 'original_filename': file.filename, 'function':'upload_batch_async'}
    # Start Job
    await job_helper.start_async(payload)
    
    # Return job info
    return JSONResponse(status_code=202, content=AcceptedContent(runtime_status=JobHelper.STATUS_PENDING, urls=job_helper.urls()),headers={"Location":job_helper.urls()["status_url"] })
    


#
# Internal worker endpoint (called from Cloud Tasks)
#
# NOTE : To debug, use ngrok to forward requests to this endpoint
#         Example : ngrok http 8000 (in another cmd)
#         Then use ngrok url in Cloud Tasks
@router.post("/internal/worker",summary="Worker for matching batch async",include_in_schema=False)
async def worker(request: Request,
                   db: AsyncSession = Depends(get_db)):
    """ Internal worker endpoint for processing jobs
        @param request: Request object
        @param db: AsyncSession
        @return: Job processing result
    """
    # basic auth with shared secret
    secret = os.environ.get("INTERNAL_SECRET", "")
    if secret and request.headers.get("X-Internal-Secret") != secret:
        return JSONResponse(status_code=401, content={"error": "Unauthorized"})
    
    body = await request.json()
    job_id = body["job_id"]
    payload = body["payload"]
    job =await get_job_async(db,job_id)
    if not job:
        return JSONResponse(status_code=404, content={"error": f"Unknown job {job_id}"})
    try:
        total = 5
        for i in range(total):
            job = await get_job_async(db,job_id)
            if job and job.cancel:
                await job.update_job_status_async(JobHelper.STATUS_CANCELLED)
                return {"message": "Cancelled"}
            await job.update_job_status_async(JobHelper.STATUS_RUNNING)
            time.sleep(2)
        result = {"message": "OK", "input": payload, "computed": 42}
        await job.update_job_status_async(JobHelper.STATUS_SUCCESS,result,"")
        return {"message": "Done"}
    except Exception as e:
        await job.update_job_status_async(JobHelper.STATUS_ERROR,None, f'{"error":"{str(e)}"}')
        return JSONResponse(status_code=500, content={"error": str(e)})

@router.delete("/clear",summary="Clear Response table",include_in_schema=True, 
        description="""**Clear Response table**  
        
Use this endpoint to clean (empty) response table for a client (all responses will be deleted)
        """)
async def clear(auth: AuthContext = Depends(require_client),
                db: AsyncSession = Depends(get_db)):
    try:
        quest = ResponseHelper(db,auth.client_id)
        await quest.clear_async()
        return { "status":"ok"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to clear client response table : {e}") from e
    
#
# Helper functions
#
async def upload_file_async(stream: BytesIO,client_id: str, db: AsyncSession, filename: str):
    """ Upload a batch of responses from a file stream
        @param stream: File stream (JSON, CSV in ZIP or not)
        @param client_id: Client identifier
        @param db: AsyncSession
        @param filename: Original filename
        @return: Status and count of responses processed
    """
    try:
        client = await get_client_async(db, client_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail="Failed to fetch client info : {e}") from e
    try:
        await ensure_response_table_async(db, client_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail="Failed to ensure response table : {e}") from e
    table_name = get_response_tablename(client_id)
    try:
        q = await QuestionnaireHelper.get_questionnaire_async(db, client.questionnaire_id)
        if not q:
            raise HTTPException(status_code=400, detail="Questionnaire not configured for client")
        processed = q.processed_questions_json or q.content_json
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load questionnaire {e}") from e
    jstream=None
    filetype=None
    
    if filename.lower().endswith('.zip'):
        try:
            with zipfile.ZipFile(stream) as zf:
                # pick the first .json file found
                item_name = None
                for name in zf.namelist():
                    if name.lower().endswith('.json'):
                        item_name = name
                        filetype='json'
                        break
                    elif name.lower().endswith('.csv'):
                        item_name = name
                        filetype='csv'
                        break
                if not item_name:
                    raise HTTPException(status_code=400, detail="No JSON file found in zip")
                jstream= zf.open(item_name)        
        except zipfile.BadZipFile:
            raise HTTPException(status_code=400, detail=f"Error loading Zip file : Bad Zip File")
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Error loading Zip file : {str(e)}")
    else:
        if filename.lower().endswith('.json'):
            filetype='json'
        elif filename.lower().endswith('.csv'):
            filetype='csv'
        jstream= stream
    
    if filetype is None:
        raise HTTPException(status_code=400, detail=f"Unsupported file type for {filename}")
            
    response_helper = ResponseHelper(db, client_id, buffer_size=1000)
   
    try:
        await response_helper.initialize_temp_table_async()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to initialize temporary table : {e}") 
    try:        
        if filetype == 'json':
            try:
                data = json.loads(jstream.read().decode('utf-8'))
                if isinstance(data, dict) and 'items' in data:
                    items = data['items']
                elif isinstance(data, list):
                    items = data
                else:
                    raise HTTPException(status_code=400, detail="Invalid JSON structure")
                
                for entry in items:
                    if 'id' not in entry or 'responses' not in entry:
                        raise HTTPException(status_code=400, detail="Missing id or responses in an entry")
                    await response_helper.insert_response_async( entry)
                n=len(items)
            except json.JSONDecodeError:
                raise HTTPException(status_code=400, detail="Invalid JSON file")
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Error processing JSON file : {str(e)}")
        else:
            try:
                import csv
                n=0
                reader = csv.DictReader(TextIOWrapper(jstream, 'utf-8'))
                for row in reader:
                    if 'id' not in row or 'responses' not in row:
                        raise HTTPException(status_code=400, detail="Missing id or responses in an entry")
                    entry = {
                        'id': row['id'],
                        'responses': None
                    }
                    if not row['responses'].startswith('{'):
                        entry['responses'] = {k.strip(): v.strip() for k, v in (pair.split(":", 1) for pair in row["responses"].split(","))}
                    else:
                        entry['responses'] = json.loads(row['responses'])
                    await response_helper.insert_response_async( entry)
                    n+=1
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Error processing CSV file : {str(e)}")
        await response_helper.finalize_async()
        return n
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error uploading file : {str(e)}")
    finally:
        await response_helper.clean_async()