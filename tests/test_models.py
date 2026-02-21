"""
Test data models serialization and validation.
"""

import pytest
from datetime import datetime
from pathlib import Path

from karaoke_pipeline.models import (
    SongId,
    AudioStem,
    WordTiming,
    LyricLine,
    SongMetadata,
    KaraokeTrack,
    ProcessingStage,
    ProcessingJob,
)


def test_song_id_creation():
    """Test SongId creation and path generation."""
    song_id = SongId.from_audio(
        chromaprint_fp="test_fingerprint_12345",
        separation_params={"model": "htdemucs", "device": "cpu"}
    )
    
    assert song_id.chromaprint_fingerprint
    assert song_id.demucs_hash
    assert len(song_id.chromaprint_fingerprint) == 16
    assert len(song_id.demucs_hash) == 16
    
    # Test path generation
    path = song_id.to_path()
    assert isinstance(path, Path)
    assert len(path.parts) == 3  # ab/cd/abcdef...


def test_song_id_serialization():
    """Test SongId serialization/deserialization."""
    song_id = SongId(
        chromaprint_fingerprint="abcdef1234567890",
        demucs_hash="1234567890abcdef"
    )
    
    # Serialize
    data = song_id.to_dict()
    assert data["chromaprint_fingerprint"] == "abcdef1234567890"
    assert data["demucs_hash"] == "1234567890abcdef"
    
    # Deserialize
    song_id2 = SongId.from_dict(data)
    assert song_id2 == song_id


def test_word_timing():
    """Test WordTiming creation and serialization."""
    word = WordTiming(
        text="hello",
        start_sec=1.5,
        end_sec=2.0,
        confidence=0.95
    )
    
    # Serialize
    data = word.to_dict()
    assert data["text"] == "hello"
    assert data["start_sec"] == 1.5
    assert data["confidence"] == 0.95
    
    # Deserialize
    word2 = WordTiming.from_dict(data)
    assert word2.text == word.text
    assert word2.start_sec == word.start_sec


def test_lyric_line():
    """Test LyricLine with multiple words."""
    words = [
        WordTiming("Hello", 1.0, 1.5, 0.9),
        WordTiming("world", 1.6, 2.0, 0.95),
    ]
    
    line = LyricLine(words=words)
    
    assert line.text == "Hello world"
    assert line.start_sec == 1.0
    assert line.end_sec == 2.0
    
    # Serialize
    data = line.to_dict()
    assert len(data["words"]) == 2
    
    # Deserialize
    line2 = LyricLine.from_dict(data)
    assert line2.text == line.text


def test_song_metadata():
    """Test SongMetadata serialization."""
    metadata = SongMetadata(
        title="Test Song",
        artist="Test Artist",
        album="Test Album",
        year=2024,
        language="en",
        duration_sec=180.5
    )
    
    data = metadata.to_dict()
    assert data["title"] == "Test Song"
    assert data["year"] == 2024
    
    metadata2 = SongMetadata.from_dict(data)
    assert metadata2.title == metadata.title


def test_karaoke_track():
    """Test complete KaraokeTrack serialization."""
    song_id = SongId(
        chromaprint_fingerprint="abcdef1234567890",
        demucs_hash="1234567890abcdef"
    )
    
    metadata = SongMetadata(
        title="Test Song",
        artist="Test Artist",
        duration_sec=180.0
    )
    
    stems = {
        "vocals": AudioStem(
            stem_type="vocals",
            file_path=Path("/test/vocals.wav"),
            duration_sec=180.0,
            sample_rate=44100
        )
    }
    
    lyrics = [
        LyricLine(words=[
            WordTiming("Test", 0.0, 0.5, 0.9),
            WordTiming("lyrics", 0.6, 1.0, 0.95),
        ])
    ]
    
    track = KaraokeTrack(
        song_id=song_id,
        metadata=metadata,
        stems=stems,
        lyrics=lyrics,
        processing_version="1.0.0",
        created_at=datetime.now()
    )
    
    # Serialize
    data = track.to_dict()
    assert data["metadata"]["title"] == "Test Song"
    assert len(data["lyrics"]) == 1
    
    # Deserialize
    track2 = KaraokeTrack.from_dict(data)
    assert track2.metadata.title == track.metadata.title
    assert len(track2.lyrics) == len(track.lyrics)


def test_processing_stage():
    """Test ProcessingStage enum."""
    assert ProcessingStage.PENDING
    assert ProcessingStage.FINGERPRINTING
    assert ProcessingStage.SEPARATING
    assert ProcessingStage.TRANSCRIBING
    assert ProcessingStage.ALIGNING
    assert ProcessingStage.READY
    assert ProcessingStage.FAILED


def test_processing_job():
    """Test ProcessingJob serialization."""
    song_id = SongId(
        chromaprint_fingerprint="abcdef1234567890",
        demucs_hash="1234567890abcdef"
    )
    
    job = ProcessingJob(
        song_id=song_id,
        source_path=Path("/test/audio.mp3"),
        stage=ProcessingStage.PENDING,
        stage_started=datetime.now(),
        attempts=0,
        priority=5
    )
    
    # Serialize
    data = job.to_dict()
    assert data["stage"] == "PENDING"
    assert data["priority"] == 5
    
    # Deserialize
    job2 = ProcessingJob.from_dict(data)
    assert job2.stage == job.stage
    assert job2.priority == job.priority


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
