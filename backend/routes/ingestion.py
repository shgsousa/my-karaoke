from fastapi import APIRouter, UploadFile, File, BackgroundTasks, HTTPException
from typing import Dict, Optional
import uuid
import os
import shutil
from pathlib import Path
from karaoke_pipeline.main import KaraokePipeline
from ..dependencies import get_db, get_storage

router = APIRouter()

# Simple in-memory job tracking
jobs: Dict[str, Dict] = {}

class IngestionJob:
    def __init__(self, job_id: str, filename: str):
        self.job_id = job_id
        self.filename = filename
        self.status = "queued"
        self.error = None

def run_pipeline(job_id: str, file_path: str):
    try:
        jobs[job_id]["status"] = "processing"
        
        pipeline = KaraokePipeline(
            device="cpu", # Assume CPU for wide compatibility
            whisper_model="large-v2"
        )
        
        print(f"DEBUG: Starting pipeline for {file_path}")
        result = pipeline.process(file_path, keep_stems=True)
        
        jobs[job_id]["status"] = "completed"
        jobs[job_id]["result"] = result
        
    except Exception as e:
        print(f"ERROR: Ingestion failed: {e}")
        jobs[job_id]["status"] = "failed"
        jobs[job_id]["error"] = str(e)
    finally:
        # Cleanup temp file
        if os.path.exists(file_path):
            os.remove(file_path)

@router.post("/ingest")
async def ingest_song(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):
    job_id = str(uuid.uuid4())
    
    # Create temp directory if it doesn't exist
    temp_dir = Path("temp_uploads")
    temp_dir.mkdir(exist_ok=True)
    
    file_path = temp_dir / f"{job_id}_{file.filename}"
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    jobs[job_id] = {
        "job_id": job_id,
        "filename": file.filename,
        "status": "queued",
        "error": None
    }
    
    background_tasks.add_task(run_pipeline, job_id, str(file_path))
    
    return {"job_id": job_id, "status": "queued"}

@router.get("/status/{job_id}")
async def get_status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    return jobs[job_id]
