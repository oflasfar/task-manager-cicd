import logging

from fastapi import FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.routes import SessionDep, router

logger = logging.getLogger("uvicorn.error")

app = FastAPI(title="Task Manager API")
app.include_router(router)


@app.get("/health", tags=["monitoring"])
def health(session: SessionDep) -> dict[str, str]:
    """Healthy only if the API can actually query its database."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.exception("Health check failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database unavailable") from exc
    return {"status": "ok"}
