"""Router aggregation for the Policies module."""

from fastapi import APIRouter

from modules.Policies.controllers.list_policies_controller import (
    router as list_policies_router,
)

router = APIRouter()
router.include_router(list_policies_router)
