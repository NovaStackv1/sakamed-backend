"""App entry point. Owner: Backend 4.

Registers every router under /api/v1. Routers that do not exist yet are
skipped with a warning, so the skeleton can deploy on Day 1 before everyone
has pushed their files.
"""

import importlib
import logging
import uvicorn 

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.config import settings
from core.errors import register_error_handlers

from routers.inventory import router as inventory
from routers.pharmacies import pharmacies_router, admin_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("sakamed")

API_PREFIX = "/api/v1"

# ORDER MATTERS: `pharmacies` (has /pharmacies/me) must come before `search`
# (has /pharmacies/{id}), otherwise "me" is read as an id.
ROUTER_MODULES = ["auth", "pharmacies", "inventory", "search", "orders", "ai"]

app = FastAPI(
    title="SakaMed API",
    version="1.0.0",
    description=(
        "Find your medicine before you travel. Availability and price only, never medical advice."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_error_handlers(app)

platform = APIRouter(tags=["Platform"])


@platform.get("/health")
def health() -> dict:
    """Is the server up? Used by Render's health check."""
    return {"status": "ok"}


app.include_router(platform, prefix=API_PREFIX)
app.include_router(inventory, prefix=API_PREFIX)
app.include_router(pharmacies_router, prefix=API_PREFIX)
app.include_router(admin_router, prefix=API_PREFIX)

for name in ROUTER_MODULES:
    try:
        module = importlib.import_module(f"routers.{name}")
    except ModuleNotFoundError as exc:
        # Only skip when the router file itself is missing, not when it has a bug.
        if exc.name != f"routers.{name}":
            raise
        logger.warning("Router '%s' not found yet, skipping", name)
        continue
    router = getattr(module, "router", None)
    if router is None:
        logger.warning("Router '%s' has no `router` yet, skipping", name)
        continue
    app.include_router(router, prefix=API_PREFIX)


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)