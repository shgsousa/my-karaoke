from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routes import songs, ingestion

app = FastAPI(title="Karaoke Pipeline API")

origins = [
    "http://localhost:5173",  # Vite default
    "http://localhost:3000",  # React default
    "http://127.0.0.1:5173",  # Vite (IP)
    "http://127.0.0.1:3000",  # React (IP)
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(songs.router, prefix="/api/songs", tags=["songs"])
app.include_router(ingestion.router, prefix="/api/ingest", tags=["ingestion"])

@app.get("/health")
async def health_check():
    return {"status": "ok"}
