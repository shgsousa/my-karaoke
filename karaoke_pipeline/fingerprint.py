"""
Audio Fingerprinting Utilities

Uses Chromaprint (open-source) for audio fingerprinting and AcoustID API
for metadata lookup.
"""

from pathlib import Path
from typing import Optional, Dict, Tuple
import hashlib
import json
import subprocess

try:
    import acoustid
    ACOUSTID_AVAILABLE = True
except ImportError:
    ACOUSTID_AVAILABLE = False

# Import API key from config (reads from environment variable)
from .config import ACOUSTID_API_KEY as DEFAULT_API_KEY


def compute_chromaprint(audio_path: Path) -> str:
    """
    Generate Chromaprint fingerprint using fpcalc binary.
    
    Args:
        audio_path: Path to audio file
        
    Returns:
        Chromaprint fingerprint string
        
    Raises:
        FileNotFoundError: If fpcalc binary not found
        RuntimeError: If fingerprinting fails
    """
    try:
        result = subprocess.run(
            ["fpcalc", "-json", str(audio_path)],
            capture_output=True,
            text=True,
            check=True
        )
        data = json.loads(result.stdout)
        return data["fingerprint"]
    except FileNotFoundError:
        raise FileNotFoundError(
            "fpcalc not found. Install with: sudo apt-get install libchromaprint-tools"
        )
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"Fingerprinting failed: {e.stderr}")
    except (json.JSONDecodeError, KeyError) as e:
        raise RuntimeError(f"Failed to parse fpcalc output: {e}")


