"""
Karaoke Pipeline Data Models

Comprehensive data structures for content-addressed storage, processing state tracking,
and synchronized lyrics playback.
"""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Literal
from enum import Enum, auto
import hashlib
import json


@dataclass(frozen=True)
class SongId:
    """
    Unique identifier based on Chromaprint audio fingerprint.
    
    Content-addressed: same audio + parameters = same SongId = automatic deduplication.
    """
    chromaprint_fingerprint: str  # Chromaprint fingerprint (hex string)
    demucs_hash: str              # Hash of separation parameters
    
    @classmethod
    def from_audio(cls, chromaprint_fp: str, separation_params: dict) -> "SongId":
        """
        Create SongId from Chromaprint fingerprint and separation parameters.
        
        Args:
            chromaprint_fp: Chromaprint fingerprint string
            separation_params: Dict of Demucs parameters (model, device, etc.)
        """
        # Use first 16 chars of fingerprint for storage path
        fp_hash = hashlib.blake2b(chromaprint_fp.encode()).hexdigest()[:16]
        params_hash = hashlib.blake2b(
            json.dumps(separation_params, sort_keys=True).encode()
        ).hexdigest()[:16]
        return cls(chromaprint_fingerprint=fp_hash, demucs_hash=params_hash)
    
    def to_path(self) -> Path:
        """
        Convert to hierarchical storage path: ab/cd/abcdef1234567890
        
        This prevents too many files in a single directory.
        """
        fp = self.chromaprint_fingerprint
        return Path(fp[:2]) / fp[2:4] / fp
    
    def to_dict(self) -> dict:
        """Serialize to dictionary."""
        return {
            "chromaprint_fingerprint": self.chromaprint_fingerprint,
            "demucs_hash": self.demucs_hash
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "SongId":
        """Deserialize from dictionary."""
        return cls(
            chromaprint_fingerprint=data["chromaprint_fingerprint"],
            demucs_hash=data["demucs_hash"]
        )
    
    def __str__(self) -> str:
        return f"{self.chromaprint_fingerprint}_{self.demucs_hash}"


@dataclass
class AudioStem:
    """Separated audio track with metadata."""
    stem_type: Literal["vocals", "no_vocals", "drums", "bass", "other"]
    file_path: Path
    duration_sec: float
    sample_rate: int
    
    def to_dict(self) -> dict:
        """Serialize to dictionary."""
        return {
            "stem_type": self.stem_type,
            "file_path": str(self.file_path),
            "duration_sec": self.duration_sec,
            "sample_rate": self.sample_rate
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "AudioStem":
        """Deserialize from dictionary."""
        return cls(
            stem_type=data["stem_type"],
            file_path=Path(data["file_path"]),
            duration_sec=data["duration_sec"],
            sample_rate=data["sample_rate"]
        )


@dataclass
class WordTiming:
    """Single word with precise timing and ASR confidence."""
    text: str
    start_sec: float
    end_sec: float
    confidence: Optional[float] = None  # ASR confidence score
    
    def to_dict(self) -> dict:
        """Serialize to dictionary."""
        return {
            "text": self.text,
            "start_sec": self.start_sec,
            "end_sec": self.end_sec,
            "confidence": self.confidence
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "WordTiming":
        """Deserialize from dictionary."""
        return cls(
            text=data["text"],
            start_sec=data["start_sec"],
            end_sec=data["end_sec"],
            confidence=data.get("confidence")
        )


@dataclass
class LyricLine:
    """
    Line of lyrics with word-level timing.
    
    Supports duet mode with speaker_id.
    """
    words: List[WordTiming]
    speaker_id: Optional[str] = None  # For duets
    
    @property
    def start_sec(self) -> float:
        """Start time of first word."""
        return self.words[0].start_sec if self.words else 0.0
    
    @property
    def end_sec(self) -> float:
        """End time of last word."""
        return self.words[-1].end_sec if self.words else 0.0
    
    @property
    def text(self) -> str:
        """Full line text."""
        return " ".join(w.text for w in self.words)
    
    def to_dict(self) -> dict:
        """Serialize to dictionary."""
        return {
            "words": [w.to_dict() for w in self.words],
            "speaker_id": self.speaker_id
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "LyricLine":
        """Deserialize from dictionary."""
        return cls(
            words=[WordTiming.from_dict(w) for w in data["words"]],
            speaker_id=data.get("speaker_id")
        )


@dataclass
class SongMetadata:
    """
    Song metadata from AcoustID + manual editing.
    
    AcoustID provides MusicBrainz data via Chromaprint fingerprinting.
    """
    title: str
    artist: str
    album: Optional[str] = None
    year: Optional[int] = None
    genre: Optional[str] = None
    language: str = "unknown"  # ISO 639-1 code
    duration_sec: float = 0.0
    cover_art_url: Optional[str] = None
    isrc: Optional[str] = None  # International Standard Recording Code
    musicbrainz_id: Optional[str] = None  # MusicBrainz recording ID
    bpm: Optional[float] = None  # Tempo in beats per minute
    
    def to_dict(self) -> dict:
        """Serialize to dictionary."""
        return {
            "title": self.title,
            "artist": self.artist,
            "album": self.album,
            "year": self.year,
            "genre": self.genre,
            "language": self.language,
            "duration_sec": self.duration_sec,
            "cover_art_url": self.cover_art_url,
            "isrc": self.isrc,
            "musicbrainz_id": self.musicbrainz_id,
            "bpm": self.bpm
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "SongMetadata":
        """Deserialize from dictionary."""
        return cls(
            title=data["title"],
            artist=data["artist"],
            album=data.get("album"),
            year=data.get("year"),
            genre=data.get("genre"),
            language=data.get("language", "unknown"),
            duration_sec=data.get("duration_sec", 0.0),
            cover_art_url=data.get("cover_art_url"),
            isrc=data.get("isrc"),
            musicbrainz_id=data.get("musicbrainz_id"),
            bpm=data.get("bpm")
        )


@dataclass
class KaraokeTrack:
    """
    Complete karaoke-ready song with all components.
    
    This is the top-level data structure stored in the vault.
    """
    song_id: SongId
    metadata: SongMetadata
    stems: Dict[str, AudioStem]  # "vocals", "no_vocals", etc.
    lyrics: List[LyricLine]
    processing_version: str  # Pipeline version for cache invalidation
    created_at: datetime
    
    def to_dict(self) -> dict:
        """Serialize to dictionary."""
        return {
            "song_id": self.song_id.to_dict(),
            "metadata": self.metadata.to_dict(),
            "stems": {k: v.to_dict() for k, v in self.stems.items()},
            "lyrics": [line.to_dict() for line in self.lyrics],
            "processing_version": self.processing_version,
            "created_at": self.created_at.isoformat()
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "KaraokeTrack":
        """Deserialize from dictionary."""
        return cls(
            song_id=SongId.from_dict(data["song_id"]),
            metadata=SongMetadata.from_dict(data["metadata"]),
            stems={k: AudioStem.from_dict(v) for k, v in data["stems"].items()},
            lyrics=[LyricLine.from_dict(line) for line in data["lyrics"]],
            processing_version=data["processing_version"],
            created_at=datetime.fromisoformat(data["created_at"])
        )
    
    def save_json(self, path: Path) -> None:
        """Save to JSON file."""
        path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False))
    
    @classmethod
    def load_json(cls, path: Path) -> "KaraokeTrack":
        """Load from JSON file."""
        data = json.loads(path.read_text())
        return cls.from_dict(data)


class ProcessingStage(Enum):
    """Processing pipeline stages."""
    PENDING = auto()
    FINGERPRINTING = auto()  # Chromaprint fingerprint generation
    SEPARATING = auto()      # Demucs vocal separation
    TRANSCRIBING = auto()    # Faster-Whisper ASR
    ALIGNING = auto()        # WhisperX forced alignment
    READY = auto()           # Successfully processed
    FAILED = auto()          # Processing failed


@dataclass
class ProcessingJob:
    """
    Processing queue job with state tracking and retry logic.
    """
    song_id: SongId
    source_path: Path
    stage: ProcessingStage
    stage_started: datetime
    attempts: int = 0
    error_log: List[str] = field(default_factory=list)
    priority: int = 0  # Higher = processed first
    
    def to_dict(self) -> dict:
        """Serialize to dictionary."""
        return {
            "song_id": self.song_id.to_dict(),
            "source_path": str(self.source_path),
            "stage": self.stage.name,
            "stage_started": self.stage_started.isoformat(),
            "attempts": self.attempts,
            "error_log": self.error_log,
            "priority": self.priority
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "ProcessingJob":
        """Deserialize from dictionary."""
        return cls(
            song_id=SongId.from_dict(data["song_id"]),
            source_path=Path(data["source_path"]),
            stage=ProcessingStage[data["stage"]],
            stage_started=datetime.fromisoformat(data["stage_started"]),
            attempts=data.get("attempts", 0),
            error_log=data.get("error_log", []),
            priority=data.get("priority", 0)
        )
