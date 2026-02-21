"""
Configuration for Karaoke Pipeline

Centralized configuration with environment variable overrides.
"""

from pathlib import Path
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


# Vault Configuration
VAULT_PATH = Path(os.getenv("KARAOKE_VAULT_PATH", "~/karaoke_vault")).expanduser()
DATABASE_PATH = VAULT_PATH / "karaoke.db"

# Processing Defaults
DEFAULT_DEMUCS_MODEL = "htdemucs"
DEFAULT_WHISPER_MODEL = "large-v2"
DEFAULT_DEVICE = "cpu"
DEFAULT_COMPUTE_TYPE = "int8"  # For faster-whisper on ARM

# Processing Version (for cache invalidation)
PROCESSING_VERSION = "1.0.0"

# Cache Configuration
CACHE_LIMITS = {
    "demucs": None,      # Permanent
    "whisper": None,     # Permanent
    "acoustid": 30,      # 30 days TTL
}

# AcoustID Configuration
ACOUSTID_API_KEY = os.getenv("ACOUSTID_API_KEY", "8XaBELgH")  # Default test key

# Genius Configuration
GENIUS_ACCESS_TOKEN = os.getenv("GENIUS_ACCESS_TOKEN")

# Database Configuration
DB_TIMEOUT = 30.0  # SQLite timeout in seconds

# Playback Configuration
DEFAULT_LOOKAHEAD_SEC = 2.0  # How far ahead to show lyrics
