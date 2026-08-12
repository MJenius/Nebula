from pydantic import BaseModel


class SearchRequest(BaseModel):
    query: str
    top_k: int = 20


class EngineSearchRequest(BaseModel):
    query: str
