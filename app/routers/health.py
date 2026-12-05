
"""
app.routers.health
------------------

Health check endpoint.
Provides a simple route to verify if the API is running and accessible.
"""

import os
from fastapi import APIRouter
from ..models.schemas import HealthResponse
from ..helpers import __version__

router = APIRouter(prefix="/health", tags=["health"])

@router.get("", response_model=HealthResponse, summary="Check API Health",include_in_schema=False,
        description="""**Check API Health**  
        
        Use this endpoint to check if the API is running and accessible.  
        """)
async def health():
    """ Health check endpoint
        @return: HealthResponse with status, version, and environment
    """
    return {
        "status": "live",
        "version": os.environ.get('API_VERSION', __version__),
        "environment": os.environ.get('ENVIRONMENT', 'Test')
    }
