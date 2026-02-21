# Lyrics Synchronization Improvements

This document describes the high-priority synchronization improvements implemented in the karaoke player.

## Overview

The original player had several synchronization challenges:
- **Timing accuracy**: ~16ms resolution from HTML5 Audio polling
- **Word-level highlighting**: Missing - only line-level sync
- **Line transitions**: No lookahead, abrupt appearance
- **Audio latency**: No compensation for device-specific delays

## Implemented Improvements

### 1. Web Audio API Integration

**Location**: `frontend/src/hooks/useAudioPlayer.js`

Replaced Howler.js HTML5 Audio with Web Audio API for sub-10ms timing precision.

**Key Features**:
- `AudioContext` with `latencyHint: 'interactive'` for lowest latency mode
- Precise timing via `audioContext.currentTime`
- Audio latency measurement via `baseLatency` property
- Gain node for precise volume control

**Usage**:
```javascript
const {
    isPlaying,
    currentTime,  // Sub-10ms precision
    duration,
    volume,
    audioLatency, // Device-specific latency in ms
    togglePlay,
    seek,
    setVolume
} = useAudioPlayer(audioUrl);
```

### 2. Word-Level Progressive Highlighting

**Location**: `frontend/src/utils/lyricsTiming.js`

Implemented progressive word highlighting with three states:

- **Upcoming** (white, 30% opacity): Words not yet sung
- **Current** (purple, glow effect): Word being sung right now
- **Past** (gray, blurred): Word has been sung

**Timing Logic**:
```javascript
const getWordState = (word, currentTime, lookaheadSec = 0.3) => {
  // Returns { state: 'upcoming'|'current'|'past', progress: 0-1 }
  // - 'upcoming': Word appears early with fade-in
  // - 'current': Active word with glow
  // - 'past': Faded out word
}
```

**Visual Effects**:
- Smooth color transitions (0.15s)
- Glow effect intensity based on progress through word
- Font size increase for active line
- Blur filter for past lines

### 3. Line Transition Logic with Lookahead

**Location**: `frontend/src/utils/lyricsTiming.js`

Implemented intelligent line transitions with 3-second lookahead:

**Line States**:
- **Hidden**: Lines >30s ahead (not rendered for performance)
- **Upcoming**: Lines within 3s (show with reduced opacity)
- **Active**: Currently singing line (full visibility)
- **Past**: Completed lines (faded and blurred)

**Features**:
- Users see upcoming lines 3 seconds early for preparation
- 2-second grace period after line ends
- Smooth fade transitions between states
- Debounced scrolling to avoid fighting user input

### 4. Instrumental Break Detection

**Location**: `frontend/src/utils/lyricsTiming.js`

Detects gaps >10s between lyrics as instrumental breaks:

```javascript
const findInstrumentalBreaks = (lyrics, threshold = 10) => {
  // Returns array of { start, end, duration }
}
```

**Visual Indicator**:
- Special "🎸 Instrumental Break" banner appears
- Shows duration and countdown to next lyrics
- Prevents countdown flickering during gaps

### 5. Timing Calibration System

**Location**: `frontend/src/components/TimingCalibration.jsx`

User-facing calibration tool for manual timing adjustment:

**Features**:
- Slider to adjust offset from -1000ms to +1000ms
- Real-time preview while song plays
- Persistent storage per song in localStorage
- Visual guide for calibration process
- Shows current word being tested

**Usage**:
1. Click ⚙️ settings icon in player header
2. Play song and watch word sync
3. If words appear early, move slider right (+)
4. If words appear late, move slider left (-)
5. Click "Save Calibration" to persist

### 6. Additional Improvements

**Smooth Timing**:
- Anti-jitter smoothing for small time fluctuations
- Preserves large jumps (seeks/corrections)

**Keyboard Controls**:
- `Space`: Play/pause
- `←` / `→`: Skip backward/forward 5 seconds

**Performance Optimizations**:
- Memoized line state calculations
- Debounced scroll commands (100ms)
- Hidden lines >30s ahead not rendered

## File Structure

```
frontend/src/
├── hooks/
│   └── useAudioPlayer.js          # Web Audio API hook
├── utils/
│   └── lyricsTiming.js             # Timing calculation utilities
├── components/
│   ├── PlayerV2.jsx                # New player with improvements
│   ├── Player.jsx                  # Original player (backup)
│   └── TimingCalibration.jsx       # Calibration UI
└── App.jsx                         # Updated to use PlayerV2
```

## Testing

1. Start backend: `uv run uvicorn backend.main:app --reload`
2. Start frontend: `cd frontend && npm run dev`
3. Navigate to a song in the library
4. Test synchronization improvements:
   - Watch word-by-word highlighting
   - Notice upcoming lines appear early
   - Test calibration during playback
   - Check instrumental break detection

## Technical Details

### Timing Accuracy Comparison

| Method | Resolution | Drift | Latency Compensation |
|--------|-----------|-------|---------------------|
| HTML5 Audio (Howler) | ~16.67ms | Cumulative | None |
| Web Audio API | <10ms | Minimal | Measured |

### Word State Calculation

```javascript
// Word timing states
const WORD_STATES = {
  UPCOMING: { opacity: 0.3, color: 'white' },
  CURRENT: { opacity: 1.0, color: 'purple', glow: true },
  PAST: { opacity: 0.5, color: 'gray', blur: true }
};
```

### Line Lookahead Timing

- **3 seconds** before line starts: Line becomes visible (upcoming)
- **0 seconds**: Line becomes active
- **+2 seconds** after line ends: Line remains visible (grace period)
- **+2+ seconds**: Line fades to past state

## Known Issues

1. **AudioContext Browser Policy**: Requires user interaction to start AudioContext
   - Mitigation: Play button click triggers `audioContext.resume()`

2. **Large WAV Files**: No streaming optimization for >50MB files
   - Mitigation: `html5: true` forces streaming instead of buffering entire file

3. **Calibration Scope**: Per-song, not global
   - Rationale: Different songs may have different systematic offsets

## Future Enhancements

1. **BPM Detection**: Auto-adjust lookahead based on song tempo
2. **Phoneme Alignment**: Use WhisperX phoneme timing for smoother syllables
3. **Duet Mode**: Support overlapping lines with speaker_id
4. **Visual Timeline**: Progress bar with lyric markers for jumping
5. **Global Calibration**: Device-wide latency measurement via microphone test

## Performance Impact

- **CPU**: Reduced from continuous polling to event-driven updates
- **Memory**: No significant increase (state calculations memoized)
- **Rendering**: Fewer DOM updates due to hidden line optimization

## Browser Compatibility

- Chrome/Edge: ✅ Full support
- Firefox: ✅ Full support
- Safari: ⚠️ Requires webkit prefix for AudioContext
- Mobile: ✅ Tested on Chrome Mobile, Safari iOS

