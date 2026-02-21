"""
Lyrics Processing Utilities

Handles timing artifact correction and BPM detection for better synchronization.
"""

from typing import List, Dict, Optional
import numpy as np
from pathlib import Path
import tempfile
import subprocess
import json
from dataclasses import dataclass
import difflib
from karaoke_pipeline.models import LyricLine, WordTiming


def sanitize_lyrics(lines: List) -> List:
    """
    Correct timing artifacts from WhisperX alignment.
    
    Handles two common issues:
    1. Bunching: All words assigned same start/end time
    2. Outliers: Individual words with unrealistic durations
    
    Args:
        lines: List of LyricLine objects (dataclasses) or dicts
        
    Returns:
        Sanitized lines in the same format as input
    """
    if not lines:
        return lines
    
    sanitized = []
    
    for line in lines:
        # Determine format: dataclass or dict
        is_dataclass = hasattr(line, 'words')
        
        if is_dataclass:
            # LyricLine dataclass
            words = line.words
            if not words:
                sanitized.append(line)
                continue
            
            # Get line timing from properties
            line_start = line.start_sec
            line_end = line.end_sec
            speaker_id = getattr(line, 'speaker_id', None)
        else:
            # Dict format (legacy)
            words = line.get('words', [])
            if not words:
                sanitized.append(line)
                continue
            line_start = words[0].get('start_sec', 0)
            line_end = words[-1].get('end_sec', 0)
            speaker_id = line.get('speaker_id')
        
        line_duration = line_end - line_start
        num_words = len(words)
        
        # Helper to get word timing
        def get_word_attr(word, attr):
            return getattr(word, attr) if hasattr(word, attr) else word.get(attr)
        
        def set_word_attr(word, attr, value):
            if hasattr(word, attr):
                setattr(word, attr, value)
            else:
                word[attr] = value
        
        # Clone words to avoid mutation
        corrected_words = []
        for w in words:
            if is_dataclass:
                # WordTiming dataclass - create new instance
                from karaoke_pipeline.models import WordTiming
                corrected_words.append(WordTiming(
                    text=get_word_attr(w, 'text'),
                    start_sec=get_word_attr(w, 'start_sec'),
                    end_sec=get_word_attr(w, 'end_sec'),
                    confidence=get_word_attr(w, 'confidence')
                ))
            else:
                # Dict format - copy
                corrected_words.append(dict(w))
        
        # NOTE: We preserve "bunched" timing for verse-by-verse animation.
        # Previously we distributed words evenly if bunching was detected.
        # Now we just clamp individual word durations to reasonable limits.
        for word in corrected_words:
            duration = get_word_attr(word, 'end_sec') - get_word_attr(word, 'start_sec')
            if duration > 10.0:
                # Only cap extremely long outliers
                set_word_attr(word, 'end_sec', get_word_attr(word, 'start_sec') + 10.0)
        
        # Create new object with corrected words
        if is_dataclass:
            from karaoke_pipeline.models import LyricLine
            corrected_line = LyricLine(
                words=corrected_words,
                speaker_id=speaker_id
            )
        else:
            # Dict format
            corrected_line = dict(line)
            corrected_line['words'] = corrected_words
            corrected_line['start_sec'] = get_word_attr(corrected_words[0], 'start_sec')
            corrected_line['end_sec'] = get_word_attr(corrected_words[-1], 'end_sec')
        
        sanitized.append(corrected_line)
    
    return sanitized


