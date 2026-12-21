"""FastAPI entry point for the IT support service."""

from .database import check_database
import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from .auth import router
from .chat import router as chat_router
from .tickets import router as tickets_router
from .memory import router as memory_router
from .monitoring import router as monitoring_router


app = FastAPI(title="Enterprise IT Support Operations Agent", version="0.1.0")
app.include_router(router)
app.include_router(chat_router)
app.include_router(tickets_router)
app.include_router(memory_router)
app.include_router(monitoring_router)


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Never echo password fields or submitted bodies in validation errors.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": e["loc"], "msg": e["msg"], "type": e["type"]}
        for e in exc.errors()
    ]})


@app.get("/health", tags=["System"])
def health_check() -> dict[str, str]:
    """Confirm that the API is running."""
    return {
        "status": "healthy",
        "message": "IT Support Agent API is running",
    }


@app.get("/health/database", tags=["System"])
def database_health() -> dict[str, str]:
    """Check that the app can read all four tables."""
    try:
        check_database()
    except (psycopg.Error, RuntimeError):
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "healthy", "database": "PostgreSQL"}
