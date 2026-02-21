"""
Content-Addressed Storage Manager

Manages hierarchical file system storage for karaoke tracks with automatic
deduplication via content addressing.
"""

from pathlib import Path
from typing import Optional, Dict
import shutil
import json
from datetime import datetime

from .models import KaraokeTrack, SongId, AudioStem


class StorageManager:
    """
    Manages content-addressed storage in karaoke vault.
    
    Directory structure:
        karaoke_vault/
        ├── songs/          # Content-addressed storage (ab/cd/abcdef.../)
        ├── cache/          # Intermediate artifacts
        │   ├── demucs/
        │   ├── whisper/
        │   └── acoustid/
        ├── queue/          # Processing queue
        │   ├── pending/
        │   ├── processing/
        │   └── failed/
        └── index/          # Symlinks for browsing
            ├── by_artist/
            ├── by_language/
            └── by_title/
    """
    
    def __init__(self, vault_path: Path):
        """
        Initialize storage manager.
        
        Args:
            vault_path: Root path for karaoke vault
        """
        self.vault_path = Path(vault_path).expanduser().resolve()
        self.songs_dir = self.vault_path / "songs"
        self.cache_dir = self.vault_path / "cache"
        self.queue_dir = self.vault_path / "queue"
        self.index_dir = self.vault_path / "index"
        
    def create_vault_structure(self) -> None:
        """Create vault directory structure if it doesn't exist."""
        # Main directories
        self.songs_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.queue_dir.mkdir(parents=True, exist_ok=True)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        
        # Cache subdirectories
        (self.cache_dir / "demucs").mkdir(exist_ok=True)
        (self.cache_dir / "whisper").mkdir(exist_ok=True)
        (self.cache_dir / "acoustid").mkdir(exist_ok=True)
        
        # Queue subdirectories
        (self.queue_dir / "pending").mkdir(exist_ok=True)
        (self.queue_dir / "processing").mkdir(exist_ok=True)
        (self.queue_dir / "failed").mkdir(exist_ok=True)
        
        # Index subdirectories
        (self.index_dir / "by_artist").mkdir(exist_ok=True)
        (self.index_dir / "by_language").mkdir(exist_ok=True)
        (self.index_dir / "by_title").mkdir(exist_ok=True)
        
    def get_song_path(self, song_id: SongId) -> Path:
        """
        Get storage path for song.
        
        Args:
            song_id: Song identifier
            
        Returns:
            Path to song directory (ab/cd/abcdef.../)
        """
        return self.songs_dir / song_id.to_path()
    
    def song_exists(self, song_id: SongId) -> bool:
        """
        Check if song already exists in vault.
        
        Args:
            song_id: Song identifier
            
        Returns:
            True if song exists
        """
        song_path = self.get_song_path(song_id)
        metadata_file = song_path / "metadata.json"
        return metadata_file.exists()
    
    def save_song(self, track: KaraokeTrack, stem_files: Dict[str, Path]) -> Path:
        """
        Save karaoke track to vault with content-addressed storage.
        
        Args:
            track: KaraokeTrack to save
            stem_files: Dict mapping stem type to source file path
            
        Returns:
            Path to saved song directory
        """
        song_path = self.get_song_path(track.song_id)
        song_path.mkdir(parents=True, exist_ok=True)
        
        # Create subdirectories
        stems_dir = song_path / "stems"
        lyrics_dir = song_path / "lyrics"
        stems_dir.mkdir(exist_ok=True)
        lyrics_dir.mkdir(exist_ok=True)
        
        # Copy stem files
        for stem_type, source_path in stem_files.items():
            dest_path = stems_dir / f"{stem_type}.wav"
            if source_path != dest_path:  # Avoid copying to itself
                shutil.copy2(source_path, dest_path)
        
        # Save lyrics in multiple formats
        self._save_lyrics(track, lyrics_dir)
        
        # Save metadata
        metadata_file = song_path / "metadata.json"
        track.save_json(metadata_file)
        
        # Save stems metadata
        stems_metadata = {
            stem_type: stem.to_dict()
            for stem_type, stem in track.stems.items()
        }
        stems_file = stems_dir / "stems.json"
        stems_file.write_text(json.dumps(stems_metadata, indent=2))
        
        # Create version tracking
        self._update_versions(song_path, track)
        
        return song_path
    
    def load_song(self, song_id: SongId) -> Optional[KaraokeTrack]:
        """
        Load karaoke track from vault.
        
        Args:
            song_id: Song identifier
            
        Returns:
            KaraokeTrack or None if not found
        """
        song_path = self.get_song_path(song_id)
        metadata_file = song_path / "metadata.json"
        
        if not metadata_file.exists():
            return None
        
        return KaraokeTrack.load_json(metadata_file)
    
    def _save_lyrics(self, track: KaraokeTrack, lyrics_dir: Path) -> None:
        """Save lyrics in multiple formats."""
        # Save aligned JSON (word-level timing)
        aligned_file = lyrics_dir / "aligned.json"
        lyrics_data = [line.to_dict() for line in track.lyrics]
        aligned_file.write_text(json.dumps(lyrics_data, indent=2, ensure_ascii=False))
        
        # Save raw LRC (line-level timing)
        lrc_file = lyrics_dir / "raw.lrc"
        lrc_content = self._generate_lrc(track.lyrics)
        lrc_file.write_text(lrc_content, encoding="utf-8")
    
    def _generate_lrc(self, lyrics: list) -> str:
        """Generate LRC format from lyrics."""
        lrc_lines = []
        for line in lyrics:
            start_mm = int(line.start_sec // 60)
            start_ss = line.start_sec % 60
            lrc_lines.append(f"[{start_mm:02d}:{start_ss:05.2f}]{line.text}")
        return "\n".join(lrc_lines)
    
    def _update_versions(self, song_path: Path, track: KaraokeTrack) -> None:
        """Update version tracking for re-processing."""
        versions_file = song_path / "versions.json"
        
        versions = []
        if versions_file.exists():
            versions = json.loads(versions_file.read_text())
        
        versions.append({
            "processing_version": track.processing_version,
            "created_at": track.created_at.isoformat(),
            "metadata": track.metadata.to_dict()
        })
        
        versions_file.write_text(json.dumps(versions, indent=2))
    
    def create_index_symlink(
        self,
        song_id: SongId,
        index_type: str,
        index_key: str
    ) -> None:
        """
        Create symlink in index directory for browsing.
        
        Args:
            song_id: Song identifier
            index_type: Index type (by_artist, by_title, by_language)
            index_key: Key for indexing (artist name, title, language code)
        """
        song_path = self.get_song_path(song_id)
        index_path = self.index_dir / index_type / index_key
        index_path.mkdir(parents=True, exist_ok=True)
        
        link_path = index_path / str(song_id)
        if not link_path.exists():
            link_path.symlink_to(song_path, target_is_directory=True)
    
    def get_cache_path(self, cache_type: str, cache_key: str) -> Path:
        """
        Get cache file path.
        
        Args:
            cache_type: Cache type (demucs, whisper, acoustid)
            cache_key: Cache key (hash)
            
        Returns:
            Path to cache file
        """
        return self.cache_dir / cache_type / f"{cache_key}.json"
    
    def cache_exists(self, cache_type: str, cache_key: str) -> bool:
        """Check if cache entry exists."""
        return self.get_cache_path(cache_type, cache_key).exists()
    
    def save_cache(self, cache_type: str, cache_key: str, data: dict) -> None:
        """Save data to cache."""
        cache_path = self.get_cache_path(cache_type, cache_key)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(data, indent=2))
    
    def load_cache(self, cache_type: str, cache_key: str) -> Optional[dict]:
        """Load data from cache."""
        cache_path = self.get_cache_path(cache_type, cache_key)
        if not cache_path.exists():
            return None
        return json.loads(cache_path.read_text())