def align_user_lyrics_to_transcription(
    user_lyrics_text: str,
    transcribed_lines: List[LyricLine]
) -> List[LyricLine]:
    """
    Align user-provided lyrics text to transcribed audio timestamps.
    
    Enhanced version using SequenceMatcher + partitioning for combined segments.
    """
    import re
    if not user_lyrics_text or not transcribed_lines:
        return []

    def normalize(text):
        return re.sub(r'[^a-z0-9]', '', text.lower())

    # 1. Prepare word lists
    trans_words = []
    for line in transcribed_lines:
        for w in line.words:
            norm = normalize(w.text)
            if norm:
                trans_words.append({
                    "text": w.text,
                    "norm": norm,
                    "start": w.start_sec,
                    "end": w.end_sec
                })

    user_lines_raw = [l.strip() for l in user_lyrics_text.split('\n') if l.strip()]
    user_words_flat = []
    user_word_line_map = []
    for line_idx, line_text in enumerate(user_lines_raw):
        words = line_text.split()
        for w in words:
            norm = normalize(w)
            if norm:
                user_words_flat.append({"text": w, "norm": norm})
                user_word_line_map.append(line_idx)

    if not user_words_flat or not trans_words:
        return []

    # 2. Sequence Alignment
    matcher = difflib.SequenceMatcher(None, 
                                     [w["norm"] for w in user_words_flat], 
                                     [w["norm"] for w in trans_words],
                                     autojunk=False)

    # 3. Transfer Timings
    line_timings = {} # line_idx -> {"start": float, "end": float}
    line_matches = {} # line_idx -> list of (start, end)
    
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == 'equal':
            for k in range(i2-i1):
                l_idx = user_word_line_map[i1+k]
                t_word = trans_words[j1+k]
                if l_idx not in line_matches:
                    line_matches[l_idx] = []
                line_matches[l_idx].append((t_word["start"], t_word["end"]))

    for idx in range(len(user_lines_raw)):
        if idx in line_matches:
            starts = [m[0] for m in line_matches[idx]]
            ends = [m[1] for m in line_matches[idx]]
            line_timings[idx] = {"start": min(starts), "end": max(ends)}

    # 4. Interpolate missing lines
    captured_idxs = sorted(line_timings.keys())
    if not captured_idxs:
        # Emergency fallback
        return transcribed_lines # Better than nothing

    for idx in range(len(user_lines_raw)):
        if idx not in line_timings:
            prev_idx = next((i for i in reversed(captured_idxs) if i < idx), None)
            next_idx = next((i for i in captured_idxs if i > idx), None)
            
            if prev_idx is not None and next_idx is not None:
                t1, t2 = line_timings[prev_idx]["end"], line_timings[next_idx]["start"]
                gap = (t2 - t1) / (next_idx - prev_idx)
                line_timings[idx] = {"start": t1 + gap*(idx-prev_idx-1), "end": t1 + gap*(idx-prev_idx)}
            elif prev_idx is not None:
                line_timings[idx] = {"start": line_timings[prev_idx]["end"] + 0.1, "end": line_timings[prev_idx]["end"] + 2.0}
            elif next_idx is not None:
                line_timings[idx] = {"start": max(0, line_timings[next_idx]["start"] - 2.0), "end": max(0.1, line_timings[next_idx]["start"] - 0.1)}

    # 5. Resolve Overlaps & Partitioning
    for idx in range(1, len(user_lines_raw)):
        prev, curr = line_timings[idx-1], line_timings[idx]
        if curr["start"] <= prev["end"]:
            # If they share exact same bounds (ASR combo), split at midpoint
            mid = (max(prev["start"], curr["start"]) + min(prev["end"], curr["end"])) / 2
            if curr["start"] == prev["start"] and curr["end"] == prev["end"]:
                prev["end"] = mid
                curr["start"] = mid
            else:
                # Slight bump
                prev["end"] = mid
                curr["start"] = mid

    # Final reconstruction
    output_lines = []
    for idx, line_text in enumerate(user_lines_raw):
        t = line_timings[idx]
        words = [WordTiming(text=w, start_sec=t["start"], end_sec=t["end"], confidence=0.95) 
                for w in line_text.split()]
        output_lines.append(LyricLine(words=words))
        
    return output_lines


def detect_bpm(audio_path: Path, method: str = 'aubio') -> Optional[float]:
    """
    Detect tempo (BPM) of audio file.
    
    Args:
        audio_path: Path to audio file
        method: Detection method ('aubio' or 'librosa')
        
    Returns:
        BPM value or None if detection fails
        
    Note: aubio is the default as it's more reliable on ARM64 platforms.
    librosa can crash on ARM64 due to LLVM JIT compilation issues.
    """
    try:
        if method == 'aubio':
            return _detect_bpm_aubio(audio_path)
        elif method == 'librosa':
            return _detect_bpm_librosa(audio_path)
        else:
            # Try aubio first (more reliable), fallback to librosa
            try:
                return _detect_bpm_aubio(audio_path)
            except:
                return _detect_bpm_librosa(audio_path)
    except Exception as e:
        print(f"⚠ BPM detection failed: {e}")
        return None


def _detect_bpm_librosa(audio_path: Path) -> float:
    """Use librosa for BPM detection."""
    import librosa
    
    # Load audio (first 30 seconds for speed)
    y, sr = librosa.load(audio_path, duration=30.0)
    
    # Detect tempo
    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    
    # librosa returns array, extract scalar
    if isinstance(tempo, np.ndarray):
        tempo = float(tempo[0])
    
    return float(tempo)


def _detect_bpm_aubio(audio_path: Path) -> float:
    """Use aubio for BPM detection."""
    import aubio
    
    # Create source
    source = aubio.source(str(audio_path))
    
    # Create tempo detection
    tempo_o = aubio.tempo("default", source.hop_size, source.samplerate)
    
    # Process audio
    beats = []
    while True:
        samples, read = source()
        is_beat = tempo_o(samples)
        if is_beat:
            beats.append(tempo_o.get_last_s())
        if read < source.hop_size:
            break
    
    # Calculate BPM from beat intervals
    if len(beats) < 2:
        return 120.0  # Default fallback
    
    intervals = np.diff(beats)
    avg_interval = np.mean(intervals)
    bpm = 60.0 / avg_interval
    
    return float(bpm)


