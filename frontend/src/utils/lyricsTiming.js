/**
 * Lyrics timing utilities for precise synchronization
 */

/**
 * Calculate word timing state relative to current playback time
 * @param {Object} word - Word object with start_sec, end_sec, text
 * @param {number} currentTime - Current playback time in seconds
 * @param {number} lookaheadSec - How far ahead to show upcoming words
 * @returns {Object} { state: 'upcoming'|'current'|'past', progress: 0-1 }
 */
export const getWordState = (word, currentTime, lookaheadSec = 0.3) => {
  const { start_sec, end_sec } = word;

  if (currentTime < start_sec - lookaheadSec) {
    return { state: 'upcoming', progress: 0 };
  }
  
  if (currentTime >= start_sec - lookaheadSec && currentTime < start_sec) {
    // Word is in lookahead window - show as "upcoming" but visible
    const progress = (currentTime - (start_sec - lookaheadSec)) / lookaheadSec;
    return { state: 'upcoming', progress: Math.max(0, Math.min(1, progress)) };
  }
  
  if (currentTime >= start_sec && currentTime < end_sec) {
    // Word is currently being sung
    const duration = end_sec - start_sec;
    const progress = duration > 0 ? (currentTime - start_sec) / duration : 1;
    return { state: 'current', progress: Math.max(0, Math.min(1, progress)) };
  }
  
  // Word has been sung
  return { state: 'past', progress: 1 };
};

/**
 * Calculate line timing state with lookahead for preparation time
 * @param {Object} line - Line object with words array and start_sec
 * @param {number} currentTime - Current playback time in seconds
 * @param {number} lookaheadSec - How early to show upcoming lines (default 3s)
 * @returns {Object} { state: 'upcoming'|'active'|'past', distanceSec }
 */
export const getLineState = (line, currentTime, lookaheadSec = 3) => {
  const lineStart = line.start_sec;
  const lineEnd = line.words[line.words.length - 1].end_sec;

  if (currentTime < lineStart - lookaheadSec) {
    return { 
      state: 'hidden', 
      distanceSec: lineStart - currentTime 
    };
  }
  
  if (currentTime >= lineStart - lookaheadSec && currentTime < lineStart) {
    // Line is upcoming - give user time to prepare
    return { 
      state: 'upcoming', 
      distanceSec: lineStart - currentTime,
      progress: 1 - (lineStart - currentTime) / lookaheadSec
    };
  }
  
  if (currentTime >= lineStart && currentTime < lineEnd + 2) {
    // Line is active (with 2s grace period after end)
    const duration = lineEnd - lineStart;
    const progress = duration > 0 ? (currentTime - lineStart) / duration : 1;
    return { 
      state: 'active', 
      distanceSec: 0,
      progress: Math.max(0, Math.min(1, progress))
    };
  }
  
  return { 
    state: 'past', 
    distanceSec: currentTime - lineEnd,
    progress: 1
  };
};

/**
 * Find next significant event (next line or instrumental break)
 * @param {Array} lyrics - Array of LyricLine objects
 * @param {number} currentTime - Current playback time
 * @param {number} instrumentalThreshold - Gap size to consider instrumental (default 10s)
 * @returns {Object} { type: 'lyric'|'instrumental'|'none', startTime, duration }
 */
export const findNextEvent = (lyrics, currentTime, instrumentalThreshold = 10) => {
  if (!lyrics || lyrics.length === 0) {
    return { type: 'none', startTime: null, duration: null };
  }

  // Find current active line
  let currentLineEnd = 0;
  for (const line of lyrics) {
    const lineEnd = line.words[line.words.length - 1].end_sec;
    if (lineEnd <= currentTime) {
      currentLineEnd = Math.max(currentLineEnd, lineEnd);
    }
  }

  // Find next line
  for (let i = 0; i < lyrics.length; i++) {
    const line = lyrics[i];
    if (line.start_sec > currentTime) {
      const gap = line.start_sec - currentLineEnd;
      
      if (gap > instrumentalThreshold) {
        // Significant gap - likely instrumental break
        return {
          type: 'instrumental',
          startTime: currentLineEnd,
          duration: gap,
          nextLyricTime: line.start_sec
        };
      }
      
      return {
        type: 'lyric',
        startTime: line.start_sec,
        duration: line.words[line.words.length - 1].end_sec - line.start_sec,
        lineIndex: i
      };
    }
  }

  return { type: 'none', startTime: null, duration: null };
};

/**
 * Detect instrumental breaks in the song
 * @param {Array} lyrics - Array of LyricLine objects
 * @param {number} threshold - Minimum gap to consider instrumental (default 10s)
 * @returns {Array} Array of { start, end, duration } objects
 */
