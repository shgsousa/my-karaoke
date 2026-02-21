#!/usr/bin/env python3
"""
Karaoke Pipeline for WSL2 on Snapdragon X Elite
Full pipeline: Chromaprint → Demucs → WhisperX → Vault Storage
"""

import os
import sys
import json
import subprocess
import tempfile
import argparse
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Tuple
import warnings

# Suppress torch warnings for cleaner output
warnings.filterwarnings("ignore", category=UserWarning)

# Import new data architecture
from .models import (
    SongId,
    AudioStem,
    WordTiming,
    LyricLine,
    SongMetadata,
    KaraokeTrack,
    ProcessingStage,
)
from .storage import StorageManager
from .database import DatabaseManager
from .fingerprint import compute_chromaprint, lookup_metadata
from .config import VAULT_PATH, DATABASE_PATH, PROCESSING_VERSION
from .config import VAULT_PATH, DATABASE_PATH, PROCESSING_VERSION
from .lyrics_utils import sanitize_lyrics, detect_bpm, align_user_lyrics_to_transcription
from .lyrics_fetcher import LyricsFetcher


# Legacy compatibility: map old names to new models
KaraokeWord = WordTiming
KaraokeLine = LyricLine


class DemucsSeparator:
    """Handle vocal separation using Demucs."""
    
    def __init__(self, model: str = "htdemucs", device: str = "cpu", shifts: int = 1):
        self.model = model
        self.device = device
        self.shifts = shifts
        self.output_dir = None
        
    def separate(self, audio_path: str) -> Dict[str, str]:
        """
        Separate audio into stems.
        Returns dict with paths to separated stems.
        """
        audio_path = Path(audio_path).resolve()
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
        
        # Create temp output directory
        self.output_dir = Path(tempfile.mkdtemp(prefix="demucs_"))
        
        print(f"🔊 Separating vocals using Demucs ({self.model})...")
        print(f"   Input: {audio_path}")
        
        cmd = [
            "python", "-m", "demucs.separate",
            "-n", self.model,
            "--device", self.device,
            "--shifts", str(self.shifts),
            "--two-stems", "vocals",
            "--out", str(self.output_dir),
            str(audio_path)
        ]
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True
            )
        except subprocess.CalledProcessError as e:
            print(f"Demucs failed: {e.stderr}")
            raise
        except FileNotFoundError:
            print("❌ Demucs not found. Install with: pip install demucs")
            raise
        
        # Find output files
        model_dir = self.output_dir / self.model / audio_path.stem
        vocals_path = model_dir / "vocals.wav"
        no_vocals_path = model_dir / "no_vocals.wav"
        
        if not vocals_path.exists():
            raise RuntimeError(f"Vocals file not found at expected path: {vocals_path}")
        
        print(f"   ✓ Vocals: {vocals_path}")
        print(f"   ✓ Instrumental: {no_vocals_path}")
        
        return {
            "vocals": str(vocals_path),
            "no_vocals": str(no_vocals_path),
            "model_dir": str(model_dir)
        }


