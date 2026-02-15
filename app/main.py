"""
Slikk AI FinTech
"""
# lib imports
from fastapi import FastAPI

# local imports
from app.config import settings
from app.logger import logger

logger.info('Hello')

app = FastAPI()

@app.get("/")
def health():
    return {"Hello": "World"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=settings.port, log_level="info", reload=True)
