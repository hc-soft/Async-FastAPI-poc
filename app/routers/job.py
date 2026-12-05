"""
app.routers.job
---------------

Async job management endpoints.
Provides status checks, result retrieval, termination, and purging for background jobs.
"""

import json, uuid, os, time
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from sqlalchemy.ext.asyncio import AsyncSession

from ..helpers.db import get_db
from ..helpers.jobs import JobHelper, get_job_async

router = APIRouter(prefix="/jobs", tags=["jobs"])

@router.get("/{job_id}/status", summary="Get Status of working job (async)",include_in_schema=False,
        description="""**Get Status of working job (async)**  
        
        Use this endpoint to get the status of a job.  
        """)
async def get_status(job_id: str,
                    db: AsyncSession = Depends(get_db)):
    """ Get job status
        @param job_id: Job identifier
        @param db: AsyncSession
        @return: Job status and details
    """
    try:
        
        job:JobHelper =await get_job_async(db,job_id)
        if not job:
            return JSONResponse(status_code=404, content={"error": f"Unknown job {job_id}"})
        
        # Using new properties added to JobHelper
        body = {"runtime_status": job.runtime_status}
        if job.job:
            details = {c.name: getattr(job.job, c.name) for c in job.job.__table__.columns if c.name not in("runtime_status","result")}
            body.update(details)
        
        body.update(job.urls())
        return JSONResponse(status_code=job.status_code, content=jsonable_encoder(body), headers={"Location": job.status_url})
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching job status: {e}")

@router.get("/{job_id}/result", summary="Get Result of working job (async)",include_in_schema=False,
        description="""**Get Result of working job (async)**  
        
        Use this endpoint to get the result of a job when job finished. Returns result or status.   
        """)
async def get_result(job_id: str,
                   db: AsyncSession = Depends(get_db)):
    """ Get job result
        @param job_id: Job identifier
        @param db: AsyncSession
        @return: Job result or status
    """
    try:
        job_helper:JobHelper = await get_job_async(db,job_id)
        if not job_helper:
            return JSONResponse(status_code=404, content={"error": "Unknown job"})
        job=job_helper.job
        if job_helper.is_success:
            return {"runtimeStatus":job.runtime_status,"message": job.msg, "startTime": job.created_at, "endTime": job.updated_at, "output": job.result}
        elif job_helper.is_running:
            return JSONResponse(status_code=202, content={"message": "Not completed", "runtimeStatus": job_helper.runtime_status, **job_helper.urls()}, headers={"Location": job_helper.status_url})
        else:
            return JSONResponse(status_code=500, content={"error": job_helper.runtime_status, "message": job.msg})
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching job result: {e}")

@router.post("/{job_id}/terminate", summary="Terminate a working job (async)",include_in_schema=False,
        description="""**Terminate a working job (async)**  
        
        Use this endpoint to terminate a job. Returns termination confirmation and status URLs.   
        """)
async def terminate(job_id: str,
                    db: AsyncSession = Depends(get_db)):
    """ Terminate a job
        @param job_id: Job identifier
        @param db: AsyncSession
        @return: Termination confirmation and status URLs
    """
    try:
        job_helper = await get_job_async(db, job_id)
        # Note: cancel_job_async takes no args in updated implementation
        r = await job_helper.cancel_job_async() 
        if r>0:
            return {"message": "Terminate requested", **job_helper.urls()}
        else:
                return {"message": "Job already Terminated"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error terminating job: {e}")

@router.post("/{job_id}/purge", summary="Purge (Delete) a job (async)",include_in_schema=False,
        description="""**Purge (Delete) a job (async)**  
        
        Use this endpoint to purge a job. Returns purge confirmation and status URLs.   
        """)
async def purge(job_id: str,
                   db: AsyncSession = Depends(get_db)):
    """ Purge a job
        @param job_id: Job identifier
        @param db: AsyncSession
        @return: Purge confirmation and status URLs
    """
    try:
        job_helper = await get_job_async(db, job_id)
        await job_helper.purge_job_async()
        return {"message": "Purged", **job_helper.urls()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error purging job: {e}")
