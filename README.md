# Karaoke Pipeline & Web App (ARM64 Optimized)

A high-performance, automated karaoke production system designed for **Snapdragon X Elite (ARM64)** running on **WSL2**. This tool automates vocal separation, transcribes lyrics with word-level precision, and provides a sleek web interface for browsing and playing your custom karaoke library.

## 🚀 Key Features

-   **High-Fidelity Vocal Separation**: Powered by **Demucs (HTDemucs v4)**.
-   **Fast Transcription**: Uses **Faster-Whisper** for rapid, high-quality ASR on ARM64 CPUs.
-   **Precision Alignment**: Employs **WhisperX** (wav2vec2) for pinpoint accurate word-level timestamps.
-   **Modern Web UI**: A glassmorphic React-based frontend for library management and a synchronized karaoke player.
-   **Smart Metadata**: Automatic song identification via **AcoustID** fingerprinting.
-   **ARM64 Native**: Specifically configured to bypass platform-specific blockers on AI-accelerated PCs.
-   **Multilingual Support**: Auto-detects language or accepts explicit language parameters for improved accuracy.

## 🏗️ Architecture

The project is divided into three main layers:

1.  **Karaoke Pipeline (`karaoke_pipeline/`)**: The core engine.
    -   `main.py`: Orchestrates the flow from raw audio to processed stems and lyrics.
    -   `fingerprint.py`: Generates Chromaprint fingerprints for metadata lookup.
    -   `database.py`: Manages the SQLite database (FTS5 search, processing queue).
    -   `storage.py`: Handles content-addressed "vault" storage with deduplication.
2.  **FastAPI Backend (`backend/`)**: Provides a REST API for the frontend.
    -   Serves song metadata, audio stems, and synchronized lyrics.
    -   Handles metadata updates and library search.
3.  **React Frontend (`frontend/`)**: A premium web experience built with Vite, React, and Framer Motion.

## 🛠️ Installation

This project uses `uv` for lightning-fast dependency management.

{{ ... }}
    uv sync
    ```

## 🎤 Usage

### CLI Pipeline
Run the full processing pipeline on any audio file:
```bash
uv run karaoke-pipeline path/to/song.mp3
```

**Options**:
-   `--language`: Specify input language (e.g., `en`, `es`, `pt`). Auto-detects by default.
-   `--whisper-model`: Choose model size (e.g., `small`, `medium`, `large-v2`). Default is `large-v2`.
-   `--keep-stems`: Keep `vocals.wav` and `instrumental.wav` in the output folder.

### Web Application
Start both the API and the web frontend:
```bash
./run_dev.sh
```
Access the library at `http://localhost:5173`.

## 🔄 The Pipeline Workflow

```mermaid
graph TD
    A[Input Audio] --> B[AcoustID Fingerprinting]
    B --> C[Demucs Vocal Separation]
    C --> D[Vocals Track]
    C --> E[Instrumental Track]
    D --> F[Faster-Whisper Transcription]
    F --> G[WhisperX Word Alignment]
    G --> H[Synced Lyrics .lrc, .json, .srt]
    H --> I[Vault Storage & DB Indexing]
    E --> I
```

## 📊 Performance (ARM64)

Based on testing on Snapdragon X Elite, **`large-v2`** is the recommended model for the best speed-to-accuracy ratio:

| Model | Processing Time | Quality |
|-------|----------------|---------|
| faster-whisper (large-v2) | **189.6s** | Excellent |
| faster-whisper (medium) | 186.0s | Good |
| openai-whisper (large-v2) | 1157.0s | Excellent (6x slower) |

## 📂 Vault & Database Storage

The "Karaoke Vault" uses **Content-Addressed Storage (CAS)**:
-   **File Storage**: Songs are stored by a unique hash combining their fingerprint and model version (`songs/ab/cd/...`).
-   **Metadata**: Indexed in a central `karaoke.db` SQLite database using FTS5 for lightning-fast search by artist, title, or lyrics.

## ⚙️ Configuration

1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
2. Edit `.env` with your API keys:
   - `ACOUSTID_API_KEY`: Register at [acoustid.org](https://acoustid.org/new-application).
   - `KARAOKE_VAULT_PATH`: Path where processed songs will be stored (default is `~/karaoke_vault`).

## ⚖️ License

MIT
