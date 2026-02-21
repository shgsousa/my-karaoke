from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from typing import Optional
from pydantic import BaseModel
from karaoke_pipeline import DatabaseManager, StorageManager, SongId
from ..dependencies import get_db, get_storage

router = APIRouter()


class MetadataUpdate(BaseModel):
    title: Optional[str] = None
    artist: Optional[str] = None
    album: Optional[str] = None
    year: Optional[int] = None
    genre: Optional[str] = None
    language: Optional[str] = None
    cover_art_url: Optional[str] = None
    bpm: Optional[float] = None


@router.get("/")
async def list_songs(
    query: Optional[str] = "", 
    limit: int = 50, 
    db: DatabaseManager = Depends(get_db)
):
    if not query:
        return db.get_recent_songs(limit)
    
    # Improve search with partial matching
    # SQLite FTS5 uses * for prefix search
    search_query = f"{query}*" if not query.endswith("*") else query
    return db.search_songs(search_query, limit)

@router.get("/{song_id}")
async def get_song(song_id: str, db: DatabaseManager = Depends(get_db)):
    song = db.get_song(song_id)
    if not song:
        raise HTTPException(status_code=404, detail="Song not found")
    return song

@router.patch("/{song_id}")
async def update_song_metadata(
    song_id: str,
    update: MetadataUpdate,
    db: DatabaseManager = Depends(get_db)
):
    """Update song metadata."""
    # Check if song exists
    song = db.get_song(song_id)
    if not song:
        raise HTTPException(status_code=404, detail="Song not found")
    
    # Parse song_id
    parts = song_id.split('_')
    if len(parts) != 2:
        raise HTTPException(status_code=400, detail="Invalid song ID format")
    
    song_id_obj = SongId(chromaprint_fingerprint=parts[0], demucs_hash=parts[1])
    
    # Update metadata
    db.update_song_metadata(
        song_id_obj,
        title=update.title,
        artist=update.artist,
        album=update.album,
        year=update.year,
        genre=update.genre,
        language=update.language,
        cover_art_url=update.cover_art_url,
        bpm=update.bpm
    )
    
    # Return updated song
    return db.get_song(song_id)


@router.get("/{song_id}/lyrics")
async def get_lyrics(song_id: str, db: DatabaseManager = Depends(get_db)):
    lyrics = db.get_lyrics(song_id)
    if not lyrics:
         raise HTTPException(status_code=404, detail="Lyrics not found")
    # Lyrics are returned as list of LyricLine objects (dataclasses)
    # FastAPI handles dataclasses automatically
    return lyrics

@router.get("/{song_id}/audio")
async def get_audio(
    song_id: str, 
    stem: str = "no_vocals", 
    storage: StorageManager = Depends(get_storage)
):
    parts = song_id.split('_')
    if len(parts) != 2:
        raise HTTPException(status_code=400, detail="Invalid song ID format")
        
    song_id_obj = SongId(chromaprint_fingerprint=parts[0], demucs_hash=parts[1])
    song_path = storage.get_song_path(song_id_obj)
    stem_path = song_path / "stems" / f"{stem}.wav"
    
    if not stem_path.exists():
        raise HTTPException(status_code=404, detail=f"Stem {stem} not found")
        
    return FileResponse(stem_path, media_type="audio/wav")
