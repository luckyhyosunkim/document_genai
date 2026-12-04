from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
import uvicorn

app = FastAPI(title="Document GenAI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app)
