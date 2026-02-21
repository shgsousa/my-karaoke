"""
Karaoke Playback Engine

Runtime state management for synchronized lyrics playback with word highlighting.
"""

from typing import Callable, Optional, List, Set
from pathlib import Path
import bisect
import threading

from .models import KaraokeTrack, WordTiming, LyricLine


class KaraokePlayer:
    """
    Runtime state for synchronized karaoke playback.
    
    Features:
    - Pre-computed word index for O(log n) seek operations
    - Callback system for UI synchronization
    - Multi-stem mixing support
    - Thread-safe playback state
    """
    
    def __init__(self, track: KaraokeTrack):
        """
        Initialize player with karaoke track.
        
        Args:
            track: KaraokeTrack to play
        """
        self.track = track
        self.current_time_sec: float = 0.0
        self.playback_rate: float = 1.0
        self.active_stems: Set[str] = {"no_vocals"}  # Default: instrumental only
        
        # Pre-computed lookup structures
        self._word_index: List[tuple] = []  # (start, end, word, line_idx, word_idx)
        self._line_index: List[tuple] = []  # (start, end, line_idx)
        self._build_indexes()
        
        # Current position tracking
        self._current_word_idx: int = 0
        self._current_line_idx: int = 0
        
        # Callbacks for UI synchronization
        self.on_word_highlight: Optional[Callable[[WordTiming, int, int], None]] = None
        self.on_line_change: Optional[Callable[[LyricLine, int], None]] = None
        
        # Thread safety
        self._lock = threading.RLock()
        self._running = False
    
    def _build_indexes(self) -> None:
        """Build time-sorted indexes for fast lookup."""
        for line_idx, line in enumerate(self.track.lyrics):
            # Add to line index
            self._line_index.append((line.start_sec, line.end_sec, line_idx))
            
            # Add words to word index
            for word_idx, word in enumerate(line.words):
                self._word_index.append((
                    word.start_sec,
                    word.end_sec,
                    word,
                    line_idx,
                    word_idx
                ))
        
        # Sort by start time
        self._word_index.sort(key=lambda x: x[0])
        self._line_index.sort(key=lambda x: x[0])
    
    def seek(self, time_sec: float) -> None:
        """
        Jump to position with binary search.
        
        Args:
            time_sec: Target time in seconds
        """
        with self._lock:
            self.current_time_sec = time_sec
            
            # Binary search for current word
            idx = bisect.bisect_right(
                self._word_index,
                (time_sec, float('inf'), None, 0, 0)
            )
            self._current_word_idx = max(0, idx - 1)
            
            # Binary search for current line
            idx = bisect.bisect_right(
                self._line_index,
                (time_sec, float('inf'), 0)
            )
            self._current_line_idx = max(0, idx - 1)
            
            # Trigger callbacks
            if self.on_line_change and self._current_line_idx < len(self.track.lyrics):
                line = self.track.lyrics[self._current_line_idx]
                self.on_line_change(line, self._current_line_idx)
    
    def update(self, delta_sec: float) -> None:
        """
        Update playback position.
        
        Args:
            delta_sec: Time elapsed since last update
        """
        with self._lock:
            self.current_time_sec += delta_sec * self.playback_rate
            
            # Check if we need to update current word
            if self._current_word_idx < len(self._word_index):
                start, end, word, line_idx, word_idx = self._word_index[self._current_word_idx]
                
                # If we've passed the current word, advance
                if self.current_time_sec > end:
                    self._current_word_idx += 1
                    
                    # Trigger word highlight callback
                    if self.on_word_highlight and self._current_word_idx < len(self._word_index):
                        _, _, next_word, next_line_idx, next_word_idx = self._word_index[self._current_word_idx]
                        self.on_word_highlight(next_word, next_line_idx, next_word_idx)
                        
                        # Check if line changed
                        if next_line_idx != self._current_line_idx:
                            self._current_line_idx = next_line_idx
                            if self.on_line_change:
                                line = self.track.lyrics[self._current_line_idx]
                                self.on_line_change(line, self._current_line_idx)
    
    def get_current_words(self, lookahead_sec: float = 2.0) -> List[tuple]:
        """
        Get words visible in current time window.
        
        Args:
            lookahead_sec: How far ahead to look
            
        Returns:
            List of (word, line_idx, word_idx) tuples
        """
        with self._lock:
            t = self.current_time_sec
            visible = []
            
            for start, end, word, line_idx, word_idx in self._word_index:
                if start <= t + lookahead_sec and end >= t:
                    visible.append((word, line_idx, word_idx))
                elif start > t + lookahead_sec:
                    break  # Index is sorted, no need to continue
            
            return visible
    
    def get_current_line(self) -> Optional[tuple]:
        """
        Get current line.
        
        Returns:
            Tuple of (line, line_idx) or None
        """
        with self._lock:
            if self._current_line_idx < len(self.track.lyrics):
                return (
                    self.track.lyrics[self._current_line_idx],
                    self._current_line_idx
                )
            return None
    
    def set_vocal_guide(self, enabled: bool, volume: float = 0.5) -> None:
        """
        Toggle original vocals as guide track.
        
        Args:
            enabled: Enable/disable vocal guide
            volume: Volume level (0.0 to 1.0)
        """
        with self._lock:
            if enabled:
                self.active_stems.add("vocals")
                # Volume control would be handled by audio mixer
            else:
                self.active_stems.discard("vocals")
    
    def set_stem_active(self, stem_type: str, active: bool) -> None:
        """
        Enable/disable specific stem.
        
        Args:
            stem_type: Stem type (vocals, no_vocals, drums, bass, other)
            active: Enable/disable
        """
        with self._lock:
            if active:
                self.active_stems.add(stem_type)
            else:
                self.active_stems.discard(stem_type)
    
    def get_progress(self) -> float:
        """
        Get playback progress as percentage.
        
        Returns:
            Progress (0.0 to 1.0)
        """
        with self._lock:
            duration = self.track.metadata.duration_sec
            if duration > 0:
                return min(1.0, self.current_time_sec / duration)
            return 0.0
    
    def is_finished(self) -> bool:
        """Check if playback is finished."""
        with self._lock:
            return self.current_time_sec >= self.track.metadata.duration_sec
