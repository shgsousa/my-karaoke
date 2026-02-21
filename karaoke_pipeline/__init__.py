__version__ = "0.1.0"

# Core data models
from .models import (
    SongId,
    AudioStem,
    WordTiming,
    LyricLine,
    SongMetadata,
    KaraokeTrack,
    ProcessingStage,
    ProcessingJob,
)

# Storage and database
from .storage import StorageManager
from .database import DatabaseManager

# Playback engine
from .player import KaraokePlayer

# Configuration
from .config import VAULT_PATH, DATABASE_PATH, PROCESSING_VERSION

__all__ = [
    "SongId",
    "AudioStem",
    "WordTiming",
    "LyricLine",
    "SongMetadata",
    "KaraokeTrack",
    "ProcessingStage",
    "ProcessingJob",
    "StorageManager",
    "DatabaseManager",
    "KaraokePlayer",
    "VAULT_PATH",
    "DATABASE_PATH",
    "PROCESSING_VERSION",
]

