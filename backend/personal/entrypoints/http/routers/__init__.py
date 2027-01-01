"""The API's routers, one module per resource.

Routers only validate input, call one use case from ``personal.core``, and shape
the response; the domain rules live in that shared use-case layer, which the MCP
server calls too.
"""

from fastapi import APIRouter

from . import (
    auth,
    bibliography_attempts,
    bibliography_items,
    categories,
    counters,
    folders,
    mobile_settings,
    notes,
    projects,
    qr_login,
    settings,
    tags,
    task_comments,
    tasks,
    time_entries,
    timer,
    transactions,
    wallets,
    whiteboards,
)

# The order is the order of the paths in the OpenAPI schema.
router = APIRouter()
for module in (
    auth,
    qr_login,
    settings,
    mobile_settings,
    projects,
    tasks,
    tags,
    task_comments,
    time_entries,
    timer,
    whiteboards,
    folders,
    notes,
    wallets,
    categories,
    transactions,
    counters,
    bibliography_items,
    bibliography_attempts,
):
    router.include_router(module.router)

__all__ = ["router"]
