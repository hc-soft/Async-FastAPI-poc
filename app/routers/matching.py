"""
app.routers.matching
--------------------

Matching algorithm endpoints.
Handles single person matching and batch matching requests.
"""

import json, uuid, os, time
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, BackgroundTasks
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession


from ..models.schemas import MatchResult, MatchItem, BatchRequest, PersonResponses
from ..helpers.matching import MatchingHelper
from ..helpers.responses import ResponseHelper
from ..helpers.auth import require_client, AuthContext
from ..helpers.db import get_db
from ..models.models import Questionnaire
from ..helpers import  get_client_async
from ..helpers.questionnaires import QuestionnaireHelper
from ..helpers.jobs import JobHelper, start_job_async, get_job_async


router = APIRouter(prefix="/matching", tags=["matching"])

@router.get("/count", summary="Total number of rows", 
description="""**Get Total number of rows (for pagination)**

Return the total number of rows in response table for the client, to use for Pagination in batch""")
async def count(auth: AuthContext = Depends(require_client),
                db: AsyncSession = Depends(get_db)):
    """ Get total number of rows for the client
        @param auth: AuthContext with client info
        @param db: AsyncSession
        @return: Total number of rows
    """
    try:
        resp_helper = ResponseHelper(db,auth.client_id)
        count = await resp_helper.count_async()       
        return {"count":count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting count : {e}")
    
@router.post("/batch", summary="Get matching results for a batch of persons", description="""
**Get matching from batch.**  

Can filter on list of id or use pagination
""")
async def post_matching_batch(body: Optional[BatchRequest] = None,
                              auth: AuthContext = Depends(require_client),
                              db: AsyncSession = Depends(get_db)):
    """ Get matching results for a batch of persons
        @param body: BatchRequest with optional list of person IDs
        @param auth: AuthContext with client info
        @param db: AsyncSession
        @return: Matching results for the batch
    """
    try:
        start_time = time.time()
        matching_helper = MatchingHelper(db,auth.client)
        results = await matching_helper.get_all_async(filter=body.ids if body else None, page=body.page if body else None, row_by_page=body.row_by_page if body else 1000)       
        duration = time.time() - start_time
        return {"results": results, "duration": duration, "count": len(results)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing batch matching: {e}")

@router.get("/{person_id}", response_model=MatchResult, summary="Get matching results for a single person", description="""
**Get Top ten matching for a single people**

Provide person Id in url
""")
async def get_matching(person_id: str,
                       auth: AuthContext = Depends(require_client),
                       db: AsyncSession = Depends(get_db)):
    """ Get matching results for a single person
        @param person_id: Person identifier
        @param auth: AuthContext with client info
        @param db: AsyncSession
        @return: MatchResult with top matches
    """
    try:
        start_time = time.time()
        matching_helper = MatchingHelper(db, auth.client)
        results = await matching_helper.get_one_async(person_id)
        oresults = []
        for result in results:
            oresults.append(MatchItem(id=result.id, score=result.score, explanations=result.explanations, breakdown=result.breakdown))
        duration = time.time() - start_time
        return MatchResult(id=person_id, matches=oresults, duration=duration)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing matching: {e}")

@router.post("/batch-async", summary="Get matching results for a batch of persons (Async)",include_in_schema=True, 
description="""**Get Top ten matching for a batch of people in Async.**  

Use status URL to get status RUNNING/SUCCESS/ERROR and result URL to get result  
      
Process :  
- 1. Call matching/batch-aync and get status URL (from Location header or body) and result URL from body  
- 2. Loop using status URL (matching/jobs/{job_id}/status) to get status RUNNING/SUCCESS/ERROR. Loop until status not PENDING and not RUNNING  
- 3. Use result URL to get result (matching/jobs/{job_id}/result)  
      
Extra endpoints :  
- Use purge URL to purge job (matching/jobs/{job_id}/purge)  
- Use terminate URL to terminate job (jobs/{job_id}/terminate)
""")
async def post_matching_batch_async(body: Optional[BatchRequest] = None,
                              auth: AuthContext = Depends(require_client),
                              db: AsyncSession = Depends(get_db),
                              request: Request = None,
                              background_tasks: BackgroundTasks = None):
    """ Get matching results for a batch of persons asynchronously
        @param body: BatchRequest with optional list of person IDs
        @param auth: AuthContext with client info
        @param db: AsyncSession
        @param request: Request object for base URL
        @return: Job info with status URLs
    """
    try:
        # 1 Prepare Job info
        # Cloud Run terminates TLS: force https there, keep http for local runs
        base_url = str(request.base_url).rstrip('/')
        if request.url.hostname not in ("localhost", "127.0.0.1"):
            base_url = base_url.replace("http://", "https://")
        
        payload = {
            "client_id": auth.client_id, "ids": body.ids if body else [], "page": body.page if body else None,
            "row_by_page": body.row_by_page if body else 100
        }
        
        # 2 Start Job
        job_helper = await start_job_async(db,'matching_batch_async',base_url,'matching/internal/worker',payload, background_tasks=background_tasks)
                
        # 4 Return job info
        return JSONResponse(status_code=202, 
                            content={"runtime_status": "Pending", **job_helper.urls()}, 
                            headers={"Location": job_helper.status_url})
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error initiating async batch matching: {e}")



# Internal worker endpoint (Cloud Tasks)
@router.post("/internal/worker", summary="Worker for async job",include_in_schema=False)
async def worker(request: Request,
                   db: AsyncSession = Depends(get_db)):
    """ Internal worker endpoint to process matching jobs
        @param request: Request object with job payload
        @param db: AsyncSession
        @return: Processing result or error
    """
    try:
        start_time= time.time()
        # basic auth with shared secret
        secret = os.environ.get("INTERNAL_SECRET", "")
        if secret and request.headers.get("X-Internal-Secret") != secret:
            await job_helper.update_job_status_async(JobHelper.STATUS_ERROR,None,f'Unauthorized')
            return JSONResponse(status_code=401, content={"error": "Unauthorized"})
        body = await request.json()
        job_id = body["job_id"]
        job_helper = await get_job_async(db,job_id)
        if not job_helper:
            await job_helper.update_job_status_async(JobHelper.STATUS_ERROR,None,f'Unknown job {job_id}')
            return JSONResponse(status_code=404, content={"error": f"Unknown job {job_id}"})
        await job_helper.update_job_status_async(JobHelper.STATUS_RUNNING,None,'Started')
        
        try:
            client_id = body["client_id"]
            client = await get_client_async(db,client_id)
        except Exception as e:
            await job_helper.update_job_status_async(JobHelper.STATUS_ERROR,None,f'Unknown client {client_id}')
            return JSONResponse(status_code=404, content={"error": f"Unknown client {client_id}"})
        
        payload = body["payload"]
        try:
            matching_helper = MatchingHelper(db,client)
            results = await matching_helper.get_all_async(
                filter=payload.get("ids") if payload else None, 
                page=payload.get("page") if payload else None, 
                row_by_page=payload.get("row_by_page") if payload else 100
            )       
      
            await job_helper.update_job_status_async(JobHelper.STATUS_SUCCESS,results, f"Succeeded : {len(results)} item(s) in {time.time() - start_time:.2f} seconds")   
            return {"message": "Done", "duration": time.time() - start_time}
        except Exception as e:
            await job_helper.update_job_status_async(JobHelper.STATUS_ERROR, None,str(e))
            return JSONResponse(status_code=500, content={"error": str(e)})
    except Exception as e:
        await job_helper.update_job_status_async(JobHelper.STATUS_ERROR, None,str(e))
        raise JSONResponse(status_code=500, content={"error": f"Error in worker processing: {e}"})