class WhisperXTranscriber:
    """Multilingual ASR with faster-whisper + word-level alignment using WhisperX."""
    
    def __init__(
        self,
        model_name: str = "large-v2",
        device: str = "cpu",
        compute_type: str = "int8",  # int8 for faster CPU inference on ARM
        batch_size: int = 4,
        language: Optional[str] = None  # ISO 639-1 language code (e.g., 'en', 'es', 'pt')
    ):
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self.batch_size = batch_size
        self.language = language  # User-specified language
        self.model = None
        self.align_model = None
        self.align_metadata = None
        
    def _load_models(self):
        """Lazy load models on first use."""
        if self.model is not None:
            return
            
        print(f"🧠 Loading Faster-Whisper model: {self.model_name}...")
        
        from faster_whisper import WhisperModel
        
        # Load Faster-Whisper model
        self.model = WhisperModel(
            self.model_name,
            device=self.device,
            compute_type=self.compute_type
        )
        print("   ✓ Faster-Whisper model loaded")
        
    def transcribe(self, audio_path: str) -> List[LyricLine]:
        """
        Transcribe audio and return verse-level segments.
        Uses Faster-Whisper for high speed and stability.
        """
        self._load_models()
        
        print(f"🎤 Transcribing: {audio_path}")
        
        # 1. Transcribe with Faster-Whisper
        if self.language:
            print(f"   Using specified language: {self.language}")
            segments, info = self.model.transcribe(
                audio_path, 
                beam_size=5, 
                language=self.language
            )
            detected_language = self.language
        else:
            segments, info = self.model.transcribe(audio_path, beam_size=5)
            detected_language = info.language
            print(f"   ✓ Detected language: {detected_language}")
        
        # 2. Convert to LyricLine (bunched words per segment)
        print("   ✓ Returning raw segments (sticking to transcription timing)")
        lyric_lines = []
        for segment in segments:
            # Skip very short segments
            if segment.end - segment.start < 0.1:
                continue

            words = [WordTiming(
                text=w,
                start_sec=segment.start,
                end_sec=segment.end,
                confidence=segment.avg_logprob
            ) for w in segment.text.strip().split()]
            
            if words:
                lyric_lines.append(LyricLine(words=words))
        
        print(f"   ✓ Extracted {len(lyric_lines)} lines")
        return lyric_lines
    
    def align_lyrics(
        self, 
        audio_path: str, 
        lyrics_path: Optional[str] = None, 
        lyrics_text: Optional[str] = None,
        language: Optional[str] = None
    ) -> List[LyricLine]:
        """
        Align provided lyrics text to audio by aligning to a generated transcription.
        
        Args:
            audio_path: Path to audio file
            lyrics_path: Path to lyrics text file
            lyrics_text: Raw lyrics string (if lyrics_path not provided)
            language: ISO 639-1 language code
            
        Returns:
            List of LyricLine objects with word-level timing
        """
        print(f"🎤 Aligning lyrics to audio: {audio_path}")
        
        # 1. Load User Lyrics
        final_lyrics_text = ""
        
        if lyrics_path:
            try:
                with open(lyrics_path, 'r', encoding='utf-8') as f:
                    final_lyrics_text = f.read().strip()
                print(f"   ✓ Loaded lyrics file: {len(final_lyrics_text)} characters")
            except Exception as e:
                raise ValueError(f"Failed to load lyrics file: {e}")
        elif lyrics_text:
            final_lyrics_text = lyrics_text.strip()
            print(f"   ✓ Using provided lyrics text: {len(final_lyrics_text)} characters")
        else:
            raise ValueError("Either lyrics_path or lyrics_text must be provided")
        
        if not final_lyrics_text:
            raise ValueError("Lyrics are empty")
        
        # 2. Transcribe Audio (to get precise potential timestamps)
        # We use the standard transcription pipeline which uses raw segments for stability
        print("   Generating transcription for alignment reference...")
        
        # Temporarily suppress output from transcribe to avoid clutter? 
        # No, let user see progress.
        if language:
            self.language = language # content coupling, but simple
            
        # Use raw transcription segments for alignment to avoid WhisperX artifacts
        transcribed_lines = self.transcribe(audio_path)
        
        if not transcribed_lines:
             raise RuntimeError("Transcription failed to generate any lines")
             
        # 3. Align User Lyrics to Transcription timestamps
        print("   Mapping timestamps to user lyrics...")
        aligned_lines = align_user_lyrics_to_transcription(final_lyrics_text, transcribed_lines)
        
        print(f"   ✓ Alignment complete: {len(aligned_lines)} lines")
        
        return aligned_lines


