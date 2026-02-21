import { useState, useEffect, useRef, useCallback } from 'react';

/**
 * Custom hook for precise audio playback using Web Audio API
 * Supports multiple synchronized stems (e.g. vocals, instruments)
 */
export const useAudioPlayer = (audioSources) => {
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [masterVolume, setMasterVolume] = useState(1.0);
  const [isLoading, setIsLoading] = useState(true);
  const [audioLatency, setAudioLatency] = useState(0);

  const audioContextRef = useRef(null);
  const stemsRef = useRef({}); // id -> { audio, sourceNode, gainNode, analyserNode }
  const masterGainRef = useRef(null);
  const animationFrameRef = useRef(null);
  const audioLatencyRef = useRef(0);

  // Initialize AudioContext and nodes
  useEffect(() => {
    if (!audioSources || Object.keys(audioSources).length === 0) return;

    const initAudio = async () => {
      try {
        setIsLoading(true);

        const AudioContext = window.AudioContext || window.webkitAudioContext;
        audioContextRef.current = new AudioContext({
          latencyHint: 'interactive',
          sampleRate: 44100
        });

        masterGainRef.current = audioContextRef.current.createGain();
        masterGainRef.current.connect(audioContextRef.current.destination);

        if (audioContextRef.current.baseLatency) {
          const latencyMs = audioContextRef.current.baseLatency * 1000;
          setAudioLatency(latencyMs);
          audioLatencyRef.current = latencyMs;
        }

        const stemIds = Object.keys(audioSources);
        const newStems = {};

        // Load all stems
        await Promise.all(stemIds.map(async (id) => {
          const url = audioSources[id];
          const audio = new Audio(url);
          audio.crossOrigin = 'anonymous';

          await new Promise((resolve, reject) => {
            audio.addEventListener('canplaythrough', resolve, { once: true });
            audio.addEventListener('error', reject, { once: true });
            audio.load();
          });

          const sourceNode = audioContextRef.current.createMediaElementSource(audio);
          const gainNode = audioContextRef.current.createGain();
          const analyserNode = audioContextRef.current.createAnalyser();

          // Configure analyser
          analyserNode.fftSize = 256;

          // Chain: Source -> Analyser -> Gain -> Master Gain
          sourceNode.connect(analyserNode);
          analyserNode.connect(gainNode);
          gainNode.connect(masterGainRef.current);

          // Default state: Mute vocals by default
          if (id === 'vocals') {
            gainNode.gain.value = 0;
          }

          newStems[id] = { audio, sourceNode, gainNode, analyserNode };
        }));

        stemsRef.current = newStems;

        // Use the duration of the first stem as representative
        if (stemIds.length > 0) {
          setDuration(stemsRef.current[stemIds[0]].audio.duration);
        }

        setIsLoading(false);

      } catch (error) {
        console.error('Audio initialization failed:', error);
        setIsLoading(false);
      }
    };

    initAudio();

    return () => {
      if (animationFrameRef.current) {
        cancelAnimationFrame(animationFrameRef.current);
      }
      Object.values(stemsRef.current).forEach(({ audio }) => {
        audio.pause();
        audio.src = '';
      });
      if (audioContextRef.current && audioContextRef.current.state !== 'closed') {
        audioContextRef.current.close();
      }
    };
  }, [JSON.stringify(audioSources)]);

  // Update current time with precise timing
  const updateCurrentTime = useCallback(() => {
    if (!audioContextRef.current) return;

    const stemIds = Object.keys(stemsRef.current);
    if (stemIds.length === 0) return;

    // Use the first stem as the timing master
    const masterAudio = stemsRef.current[stemIds[0]].audio;

    if (isPlaying && audioContextRef.current.state === 'running') {
      const compensatedTime = Math.max(0, masterAudio.currentTime - (audioLatencyRef.current / 1000));
      setCurrentTime(compensatedTime);
    }

    animationFrameRef.current = requestAnimationFrame(updateCurrentTime);
  }, [isPlaying]);

  useEffect(() => {
    if (isPlaying) {
      animationFrameRef.current = requestAnimationFrame(updateCurrentTime);
    } else {
      if (animationFrameRef.current) {
        cancelAnimationFrame(animationFrameRef.current);
      }
    }

    return () => {
      if (animationFrameRef.current) {
        cancelAnimationFrame(animationFrameRef.current);
      }
    };
  }, [isPlaying, updateCurrentTime]);

  // Play/Pause controls
  const play = useCallback(async () => {
    if (!audioContextRef.current) return;

    if (audioContextRef.current.state === 'suspended') {
      await audioContextRef.current.resume();
    }

    await Promise.all(Object.values(stemsRef.current).map(({ audio }) => audio.play()));
    setIsPlaying(true);
  }, []);

  const pause = useCallback(() => {
    Object.values(stemsRef.current).forEach(({ audio }) => audio.pause());
    setIsPlaying(false);
  }, []);

  const togglePlay = useCallback(() => {
    if (isPlaying) {
      pause();
    } else {
      play();
    }
  }, [isPlaying, play, pause]);

  // Seek with precise timing
  const seek = useCallback((time) => {
    const targetTime = Math.max(0, Math.min(time, duration));
    Object.values(stemsRef.current).forEach(({ audio }) => {
      audio.currentTime = targetTime;
    });
    setCurrentTime(targetTime);
  }, [duration]);

  // Master Volume control
  useEffect(() => {
    if (masterGainRef.current) {
      masterGainRef.current.gain.value = masterVolume;
    }
  }, [masterVolume]);

  // Per-stem volume control
  const setStemVolume = useCallback((id, vol) => {
    if (stemsRef.current[id]) {
      stemsRef.current[id].gainNode.gain.value = vol;
    }
  }, []);

  const getAnalyser = useCallback((id) => {
    return stemsRef.current[id]?.analyserNode;
  }, []);

  // Event listeners for audio elements (check if all ended)
  useEffect(() => {
    const stemIds = Object.keys(stemsRef.current);
    if (stemIds.length === 0) return;

    // We only need to listen to one stem for the 'ended' event generally
    const masterAudio = stemsRef.current[stemIds[0]].audio;

    const handleEnded = () => {
      setIsPlaying(false);
      setCurrentTime(0);
      Object.values(stemsRef.current).forEach(({ audio }) => {
        audio.currentTime = 0;
      });
    };

    const handleTimeUpdate = () => {
      if (!isPlaying) {
        setCurrentTime(masterAudio.currentTime);
      }
    };

    masterAudio.addEventListener('ended', handleEnded);
    masterAudio.addEventListener('timeupdate', handleTimeUpdate);

    return () => {
      masterAudio.removeEventListener('ended', handleEnded);
      masterAudio.removeEventListener('timeupdate', handleTimeUpdate);
    };
  }, [isPlaying]);

  return {
    isPlaying,
    currentTime,
    duration,
    volume: masterVolume,
    isLoading,
    audioLatency,
    play,
    pause,
    togglePlay,
    seek,
    setVolume: setMasterVolume,
    setStemVolume,
    getAnalyser
  };
};
