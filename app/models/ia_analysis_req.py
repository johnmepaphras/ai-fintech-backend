from pydantic import BaseModel, Field
class AnalysisRequest(BaseModel):
    """Request model for batch analysis"""
    query: str = Field(..., min_length=5, max_length=1000)
    folder: str = Field(default="./data")
