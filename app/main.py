
"""
app.main
--------

Main entry point of the Async FastAPI POC application.
Initializes the FastAPI app, includes routers, and configures exception handlers.
"""

from fastapi import FastAPI,Request,APIRouter 
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from zipfile import BadZipFile

from .routers.health import router as health_router
from .routers.responses import router as responses_router
from .routers.matching import router as matching_router
from .routers.job import router as job_router
from .routers.client import router as tenant_router
from .routers.questionnaire import router as questionnaire_router
from .helpers import __version__
__debug=False
app = FastAPI(title="Async FastAPI POC", version=__version__,
              description="Multi-tenant matching API with asynchronous jobs (FastAPI, async SQLAlchemy, Cloud Tasks)")


if __debug:
    debug_router = APIRouter()
    @debug_router.post("/debug/form")
    async def debug_form(request: Request):
        form = await request.form()
        return {
            "content_type": request.headers.get("content-type"),
            "form_keys": list(form.keys())
        }

    app.include_router(debug_router)

app.include_router(health_router)
app.include_router(responses_router)
app.include_router(matching_router)
app.include_router(job_router)
app.include_router(tenant_router)
app.include_router(questionnaire_router)


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")


def _sanitize(obj):
    """Recursively replace bytes by a readable placeholder."""
    if isinstance(obj, (bytes, bytearray)):
        return f"<{len(obj)} bytes>"
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    return obj

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": _sanitize(exc.errors())}
    )

@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
    return JSONResponse(
        status_code=500,
        content={"error": "database_error", "message": "A database error occurred.", "path": str(request.url.path)}
    )

@app.exception_handler(BadZipFile)
async def bad_zipfile_exception_handler(request: Request, exc: BadZipFile):
    return JSONResponse(
        status_code=400,
        content={"error": "invalid_zip", "message": "Invalid ZIP file.", "path": str(request.url.path)}
    )