def lookup_metadata(
    audio_path: Optional[Path] = None,
    fingerprint: Optional[str] = None,
    duration: Optional[float] = None,
    api_key: Optional[str] = None
) -> Optional[Dict]:
    """
    Query AcoustID API for song metadata using Chromaprint fingerprint.
    
    Args:
        audio_path: Path to audio file (optional if fingerprint provided)
        fingerprint: Chromaprint fingerprint string (optional)
        duration: Content duration in seconds (optional)
        api_key: AcoustID API key (uses default if None)
        
    Returns:
        Dict with metadata (title, artist, album, etc.) or None if not found
        
    Raises:
        ImportError: If pyacoustid not installed
        ValueError: If neither audio_path nor fingerprint/duration provided
    """
    if not ACOUSTID_AVAILABLE:
        raise ImportError(
            "pyacoustid not installed. Install with: pip install pyacoustid"
        )
    
    if not audio_path and not (fingerprint and duration):
        raise ValueError("Must provide either audio_path or both fingerprint and duration")
    
    api_key = api_key or DEFAULT_API_KEY
    filename = audio_path.stem.lower() if audio_path else ""
    
    try:
        # acoustid.match returns generator of (score, recording_id, title, artist)
        # meta='recordings' tells the API to include song metadata
        if fingerprint and duration:
             response = acoustid.lookup(api_key, fingerprint, duration, meta=['recordings'])
             results = list(acoustid.parse_lookup_result(response))
        else:
             results = list(acoustid.match(api_key, str(audio_path), meta='recordings'))
        
        if not results:
            return None
        
        # Filter to results with metadata (title and artist)
        results_with_metadata = [
            (score, rid, title, artist)
            for score, rid, title, artist in results
            if title and artist
        ]
        
        if not results_with_metadata:
            return None
        
        # If we have multiple results with similar scores, prefer ones matching filename
        # Extract filename without extension for comparison
        # filename already extracted above
        
        def filename_match_score(title, artist):
            """Calculate how well title/artist match the filename."""
            if not title or not artist:
                return 0
            
            title_lower = title.lower()
            artist_lower = artist.lower()
            
            # Check if key words from title/artist appear in filename
            score = 0
            
            # Split title into words and check each
            title_words = [w for w in title_lower.split() if len(w) > 2]
            for word in title_words:
                if word in filename:
                    score += 2
                else:
                    score -= 1
            
            # Split artist into words and check each
            artist_words = [w for w in artist_lower.split() if len(w) > 2]
            for word in artist_words:
                if word in filename:
                    score += 1
            
            return score
        
        # Sort by: 1) AcoustID score (desc), 2) filename match score (desc)
        best_result = max(
            results_with_metadata,
            key=lambda r: (r[0], filename_match_score(r[2], r[3]))
        )
        
        score, recording_id, title, artist = best_result
        
        # Get detailed metadata
        metadata = {
            "title": title or "Unknown",
            "artist": artist or "Unknown",
            "musicbrainz_id": recording_id,
            "acoustid_score": score
        }
        
        # Try to get additional metadata from MusicBrainz
        try:
            import musicbrainzngs
            musicbrainzngs.set_useragent("karaoke-pipeline", "0.1.0")
            
            recording = musicbrainzngs.get_recording_by_id(
                recording_id,
                includes=["artists", "releases"]
            )
            
            rec = recording.get("recording", {})
            
            # Extract album and release ID from first release
            releases = rec.get("release-list", [])
            release_id = None
            
            # Use the first release for basic metadata (title, year)
            if releases:
                release = releases[0]
                metadata["album"] = release.get("title")
                metadata["year"] = release.get("date", "")[:4]  # YYYY from YYYY-MM-DD
                
                # Iterate through releases to find one with cover art
                for rel in releases:
                    curr_id = rel.get("id")
                    try:
                        image_list = musicbrainzngs.get_image_list(curr_id)
                        if image_list.get("images"):
                            # Found cover art!
                            for img in image_list["images"]:
                                if img.get("front"):
                                    metadata["cover_art_url"] = img.get("image")
                                    # Update album/year to match the release we actually used for art?
                                    # Maybe better to keep original metadata but use this art.
                                    # Or maybe update if "album" was Generic?
                                    # Let's just use the art.
                                    break
                            
                            if metadata.get("cover_art_url"):
                                break
                    except Exception:
                        continue
            
        except ImportError:
            # musicbrainzngs not installed, skip extended metadata
            pass
        except Exception:
            # MusicBrainz lookup failed, continue with basic metadata
            pass
        
        return metadata
        
    except acoustid.WebServiceError as e:
        # Capture detailed API error information
        # Note: pyacoustid's WebServiceError only exposes .message, not .code
        error_msg = str(e)
        
        print(f"Warning: AcoustID lookup failed")
        print(f"  Error: {error_msg}")
        
        # Provide helpful troubleshooting based on error message
        # The API returns error codes in the response, but pyacoustid doesn't expose them
        if "invalid" in error_msg.lower() or "status: error" in error_msg.lower():
            print(f"  Cause: Invalid or revoked API key")
            print(f"  Solution: Register for a free API key at https://acoustid.org/new-application")
            print(f"  Then set environment variable: export ACOUSTID_API_KEY='your-key'")
            print(f"  Note: Make sure to use the APPLICATION API key, not the user API key")
        elif "missing" in error_msg.lower():
            print(f"  Cause: Missing required parameters")
        elif "server" in error_msg.lower() or "unavailable" in error_msg.lower():
            print(f"  Cause: AcoustID server issue or rate limiting")
            print(f"  Solution: Try again later or check https://status.acoustid.org")
        
        return None
        
    except acoustid.NoBackendError:
        raise RuntimeError(
            "Audio backend not found. Install FFmpeg: sudo apt-get install ffmpeg"
        )
    except Exception as e:
        # Other unexpected errors
        print(f"Warning: AcoustID lookup failed: {type(e).__name__}: {e}")
        return None



def compute_audio_hash(audio_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """
    Compute BLAKE2b hash of first chunk of audio file for fast deduplication.
    
    Args:
        audio_path: Path to audio file
        chunk_size: Number of bytes to hash (default: 1MB)
        
    Returns:
        Hex string of hash
    """
    hasher = hashlib.blake2b()
    with open(audio_path, "rb") as f:
        chunk = f.read(chunk_size)
        hasher.update(chunk)
    return hasher.hexdigest()[:16]  # First 16 chars


def compute_params_hash(params: dict) -> str:
    """
    Compute hash of processing parameters for cache key.
    
    Args:
        params: Dict of parameters (model, device, etc.)
        
    Returns:
        Hex string of hash
    """
    params_json = json.dumps(params, sort_keys=True)
    hasher = hashlib.blake2b(params_json.encode())
    return hasher.hexdigest()[:16]  # First 16 chars


def generate_song_id_from_fingerprint(
    chromaprint_fp: str,
    separation_params: dict
) -> Tuple[str, str]:
    """
    Generate SongId components from Chromaprint fingerprint and parameters.
    
    Args:
        chromaprint_fp: Chromaprint fingerprint string
        separation_params: Dict of Demucs parameters
        
    Returns:
        Tuple of (chromaprint_hash, params_hash)
    """
    fp_hash = hashlib.blake2b(chromaprint_fp.encode()).hexdigest()[:16]
    params_hash = compute_params_hash(separation_params)
    return fp_hash, params_hash
