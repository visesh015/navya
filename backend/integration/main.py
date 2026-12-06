"""FastAPI Integration Gateway application entry point."""

from fastapi import FastAPI

from modules.Policies.exceptions import register_policies_exception_handlers
from modules.Policies.main import router as policies_router

app = FastAPI(title="Employee Management Portal API")

register_policies_exception_handlers(app)
app.include_router(policies_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok"}
