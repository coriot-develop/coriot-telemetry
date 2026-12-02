from fastapi import APIRouter


router = APIRouter()


@router.get("/health")
async def webhooks_health():
    return {"status": "ok"}