def calculate_lookahead_timing(bpm: float) -> Dict[str, float]:
    """
    Calculate optimal lookahead values based on song tempo.
    
    Faster songs need shorter lookahead, slower songs need longer.
    
    Args:
        bpm: Beats per minute
        
    Returns:
        Dict with lookahead values in seconds
    """
    # Base timing on beats
    beat_duration = 60.0 / bpm  # seconds per beat
    
    # Line lookahead: 2-4 beats (3-6 seconds for typical songs)
    # Faster songs: shorter lookahead
    line_lookahead = min(6.0, max(2.0, beat_duration * 3))
    
    # Word lookahead: 0.5-1 beat
    word_lookahead = min(0.5, beat_duration * 0.5)
    
    # Grace period after line ends: 1-2 beats
    grace_period = min(4.0, beat_duration * 1.5)
    
    return {
        'line_lookahead': line_lookahead,
        'word_lookahead': word_lookahead,
        'grace_period': grace_period,
        'beat_duration': beat_duration
    }


def create_timeline_markers(
    lyrics: List,
    bpm: Optional[float] = None,
    instrumental_threshold: float = 10.0
) -> List[Dict]:
    """
    Create timeline markers for visual progress bar.
    
    Args:
        lyrics: List of lyric lines with timing
        bpm: Optional BPM for beat markers
        instrumental_threshold: Minimum gap for instrumental break
        
    Returns:
        List of timeline markers
    """
    markers = []
    
    # Helper to get attributes
    def get_attr(obj, attr):
        return getattr(obj, attr) if hasattr(obj, attr) else obj.get(attr)
    
    # Add lyric line markers
    for i, line in enumerate(lyrics):
        words = get_attr(line, 'words')
        if not words:
            continue
        
        first_words = words[:3]
        label = ' '.join(get_attr(w, 'text') for w in first_words)
        
        markers.append({
            'type': 'lyric',
            'position': get_attr(line, 'start_sec'),
            'duration': get_attr(line, 'end_sec') - get_attr(line, 'start_sec'),
            'label': label,
            'line_index': i
        })
    
    # Detect instrumental breaks
    for i in range(len(lyrics) - 1):
        current_line = lyrics[i]
        next_line = lyrics[i + 1]
        
        current_end = get_attr(current_line, 'end_sec')
        next_start = get_attr(next_line, 'start_sec')
        gap = next_start - current_end
        
        if gap > instrumental_threshold:
            markers.append({
                'type': 'instrumental',
                'position': current_end,
                'duration': gap,
                'label': f'🎸 {gap:.0f}s'
            })
    
    # Add beat markers if BPM provided
    if bpm and lyrics:
        beat_duration = 60.0 / bpm
        last_line = lyrics[-1]
        total_duration = get_attr(last_line, 'end_sec')
        
        # Only add beat markers every 4 beats (1 bar) to avoid clutter
        beat_interval = beat_duration * 4
        current_beat = 0
        
        while current_beat < total_duration:
            markers.append({
                'type': 'beat',
                'position': current_beat,
                'label': ''
            })
            current_beat += beat_interval
    
    # Sort by position
    markers.sort(key=lambda m: m['position'])
    
    return markers


def get_tempo_category(bpm: float) -> str:
    """
    Classify song into tempo category.
    
    Args:
        bpm: Beats per minute
        
    Returns:
        Tempo category string
    """
    if bpm < 70:
        return 'very_slow'
    elif bpm < 90:
        return 'slow'
    elif bpm < 120:
        return 'moderate'
    elif bpm < 150:
        return 'fast'
    else:
        return 'very_fast'


# Tempo presets for different categories
TEMPO_PRESETS = {
    'very_slow': {
        'line_lookahead': 5.0,
        'word_lookahead': 0.4,
        'grace_period': 3.0
    },
    'slow': {
        'line_lookahead': 4.0,
        'word_lookahead': 0.35,
        'grace_period': 2.5
    },
    'moderate': {
        'line_lookahead': 3.0,
        'word_lookahead': 0.3,
        'grace_period': 2.0
    },
    'fast': {
        'line_lookahead': 2.5,
        'word_lookahead': 0.25,
        'grace_period': 1.5
    },
    'very_fast': {
        'line_lookahead': 2.0,
        'word_lookahead': 0.2,
        'grace_period': 1.0
    }
}
