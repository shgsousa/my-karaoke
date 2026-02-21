"""
Database Layer for Karaoke Pipeline

SQLite database with full-text search, processing queue, and user data.
Schema is PostgreSQL-compatible for future migration.
"""

from pathlib import Path
from typing import Optional, List, Dict, Tuple
from datetime import datetime
from contextlib import contextmanager
import sqlite3
import json

from .models import SongId, SongMetadata, ProcessingStage, ProcessingJob, LyricLine


class DatabaseManager:
    """
    Manages SQLite database for karaoke vault.
    
    Provides:
    - Song metadata storage with full-text search
    - Processing queue management
    - User data (ratings, play counts, playlists)
    """
    
    def __init__(self, db_path: Path):
        """
        Initialize database manager.
        
        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()
    
    @contextmanager
    def _get_connection(self):
        """Context manager for database connections."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # Access columns by name
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    
    def _init_database(self) -> None:
        """Initialize database schema."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Songs table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS songs (
                    song_id TEXT PRIMARY KEY,
                    chromaprint_fp TEXT NOT NULL,
                    demucs_hash TEXT NOT NULL,
                    title TEXT NOT NULL,
                    artist TEXT NOT NULL,
                    album TEXT,
                    year INTEGER,
                    genre TEXT,
                    language TEXT DEFAULT 'unknown',
                    duration_sec REAL,
                    cover_art_url TEXT,
                    musicbrainz_id TEXT,
                    bpm REAL,
                    processing_version TEXT,
                    created_at TIMESTAMP,
                    file_path TEXT UNIQUE
                )
            """)
            
            # Full-text search index
            cursor.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS songs_fts USING fts5(
                    title, artist, album,
                    content='songs',
                    content_rowid='rowid'
                )
            """)
            
            # Triggers to keep FTS in sync
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS songs_ai AFTER INSERT ON songs BEGIN
                    INSERT INTO songs_fts(rowid, title, artist, album)
                    VALUES (new.rowid, new.title, new.artist, new.album);
                END
            """)
            
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS songs_ad AFTER DELETE ON songs BEGIN
                    DELETE FROM songs_fts WHERE rowid = old.rowid;
                END
            """)
            
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS songs_au AFTER UPDATE ON songs BEGIN
                    UPDATE songs_fts SET title = new.title, artist = new.artist, album = new.album
                    WHERE rowid = new.rowid;
                END
            """)
            
            # Lyrics table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS lyrics (
                    song_id TEXT PRIMARY KEY REFERENCES songs(song_id),
                    lines_json TEXT NOT NULL,
                    source TEXT DEFAULT 'whisperx',
                    confidence REAL
                )
            """)
            
            # Processing queue
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS processing_queue (
                    song_id TEXT PRIMARY KEY,
                    chromaprint_fp TEXT NOT NULL,
                    demucs_hash TEXT NOT NULL,
                    source_path TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    priority INTEGER DEFAULT 0,
                    attempts INTEGER DEFAULT 0,
                    error_message TEXT,
                    stage_started TIMESTAMP,
                    updated_at TIMESTAMP
                )
            """)
            
            # User songs (ratings, play counts)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS user_songs (
                    user_id TEXT DEFAULT 'default',
                    song_id TEXT REFERENCES songs(song_id),
                    rating INTEGER CHECK(rating BETWEEN 1 AND 5),
                    play_count INTEGER DEFAULT 0,
                    last_played TIMESTAMP,
                    custom_title TEXT,
                    PRIMARY KEY (user_id, song_id)
                )
            """)
            
            # Playlists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS playlists (
                    playlist_id TEXT PRIMARY KEY,
                    user_id TEXT DEFAULT 'default',
                    name TEXT NOT NULL,
                    created_at TIMESTAMP
                )
            """)
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS playlist_songs (
                    playlist_id TEXT REFERENCES playlists(playlist_id),
                    song_id TEXT REFERENCES songs(song_id),
                    position INTEGER,
                    added_at TIMESTAMP,
                    PRIMARY KEY (playlist_id, song_id)
                )
            """)
            
            # Indexes for common queries
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_songs_artist ON songs(artist)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_songs_language ON songs(language)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_queue_stage ON processing_queue(stage)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_queue_priority ON processing_queue(priority DESC)")
    
    def add_song(
        self,
        song_id: SongId,
        metadata: SongMetadata,
        file_path: str,
        processing_version: str,
        created_at: datetime
    ) -> None:
        """Add song to database."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO songs (
                    song_id, chromaprint_fp, demucs_hash,
                    title, artist, album, year, genre, language,
                    duration_sec, cover_art_url, musicbrainz_id,
                    processing_version, created_at, file_path, bpm
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(song_id),
                song_id.chromaprint_fingerprint,
                song_id.demucs_hash,
                metadata.title,
                metadata.artist,
                metadata.album,
                metadata.year,
                metadata.genre,
                metadata.language,
                metadata.duration_sec,
                metadata.cover_art_url,
                metadata.musicbrainz_id,
                processing_version,
                created_at.isoformat(),
                file_path,
                metadata.bpm
            ))
    
    def add_lyrics(self, song_id: SongId, lyrics: List[LyricLine], source: str = "whisperx") -> None:
        """Add lyrics to database."""
        lines_json = json.dumps([line.to_dict() for line in lyrics])
        
        # Calculate average confidence
        confidences = [
            w.confidence for line in lyrics for w in line.words
            if w.confidence is not None
        ]
        avg_confidence = sum(confidences) / len(confidences) if confidences else None
        
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO lyrics (song_id, lines_json, source, confidence)
                VALUES (?, ?, ?, ?)
            """, (str(song_id), lines_json, source, avg_confidence))
    
    def search_songs(self, query: str, limit: int = 50) -> List[Dict]:
        """
        Full-text search for songs.
        
        Args:
            query: Search query
            limit: Maximum results
            
        Returns:
            List of song dicts
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT s.* FROM songs s
                JOIN songs_fts fts ON s.rowid = fts.rowid
                WHERE songs_fts MATCH ?
                ORDER BY rank
                LIMIT ?
            """, (query, limit))
            
            return [dict(row) for row in cursor.fetchall()]
    
    def get_recent_songs(self, limit: int = 50) -> List[Dict]:
        """Get recently added songs."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM songs
                ORDER BY created_at DESC
                LIMIT ?
            """, (limit,))
            return [dict(row) for row in cursor.fetchall()]
    
    def get_song(self, song_id: SongId) -> Optional[Dict]:
        """Get song by ID."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM songs WHERE song_id = ?", (str(song_id),))
            row = cursor.fetchone()
            return dict(row) if row else None
    
    def update_song_metadata(
        self,
        song_id: SongId,
        title: Optional[str] = None,
        artist: Optional[str] = None,
        album: Optional[str] = None,
        year: Optional[int] = None,
        genre: Optional[str] = None,
        language: Optional[str] = None,
        cover_art_url: Optional[str] = None,
        musicbrainz_id: Optional[str] = None,
        bpm: Optional[float] = None
    ) -> None:
        """Update metadata for an existing song."""
        updates = []
        params = []
        
        if title is not None:
            updates.append("title = ?")
            params.append(title)
        if artist is not None:
            updates.append("artist = ?")
            params.append(artist)
        if album is not None:
            updates.append("album = ?")
            params.append(album)
        if year is not None:
            updates.append("year = ?")
            params.append(year)
        if genre is not None:
            updates.append("genre = ?")
            params.append(genre)
        if language is not None:
            updates.append("language = ?")
            params.append(language)
        if cover_art_url is not None:
            updates.append("cover_art_url = ?")
            params.append(cover_art_url)
        if musicbrainz_id is not None:
            updates.append("musicbrainz_id = ?")
            params.append(musicbrainz_id)
        if bpm is not None:
            updates.append("bpm = ?")
            params.append(bpm)
        
        if not updates:
            return
        
        params.append(str(song_id))
        
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"UPDATE songs SET {', '.join(updates)} WHERE song_id = ?",
                params
            )
            conn.commit()
    
    def get_lyrics(self, song_id: SongId) -> Optional[List[LyricLine]]:
        """Get lyrics for song."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT lines_json FROM lyrics WHERE song_id = ?", (str(song_id),))
            row = cursor.fetchone()
            
            if not row:
                return None
            
            lines_data = json.loads(row["lines_json"])
            return [LyricLine.from_dict(line) for line in lines_data]
    
    # Processing Queue Methods
    
    def add_to_queue(self, job: ProcessingJob) -> None:
        """Add job to processing queue."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO processing_queue (
                    song_id, chromaprint_fp, demucs_hash, source_path,
                    stage, priority, attempts, error_message, stage_started, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(job.song_id),
                job.song_id.chromaprint_fingerprint,
                job.song_id.demucs_hash,
                str(job.source_path),
                job.stage.name,
                job.priority,
                job.attempts,
                "\n".join(job.error_log) if job.error_log else None,
                job.stage_started.isoformat(),
                datetime.now().isoformat()
            ))
    
    def get_next_job(self) -> Optional[ProcessingJob]:
        """Get highest priority pending job."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM processing_queue
                WHERE stage != 'READY' AND stage != 'FAILED'
                ORDER BY priority DESC, stage_started ASC
                LIMIT 1
            """)
            row = cursor.fetchone()
            
            if not row:
                return None
            
            song_id = SongId(
                chromaprint_fingerprint=row["chromaprint_fp"],
                demucs_hash=row["demucs_hash"]
            )
            
            return ProcessingJob(
                song_id=song_id,
                source_path=Path(row["source_path"]),
                stage=ProcessingStage[row["stage"]],
                stage_started=datetime.fromisoformat(row["stage_started"]),
                attempts=row["attempts"],
                error_log=row["error_message"].split("\n") if row["error_message"] else [],
                priority=row["priority"]
            )
    
    def update_job_stage(
        self,
        song_id: SongId,
        stage: ProcessingStage,
        error: Optional[str] = None
    ) -> None:
        """Update job processing stage."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            if error:
                cursor.execute("""
                    UPDATE processing_queue
                    SET stage = ?, error_message = ?, attempts = attempts + 1, updated_at = ?
                    WHERE song_id = ?
                """, (stage.name, error, datetime.now().isoformat(), str(song_id)))
            else:
                cursor.execute("""
                    UPDATE processing_queue
                    SET stage = ?, updated_at = ?
                    WHERE song_id = ?
                """, (stage.name, datetime.now().isoformat(), str(song_id)))
    
    def remove_from_queue(self, song_id: SongId) -> None:
        """Remove job from queue (after successful completion)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM processing_queue WHERE song_id = ?", (str(song_id),))
