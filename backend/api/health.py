from fastapi import APIRouter


router = APIRouter()


@router.get("/")
def home() -> dict[str, str]:
    return {"message": "Nebula API is running. Go to /docs for swagger UI."}
