from fastapi import APIRouter, FastAPI

from app.api.v1.auth import router as auth_router
from app.api.v1.devices import router as devices_router
from app.api.v1.geostake import router as geostake_router
from app.api.v1.settings import router as settings_router
from app.api.v1.webhooks import router as webhooks_router
from app.db.auth import init_auth_db

app = FastAPI(
    title="CORIOT-API",
    description="API for CORIOT-THINGS project",
    version="1.0.0",
)

api_router = APIRouter()
api_router.include_router(auth_router, tags=["auth"])
api_router.include_router(devices_router, tags=["devices"])
api_router.include_router(geostake_router)
api_router.include_router(settings_router)
api_router.include_router(webhooks_router, prefix="/webhooks", tags=["webhooks"])


@app.on_event("startup")
def startup_event():
    init_auth_db()


@app.get("/health", tags=["health"])
async def health_check():
    return {"status": "ok"}

app.include_router(api_router, prefix="/api/v1")