class KaraokeFormatter:
    """Format karaoke output in various formats."""
    
    @staticmethod
    def to_lrc(lines: List[KaraokeLine], enhanced: bool = True) -> str:
        """
        Generate LRC format lyrics.
        enhanced=True includes per-word timing for advanced players.
        """
        lrc_lines = []
        
        for line in lines:
            start_mm = int(line.start // 60)
            start_ss = line.start % 60
            
            if enhanced:
                # Enhanced LRC with word-level timing: [mm:ss.xx]word1[mm:ss.xx]word2...
                line_str = f"[{start_mm:02d}:{start_ss:05.2f}]"
                
                for i, word in enumerate(line.words):
                    word_mm = int(word.start // 60)
                    word_ss = word.start % 60
                    line_str += word.word
                    
                    # Add timing for next word or end of line
                    if i < len(line.words) - 1:
                        next_word = line.words[i + 1]
                        next_mm = int(next_word.start // 60)
                        next_ss = next_word.start % 60
                        line_str += f"[{next_mm:02d}:{next_ss:05.2f}]"
                    else:
                        end_mm = int(word.end // 60)
                        end_ss = word.end % 60
                        line_str += f"[{end_mm:02d}:{end_ss:05.2f}]"
                
                lrc_lines.append(line_str)
            else:
                # Standard LRC: just line-level timing
                lrc_lines.append(f"[{start_mm:02d}:{start_ss:05.2f}]{line.text}")
        
        return "\n".join(lrc_lines)
    
    @staticmethod
    def to_srt(lines: List[KaraokeLine]) -> str:
        """Generate SRT subtitle format."""
        srt_entries = []
        
        for i, line in enumerate(lines, 1):
            start_time = KaraokeFormatter._seconds_to_srt_time(line.start)
            end_time = KaraokeFormatter._seconds_to_srt_time(line.end)
            
            entry = f"{i}\n{start_time} --> {end_time}\n{line.text}\n"
            srt_entries.append(entry)
        
        return "\n".join(srt_entries)
    
    @staticmethod
    def to_json(lines: List[KaraokeLine], 
                vocals_path: Optional[str] = None,
                instrumental_path: Optional[str] = None,
                metadata: Optional[Dict] = None) -> str:
        """Generate rich JSON format for frontend apps."""
        data = {
            "version": "1.0",
            "format": "karaoke",
            "lines": []
        }
        
        if vocals_path:
            data["vocals_path"] = vocals_path
        if instrumental_path:
            data["instrumental_path"] = instrumental_path
        if metadata:
            data["metadata"] = metadata
        
        for line in lines:
            line_data = {
                "start": round(line.start, 3),
                "end": round(line.end, 3),
                "text": line.text,
                "words": [
                    {
                        "word": w.word,
                        "start": round(w.start, 3),
                        "end": round(w.end, 3),
                        "confidence": round(w.confidence, 3) if w.confidence else None
                    }
                    for w in line.words
                ]
            }
            data["lines"].append(line_data)
        
        return json.dumps(data, indent=2, ensure_ascii=False)
    
    @staticmethod
    def _seconds_to_srt_time(seconds: float) -> str:
        """Convert seconds to SRT time format: HH:MM:SS,mmm"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60
        millis = int((secs % 1) * 1000)
        secs = int(secs)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


class KaraokePipeline:
    """Complete pipeline from audio file to karaoke vault storage."""
    
    def __init__(
        self,
        demucs_model: str = "htdemucs",
        demucs_shifts: int = 1,
        whisper_model: str = "large-v2",
        device: str = "cpu",
        output_dir: Optional[str] = None,
        use_vault: bool = True,
        language: Optional[str] = None,  # ISO 639-1 language code
        lyrics_path: Optional[str] = None  # Path to lyrics text file
    ):
        self.language = language
        self.lyrics_path = lyrics_path
        self.separator = DemucsSeparator(demucs_model, device, demucs_shifts)
        self.transcriber = WhisperXTranscriber(whisper_model, device, language=language)
        self.formatter = KaraokeFormatter()
        self.lyrics_fetcher = LyricsFetcher()
        
        # New architecture components
        self.use_vault = use_vault
        if use_vault:
            vault_path = Path(output_dir) if output_dir else VAULT_PATH
            self.storage = StorageManager(vault_path)
            self.storage.create_vault_structure()
            self.database = DatabaseManager(vault_path / "karaoke.db")
        else:
            # Legacy mode: output to directory
            self.output_dir = Path(output_dir) if output_dir else Path.cwd()
            self.storage = None
            self.database = None
        
    def process(
        self,
        audio_path: str,
        formats: List[str] = ["json", "lrc", "srt"],
        keep_stems: bool = False
    ) -> Dict[str, str]:
        """
        Run full pipeline on audio file.
        
        Args:
            audio_path: Path to input audio file
            formats: List of output formats to generate
            keep_stems: If True, keep separated audio files
        
        Returns:
            Dict mapping format names to output file paths
        """
        audio_path = Path(audio_path).resolve()
        song_name = audio_path.stem
        
        print(f"\n{'='*60}")
        print(f"🎵 Processing: {song_name}")
        print(f"{'='*60}\n")
        
        # Step 1: Generate Chromaprint fingerprint
        chromaprint_fp = None
        acoustid_metadata = None
        
        if self.use_vault:
            print("🔍 Generating audio fingerprint...")
            
            # Try fingerprinting
            try:
                chromaprint_fp = compute_chromaprint(audio_path)
                print(f"   ✓ Fingerprint: {chromaprint_fp[:32]}...")
            except Exception as e:
                print(f"   ⚠ Fingerprinting failed: {e}")
                print("   Continuing without fingerprint...")
            
            # Try metadata lookup (only if fingerprinting succeeded)
            if chromaprint_fp:
                try:
                    acoustid_metadata = lookup_metadata(audio_path)
                    if acoustid_metadata:
                        print(f"   ✓ Found metadata: {acoustid_metadata.get('title')} - {acoustid_metadata.get('artist')}")
                except Exception as e:
                    print(f"   ⚠ Metadata lookup failed: {e}")
                
                # Check for duplicates early (before expensive processing)
                try:
                    separation_params = {
                        "model": self.separator.model,
                        "device": self.separator.device,
                        "shifts": self.separator.shifts
                    }
                    song_id = SongId.from_audio(chromaprint_fp, separation_params)
                    
                    if self.storage.song_exists(song_id):
                        existing_song = self.database.get_song(song_id)
                        action = self._prompt_duplicate_action(song_id, existing_song, acoustid_metadata)
                        
                        if action == "skip":
                            print(f"   ⏭ Skipping - using existing entry")
                            return {"vault_path": str(self.storage.get_song_path(song_id))}
                        elif action == "update_metadata":
                            return self._update_metadata_only(song_id, acoustid_metadata)
                        elif action == "replace_reuse_stems":
                            # Load existing stems and skip Demucs
                            stems = self._load_existing_stems(song_id)
                            print(f"   🔄 Replacing entry - reusing stems, re-transcribing...")
                        else:
                            # Full replace - run entire pipeline
                            print(f"   🔄 Replacing existing entry - reprocessing...")
                except Exception as e:
                    print(f"   ⚠ Duplicate check failed: {e}")
                    print("   Continuing with processing...")
        
        # Step 2: Separate vocals (if not reusing stems)
        if 'stems' not in locals():
            stems = self.separator.separate(audio_path)
        
        # Step 3: Transcribe and align
        lyrics = None
        
        # 3a. Use provided lyrics file
        if self.lyrics_path:
            lyrics = self.transcriber.align_lyrics(
                stems["vocals"], 
                lyrics_path=self.lyrics_path, 
                language=self.language
            )
        
        # 3b. Try to fetch lyrics automatically
        elif acoustid_metadata:
            title = acoustid_metadata.get("title")
            artist = acoustid_metadata.get("artist")
            
            if title and artist:
                fetched_text = self.lyrics_fetcher.fetch_lyrics(title, artist)
                if fetched_text:
                    try:
                        lyrics = self.transcriber.align_lyrics(
                            stems["vocals"],
                            lyrics_text=fetched_text,
                            language=self.language
                        )
                    except Exception as e:
                        print(f"   ⚠ Alignment with fetched lyrics failed: {e}")
                        print("   Falling back to raw transcription...")
        
        # 3c. Fallback to raw transcription
        if not lyrics:
            # Transcribe from audio
            lyrics = self.transcriber.transcribe(stems["vocals"])
       
        if not lyrics:
            raise RuntimeError("No lyrics detected in audio")
       
        
        # Step 4: Create metadata
        
        # Step 3.5: Sanitize lyrics timing artifacts
        print("   ✓ Sanitizing lyrics timing...")
        lyrics = sanitize_lyrics(lyrics)
        
        
        # Step 3.6: Detect BPM for tempo-aware playback
        print("   🎵 Detecting tempo...")
        bpm = detect_bpm(audio_path)
        if bpm:
            print(f"   ✓ Detected BPM: {bpm:.1f}")
        
        
        # Step 4: Create metadata
        if self.use_vault and acoustid_metadata:
            metadata = SongMetadata(
                title=acoustid_metadata.get("title", song_name),
                artist=acoustid_metadata.get("artist", "Unknown"),
                album=acoustid_metadata.get("album"),
                year=int(acoustid_metadata["year"]) if acoustid_metadata.get("year") else None,
                language=self.transcriber.align_metadata.get("language", "unknown") if self.transcriber.align_metadata else "unknown",
                duration_sec=lyrics[-1].end_sec if lyrics else 0.0,
                cover_art_url=acoustid_metadata.get("cover_art_url"),
                musicbrainz_id=acoustid_metadata.get("musicbrainz_id"),
                bpm=bpm
            )
        else:
            metadata = SongMetadata(
                title=song_name,
                artist="Unknown",
                language=self.transcriber.align_metadata.get("language", "unknown") if self.transcriber.align_metadata else "unknown",
                duration_sec=lyrics[-1].end_sec if lyrics else 0.0,
                bpm=bpm
            )
        
        # Step 5: Save to vault or legacy output
        if self.use_vault and chromaprint_fp:
            return self._save_to_vault(
                audio_path, chromaprint_fp, stems, lyrics, metadata, keep_stems
            )
        else:
            return self._save_legacy(
                audio_path, stems, lyrics, metadata, formats, keep_stems
            )
    
    def _prompt_duplicate_action(
        self,
        song_id: SongId,
        existing_song: Dict,
        new_metadata: Optional[Dict]
    ) -> str:
        """
        Prompt user for action when duplicate song is detected.
        
        Returns: "skip", "update_metadata", "replace_reuse_stems", or "replace"
        """
        print(f"\n⚠️  Duplicate song detected!")
        print(f"   Song ID: {song_id}")
        if existing_song is None:
            existing_song = {}
            
        print(f"\n   Existing entry:")
        print(f"     Title: {existing_song.get('title', 'Unknown')}")
        print(f"     Artist: {existing_song.get('artist', 'Unknown')}")
        print(f"     Processed: {existing_song.get('created_at', 'Unknown')}")
        
        if new_metadata:
            print(f"\n   New metadata from AcoustID:")
            print(f"     Title: {new_metadata.get('title', 'Unknown')}")
            print(f"     Artist: {new_metadata.get('artist', 'Unknown')}")
        
        print(f"\n   Options:")
        print(f"     [s] Skip - Use existing entry (no processing)")
        print(f"     [u] Update metadata - Keep audio/lyrics, update metadata only")
        print(f"     [t] Re-transcribe - Reuse stems, re-run transcription")
        print(f"     [r] Replace - Reprocess everything (Demucs + transcription)")
        
        while True:
            choice = input("\n   Your choice (s/u/t/r): ").strip().lower()
            if choice in ['s', 'skip']:
                return "skip"
            elif choice in ['u', 'update', 'update_metadata']:
                return "update_metadata"
            elif choice in ['t', 'transcribe', 'replace_reuse_stems']:
                return "replace_reuse_stems"
            elif choice in ['r', 'replace']:
                return "replace"
            else:
                print(f"   Invalid choice. Please enter 's', 'u', 't', or 'r'")
    
    def _update_metadata_only(
        self,
        song_id: SongId,
        new_metadata: Optional[Dict]
    ) -> Dict[str, str]:
        """
        Update only the metadata for an existing song.
        """
        if not new_metadata:
            print("   ⚠ No new metadata available - skipping update")
            return {"vault_path": str(self.storage.get_song_path(song_id))}
        
        print(f"\n💾 Updating metadata...")
        
        # 1. Update database
        self.database.update_song_metadata(
            song_id=song_id,
            title=new_metadata.get("title"),
            artist=new_metadata.get("artist"),
            album=new_metadata.get("album"),
            year=int(new_metadata["year"]) if new_metadata.get("year") else None,
            cover_art_url=new_metadata.get("cover_art_url"),
            musicbrainz_id=new_metadata.get("musicbrainz_id")
        )
        print(f"   ✓ Database updated")
        
        # 2. Update storage (metadata.json)
        try:
            track = self.storage.load_song(song_id)
            if track:
                # Update track metadata
                track.metadata.title = new_metadata.get("title", track.metadata.title)
                track.metadata.artist = new_metadata.get("artist", track.metadata.artist)
                track.metadata.album = new_metadata.get("album", track.metadata.album)
                if new_metadata.get("year"):
                    track.metadata.year = int(new_metadata["year"])
                if new_metadata.get("cover_art_url"):
                    track.metadata.cover_art_url = new_metadata["cover_art_url"]
                if new_metadata.get("musicbrainz_id"):
                    track.metadata.musicbrainz_id = new_metadata["musicbrainz_id"]
                
                # Save updated metadata.json
                song_path = self.storage.get_song_path(song_id)
                metadata_file = song_path / "metadata.json"
                track.save_json(metadata_file)
                print(f"   ✓ Storage (metadata.json) updated")
                
                # Re-create index symlinks with new metadata
                self.storage.create_index_symlink(song_id, "by_artist", track.metadata.artist)
                self.storage.create_index_symlink(song_id, "by_title", track.metadata.title)
                print(f"   ✓ Index symlinks updated")
            else:
                print(f"   ⚠ Could not load song from storage to update metadata.json")
        except Exception as e:
            print(f"   ⚠ Failed to update storage: {e}")
            
        print(f"\n{'='*60}")
        print(f"✅ Complete! Metadata updated")
        print(f"{'='*60}\n")
        
        return {"vault_path": str(self.storage.get_song_path(song_id))}
    
    def _load_existing_stems(self, song_id: SongId) -> Dict[str, str]:
        """
        Load existing stems from vault for re-transcription.
        
        Args:
            song_id: Song identifier
            
        Returns:
            Dict with paths to vocals.wav and no_vocals.wav
        """
        song_path = self.storage.get_song_path(song_id)
        stems_dir = song_path / "stems"
        
        vocals_path = stems_dir / "vocals.wav"
        no_vocals_path = stems_dir / "no_vocals.wav"
        
        if not vocals_path.exists():
            raise FileNotFoundError(f"Existing stems not found at {stems_dir}")
        
        print(f"   ✓ Loaded existing stems from vault")
        
        return {
            "vocals": str(vocals_path),
            "no_vocals": str(no_vocals_path)
        }
    
    def _save_to_vault(
        self,
        audio_path: Path,
        chromaprint_fp: str,
        stems: Dict[str, str],
        lyrics: List[LyricLine],
        metadata: SongMetadata,
        keep_stems: bool
    ) -> Dict[str, str]:
        """Save processed song to vault with content-addressed storage."""
        import torchaudio
        
        print(f"\n💾 Saving to vault...")
        
        # Generate SongId from fingerprint
        separation_params = {
            "model": self.separator.model,
            "device": self.separator.device
        }
        song_id = SongId.from_audio(chromaprint_fp, separation_params)
        
        # Note: Duplicate check now happens earlier in process() method
        # to avoid expensive processing. If we reach here, either it's a new song
        # or user chose to replace the existing entry.
        
        # Get audio info for stems
        audio_info = torchaudio.info(stems["vocals"])
        
        # Create AudioStem objects
        audio_stems = {}
        stem_files = {}
        for stem_type in ["vocals", "no_vocals"]:
            if stem_type in stems:
                stem_path = Path(stems[stem_type])
                audio_stems[stem_type] = AudioStem(
                    stem_type=stem_type,
                    file_path=stem_path,
                    duration_sec=metadata.duration_sec,
                    sample_rate=audio_info.sample_rate
                )
                stem_files[stem_type] = stem_path
        
        # Create KaraokeTrack
        track = KaraokeTrack(
            song_id=song_id,
            metadata=metadata,
            stems=audio_stems,
            lyrics=lyrics,
            processing_version=PROCESSING_VERSION,
            created_at=datetime.now()
        )
        
        # Save to storage
        song_path = self.storage.save_song(track, stem_files)
        print(f"   ✓ Saved to vault: {song_path}")
        
        # Add to database
        self.database.add_song(
            song_id=song_id,
            metadata=metadata,
            file_path=str(song_path),
            processing_version=PROCESSING_VERSION,
            created_at=track.created_at
        )
        self.database.add_lyrics(song_id, lyrics, source="whisperx")
        print(f"   ✓ Added to database")
        
        # Create index symlinks
        self.storage.create_index_symlink(song_id, "by_artist", metadata.artist)
        self.storage.create_index_symlink(song_id, "by_title", metadata.title)
        self.storage.create_index_symlink(song_id, "by_language", metadata.language)
        
        # Cleanup temp files if not keeping stems
        if not keep_stems and self.separator.output_dir:
            import shutil
            shutil.rmtree(self.separator.output_dir, ignore_errors=True)
        
        print(f"\n{'='*60}")
        print(f"✅ Complete! Song saved to vault")
        print(f"   ID: {song_id}")
        print(f"   Path: {song_path}")
        print(f"{'='*60}\n")
        
        return {
            "vault_path": str(song_path),
            "song_id": str(song_id),
            "metadata": metadata.to_dict()
        }
    
    def _save_legacy(
        self,
        audio_path: Path,
        stems: Dict[str, str],
        lyrics: List[LyricLine],
        metadata: SongMetadata,
        formats: List[str],
        keep_stems: bool
    ) -> Dict[str, str]:
        """Save to legacy directory structure (backward compatibility)."""
        song_name = audio_path.stem
        song_output_dir = self.output_dir / f"{song_name}_karaoke"
        song_output_dir.mkdir(parents=True, exist_ok=True)
        
        print(f"\n📝 Generating karaoke files...")
        
        outputs = {}
        legacy_metadata = {
            "source_file": str(audio_path),
            "demucs_model": self.separator.model,
            "whisper_model": self.transcriber.model_name,
            "language": metadata.language
        }
        
        # Copy stems to output if requested
        if keep_stems:
            import shutil
            vocals_dest = song_output_dir / "vocals.wav"
            inst_dest = song_output_dir / "instrumental.wav"
            shutil.copy(stems["vocals"], vocals_dest)
            shutil.copy(stems["no_vocals"], inst_dest)
            outputs["vocals"] = str(vocals_dest)
            outputs["instrumental"] = str(inst_dest)
            print(f"   ✓ Saved stems to {song_output_dir}")
        
        # Generate requested formats
        if "json" in formats:
            json_path = song_output_dir / "lyrics.json"
            json_content = self.formatter.to_json(
                lyrics,
                stems["vocals"] if not keep_stems else str(vocals_dest),
                stems["no_vocals"] if not keep_stems else str(inst_dest),
                legacy_metadata
            )
            json_path.write_text(json_content, encoding="utf-8")
            outputs["json"] = str(json_path)
            print(f"   ✓ JSON: {json_path}")
        
        if "lrc" in formats:
            lrc_path = song_output_dir / "lyrics.lrc"
            lrc_content = self.formatter.to_lrc(lyrics, enhanced=True)
            lrc_path.write_text(lrc_content, encoding="utf-8")
            outputs["lrc"] = str(lrc_path)
            print(f"   ✓ LRC (enhanced): {lrc_path}")
        
        if "srt" in formats:
            srt_path = song_output_dir / "lyrics.srt"
            srt_content = self.formatter.to_srt(lyrics)
            srt_path.write_text(srt_content, encoding="utf-8")
            outputs["srt"] = str(srt_path)
            print(f"   ✓ SRT: {srt_path}")
        
        # Cleanup temp files
        if not keep_stems:
            import shutil
            shutil.rmtree(self.separator.output_dir, ignore_errors=True)
        
        print(f"\n{'='*60}")
        print(f"✅ Complete! Output in: {song_output_dir}")
        print(f"{'='*60}\n")
        
        return outputs


def check_dependencies():
    """Verify all required packages are installed."""
    required = {
        "demucs": "pip install demucs",
        "whisperx": "pip install git+https://github.com/m-bain/whisperx.git",
        "faster_whisper": "pip install faster-whisper",
        "torch": "pip install torch torchaudio",
        "torchaudio": "pip install torchaudio",
    }
    
    missing = []
    for package, install_cmd in required.items():
        try:
            __import__(package)
        except ImportError:
            missing.append((package, install_cmd))
    
    if missing:
        print("❌ Missing dependencies:")
        for pkg, cmd in missing:
            print(f"   - {pkg}: {cmd}")
        print("\nInstall all with:")
        print("pip install demucs torch torchaudio")
        print("pip install git+https://github.com/m-bain/whisperx.git")
        sys.exit(1)
    
    print("✅ All dependencies found")


def main():
    parser = argparse.ArgumentParser(
        description="Karaoke Pipeline: Audio → Vocals → Aligned Lyrics",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Basic usage
  python karaoke_pipeline.py song.mp3
  
  # Fast mode with smaller model
  python karaoke_pipeline.py song.mp3 --whisper-model small
  
  # Keep separated audio files
  python karaoke_pipeline.py song.mp3 --keep-stems
  
  # Custom output directory
  python karaoke_pipeline.py song.mp3 -o /mnt/c/Users/You/Music/Karaoke
        """
    )
    
    parser.add_argument("audio", nargs="?", help="Input audio file (mp3, wav, flac, etc.)")
    parser.add_argument("-o", "--output", help="Output directory (default: current)")
    parser.add_argument("--demucs-model", default="htdemucs",
                        choices=["htdemucs", "htdemucs_ft", "hdemucs", "demucs"],
                        help="Demucs model for separation")
    parser.add_argument("--demucs-shifts", type=int, default=1,
                        help="Number of random shifts for better quality (default: 1, try 5-10)")
    parser.add_argument("--whisper-model", default="large-v2",
                        choices=["tiny", "base", "small", "medium", "large-v1", 
                                "large-v2", "large-v3"],
                        help="Whisper model size")
    parser.add_argument("--formats", default="json,lrc,srt",
                        help="Comma-separated output formats")
    parser.add_argument("--keep-stems", action="store_true",
                        help="Keep separated vocal/instrumental files")
    parser.add_argument("--device", default="cpu", help="torch device")
    parser.add_argument("--language", default=None,
                        help="Input language (ISO 639-1 code, e.g., 'en', 'es', 'pt'). Auto-detect if not specified.")
    parser.add_argument("--lyrics", default=None,
                        help="Path to lyrics text file. Skips transcription, only aligns text to audio.")
    parser.add_argument("--legacy-output", action="store_true",
                        help="Use legacy directory output instead of vault storage")
    parser.add_argument("--check", action="store_true",
                        help="Check dependencies and exit")
    
    args = parser.parse_args()
    
    if args.check:
        check_dependencies()
        return
    
    # Verify dependencies
    check_dependencies()
    
    # Verify input exists
    if not Path(args.audio).exists():
        print(f"❌ File not found: {args.audio}")
        sys.exit(1)
    
    # Run pipeline
    formats = [f.strip() for f in args.formats.split(",")]
    
    pipeline = KaraokePipeline(
        demucs_model=args.demucs_model,
        demucs_shifts=args.demucs_shifts,
        whisper_model=args.whisper_model,
        device=args.device,
        output_dir=args.output,
        use_vault=not args.legacy_output,
        language=args.language,
        lyrics_path=args.lyrics
    )
    
    try:
        outputs = pipeline.process(
            args.audio,
            formats=formats,
            keep_stems=args.keep_stems
        )
        
        print("Generated files:")
        for fmt, path in outputs.items():
            print(f"  {fmt}: {path}")
            
    except Exception as e:
        print(f"\n❌ Pipeline failed: {e}")
        raise


if __name__ == "__main__":
    main()
from .lyrics_utils import sanitize_lyrics, detect_bpm