export const findInstrumentalBreaks = (lyrics, threshold = 10) => {
  const breaks = [];
  
  for (let i = 0; i < lyrics.length - 1; i++) {
    const currentEnd = lyrics[i].words[lyrics[i].words.length - 1].end_sec;
    const nextStart = lyrics[i + 1].start_sec;
    const gap = nextStart - currentEnd;
    
    if (gap > threshold) {
      breaks.push({
        start: currentEnd,
        end: nextStart,
        duration: gap
      });
    }
  }
  
  return breaks;
};

/**
 * Calculate optimal scroll position for current lyrics
 * @param {Array} lyrics - Array of LyricLine objects
 * @param {number} activeLineIndex - Index of currently active line
 * @param {number} viewportLines - How many lines to show above/below active
 * @returns {number} Scroll position as line index to center
 */
export const calculateScrollPosition = (lyrics, activeLineIndex, viewportLines = 3) => {
  if (activeLineIndex < 0) return 0;
  
  // Center active line with lookahead for upcoming lines
  const targetPosition = activeLineIndex - viewportLines;
  return Math.max(0, Math.min(targetPosition, lyrics.length - 1));
};

/**
 * Adjust lyrics timing based on calibration offset
 * @param {Array} lyrics - Array of LyricLine objects
 * @param {number} offsetSec - Timing offset in seconds (positive = lyrics appear late)
 * @returns {Array} Adjusted lyrics
 */
export const applyTimingOffset = (lyrics, offsetSec) => {
  if (!offsetSec || offsetSec === 0) return lyrics;
  
  return lyrics.map(line => ({
    ...line,
    start_sec: line.start_sec - offsetSec,
    end_sec: line.end_sec - offsetSec,
    words: line.words.map(word => ({
      ...word,
      start_sec: word.start_sec - offsetSec,
      end_sec: word.end_sec - offsetSec
    }))
  }));
};

/**
 * Detect if audio timing is drifting and calculate correction
 * @param {number} expectedTime - What time should be based on audio start
 * @param {number} actualTime - Current audio.currentTime
 * @param {number} threshold - Acceptable drift before correction (default 0.05s)
 * @returns {Object} { isDrifting, driftAmount, shouldCorrect }
 */
export const detectTimingDrift = (expectedTime, actualTime, threshold = 0.05) => {
  const drift = actualTime - expectedTime;
  const absDrift = Math.abs(drift);
  
  return {
    isDrifting: absDrift > threshold,
    driftAmount: drift,
    shouldCorrect: absDrift > threshold * 2 // Correct if drift is 2x threshold
  };
};

/**
 * Smooth timing value to prevent jitter
 * @param {number} newTime - New timing value
 * @param {number} prevTime - Previous timing value
 * @param {number} smoothing - Smoothing factor (0-1, higher = smoother)
 * @returns {number} Smoothed timing value
 */
export const smoothTime = (newTime, prevTime, smoothing = 0.7) => {
  if (prevTime === 0) return newTime;
  
  // Only smooth small changes (< 0.1s jumps are likely jitter)
  const delta = Math.abs(newTime - prevTime);
  if (delta > 0.1) {
    // Large jump - likely seek or correction, don't smooth
    return newTime;
  }
  
  return prevTime + (newTime - prevTime) * (1 - smoothing);
};

/**
 * Format time for display with consistent width
 * @param {number} secs - Time in seconds
 * @returns {string} Formatted time (MM:SS)
 */
export const formatTime = (secs) => {
  if (isNaN(secs)) return "0:00";
  const minutes = Math.floor(secs / 60);
  const seconds = Math.floor(secs % 60);
  return `${minutes}:${seconds < 10 ? '0' : ''}${seconds}`;
};

/**
 * Calculate time until next lyric event
 * @param {Array} lyrics - Array of LyricLine objects
 * @param {number} currentTime - Current playback time
 * @returns {Object} { nextLyricTime, timeUntil, isBeforeFirstLyric }
 */
export const getTimeToNextLyric = (lyrics, currentTime) => {
  if (!lyrics || lyrics.length === 0) {
    return { nextLyricTime: null, timeUntil: null, isBeforeFirstLyric: false };
  }

  const firstLyricStart = lyrics[0].start_sec;
  
  // Check if we're before the first lyric
  if (currentTime < firstLyricStart) {
    return {
      nextLyricTime: firstLyricStart,
      timeUntil: firstLyricStart - currentTime,
      isBeforeFirstLyric: true
    };
  }
  
  // Find next lyric after current time
  for (const line of lyrics) {
    if (line.start_sec > currentTime) {
      return {
        nextLyricTime: line.start_sec,
        timeUntil: line.start_sec - currentTime,
        isBeforeFirstLyric: false
      };
    }
  }
  
  return { nextLyricTime: null, timeUntil: null, isBeforeFirstLyric: false };
};
