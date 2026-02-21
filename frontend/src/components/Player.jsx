import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Howl, Howler } from 'howler';
import api from '../api';
import { Play, Pause, SkipBack, SkipForward, Volume2 } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';


const Player = () => {
    const { id } = useParams();
    const navigate = useNavigate();
    const [song, setSong] = useState(null);
    const [lyrics, setLyrics] = useState([]);
    const [isPlaying, setIsPlaying] = useState(false);
    const [currentTime, setCurrentTime] = useState(0);
    const [duration, setDuration] = useState(0);
    const [volume, setVolume] = useState(1.0);
    const [activeLineIndex, setActiveLineIndex] = useState(-1);
    const [nextLyricTime, setNextLyricTime] = useState(null);
    const [isLoading, setIsLoading] = useState(true);

    const soundRef = useRef(null);
    const requestRef = useRef(null);
    const lyricsContainerRef = useRef(null);

    useEffect(() => {
        fetchSongData();
        return () => {
            if (soundRef.current) {
                soundRef.current.unload();
            }
            cancelAnimationFrame(requestRef.current);
        };
    }, [id]);

    const fetchSongData = async () => {
        try {
            setIsLoading(true);
            const [songRes, lyricsRes] = await Promise.all([
                api.get(`/songs/${id}`),
                api.get(`/songs/${id}/lyrics`)
            ]);
            setSong(songRes.data);
            setSong(songRes.data);
            setLyrics(sanitizeLyrics(lyricsRes.data));

            // Initialize Audio
            // We use the ID to request audio. 
            // The ID format in URL is fingerprint_hash.
            // The API endpoint expects that string.
            const audioUrl = `http://localhost:8000/api/songs/${id}/audio?stem=no_vocals`;

            if (soundRef.current) soundRef.current.unload();

            const sound = new Howl({
                src: [audioUrl],
                format: ['wav'],
                html5: true, // Force HTML5 Audio to stream large files
                onload: () => {
                    setDuration(sound.duration());
                    setIsLoading(false);
                    // Auto-play
                    sound.play();
                },
                onplay: () => {
                    setIsPlaying(true);
                    requestRef.current = requestAnimationFrame(updateProgress);
                },
                onpause: () => {
                    setIsPlaying(false);
                    cancelAnimationFrame(requestRef.current);
                },
                onend: () => {
                    setIsPlaying(false);
                    cancelAnimationFrame(requestRef.current);
                },
                onloaderror: (id, err) => {
                    console.error("Load error", err);
                    setIsLoading(false);
                }
            });

            soundRef.current = sound;

        } catch (err) {
            console.error("Failed to fetch song data", err);
            setIsLoading(false);
        }
    };

    const updateProgress = () => {
        if (soundRef.current && soundRef.current.playing()) {
            const seek = soundRef.current.seek();
            setCurrentTime(seek || 0);
            requestRef.current = requestAnimationFrame(updateProgress);
        }
    };

    useEffect(() => {
        // Sync lyrics
        if (!lyrics.length) return;

        // Find active line
        let activeIndex = -1;
        let nextTime = null;

        for (let i = 0; i < lyrics.length; i++) {
            if (lyrics[i].start_sec <= currentTime && currentTime < lyrics[i].words[lyrics[i].words.length - 1].end_sec + 2) {
                // Keep line active a bit longer (2s) so it doesn't disappear instantly
                activeIndex = i;
            }

            // Find next line start
            if (lyrics[i].start_sec > currentTime) {
                nextTime = lyrics[i].start_sec;
                break; // Found the immediate next line
            }
        }

        // DEBUG LOG
        // console.log(`Time: ${currentTime.toFixed(2)}, ActiveIdx: ${activeIndex}`);

        // If we found a next time, update state
        if (nextTime !== null) {
            // Show countdown if within 60 seconds 
            // OR if we are before the very first line (activeIndex is -1 and nextTime is the first line's start)
            const isBeforeFirstLine = activeIndex === -1 && lyrics.length > 0 && nextTime === lyrics[0].start_sec;

            if ((nextTime - currentTime) < 60 || isBeforeFirstLine) {
                setNextLyricTime(nextTime);
            } else {
                setNextLyricTime(null);
            }
        } else {
            setNextLyricTime(null);
        }

        if (activeIndex !== activeLineIndex) {
            setActiveLineIndex(activeIndex);
            // Scroll to active line
            if (lyricsContainerRef.current && activeIndex !== -1) {
                const activeEl = lyricsContainerRef.current.children[activeIndex];
                if (activeEl) {
                    activeEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
                }
            }
        }
    }, [currentTime, lyrics]);

    const togglePlay = () => {
        if (!soundRef.current) return;
        if (isPlaying) {
            soundRef.current.pause();
        } else {
            soundRef.current.play();
        }
    };

    const handleSeek = (e) => {
        const seekTime = parseFloat(e.target.value);
        if (soundRef.current) {
            soundRef.current.seek(seekTime);
            setCurrentTime(seekTime);
        }
    };

    if (isLoading) return <div className="flex-center" style={{ height: '100vh' }}>Loading Song...</div>;
    if (!song) return <div>Song not found</div>;

    return (
        <div className="player-container" style={{
            height: '100vh',
            display: 'flex',
            flexDirection: 'column',
            background: `linear-gradient(to bottom, hsla(var(--bg-secondary)/0.8), hsla(var(--bg-primary)/0.9)), url(${song.cover_art_url}) no-repeat center center/cover`
        }}>
            {/* Header */}
            <div style={{ padding: '1rem', display: 'flex', alignItems: 'center', background: 'hsla(0,0%,0%,0.2)' }}>
                <button onClick={() => navigate('/')} className="glass" style={{ padding: '0.5rem', borderRadius: '50%', border: 'none', color: 'white' }}>
                    <SkipBack size={20} />
                </button>
                <div style={{ marginLeft: '1rem' }}>
                    <h2 style={{ fontSize: '1.2rem', margin: 0 }}>{song.title}</h2>
                    <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', margin: 0 }}>{song.artist}</p>
                </div>
            </div>

            {/* Lyrics Area */}
            <div className="lyrics-area" style={{ flex: 1, overflowY: 'auto', padding: '2rem 1rem', display: 'flex', flexDirection: 'column', alignItems: 'center', position: 'relative' }} ref={lyricsContainerRef}>

                {/* Countdown Overlay */}
                <AnimatePresence>
                    {nextLyricTime && (nextLyricTime - currentTime) > 0 && activeLineIndex === -1 && (
                        <motion.div
                            initial={{ opacity: 0, scale: 0.8 }}
                            animate={{ opacity: 1, scale: 1 }}
                            exit={{ opacity: 0, scale: 1.5 }}
                            style={{
                                position: 'fixed',
                                top: '40%',
                                left: '50%',
                                transform: 'translate(-50%, -50%)',
                                zIndex: 10,
                                background: 'hsla(0,0%,0%,0.6)',
                                backdropFilter: 'blur(4px)',
                                padding: '1rem 2rem',
                                borderRadius: 'var(--radius-lg)',
                                border: '1px solid hsla(var(--accent-primary)/0.3)',
                                pointerEvents: 'none'
                            }}
                        >
                            <h2 style={{ color: 'hsl(var(--accent-primary))', fontSize: '3rem', margin: 0 }}>
                                {Math.ceil(nextLyricTime - currentTime)}
                            </h2>
                            <p style={{ color: 'white', margin: 0, fontSize: '0.8rem', textTransform: 'uppercase', letterSpacing: '2px' }}>Vocals In</p>
                        </motion.div>
                    )}
                </AnimatePresence>

                {lyrics.map((line, index) => {
                    const isActive = index === activeLineIndex;
                    const isPast = index < activeLineIndex;

                    return (
                        <motion.div
                            key={index}
                            initial={{ opacity: 0 }}
                            animate={{
                                opacity: isActive ? 1 : isPast ? 0.3 : 0.5,
                                scale: isActive ? 1.05 : 1,
                            }}
                            style={{
                                textAlign: 'center',
                                marginBottom: '1.5rem',
                                transition: 'all 0.3s ease',
                                display: 'flex',
                                flexWrap: 'wrap',
                                justifyContent: 'center',
                                gap: '0.4rem',
                                maxWidth: '90%'
                            }}
                        >
                            {line.words.map((word, wIndex) => (
                                <span
                                    key={wIndex}
                                    style={{
                                        fontSize: isActive ? '2rem' : '1.5rem',
                                        fontWeight: isActive ? 700 : 400,
                                        color: isActive ? 'hsl(var(--accent-primary))' : 'white',
                                        textShadow: isActive ? '0 0 10px hsla(var(--accent-primary)/0.5)' : 'none',
                                        transition: 'color 0.2s ease-out'
                                    }}
                                >
                                    {word.text}
                                </span>
                            ))}
                        </motion.div>
                    );
                })}
            </div>

            {/* Controls */}
            <div className="glass controls-area" style={{ padding: '2rem', borderTopLeftRadius: '20px', borderTopRightRadius: '20px' }}>
                {/* Progress Bar */}
                <div style={{ display: 'flex', alignItems: 'center', marginBottom: '1rem', gap: '1rem' }}>
                    <span style={{ fontSize: '0.8rem', fontVariantNumeric: 'tabular-nums' }}>{formatTime(currentTime)}</span>
                    <input
                        type="range"
                        min="0"
                        max={duration || 100}
                        value={currentTime}
                        onChange={handleSeek}
                        style={{ flex: 1, accentColor: 'hsl(var(--accent-primary))' }}
                    />
                    <span style={{ fontSize: '0.8rem', fontVariantNumeric: 'tabular-nums' }}>{formatTime(duration)}</span>
                </div>

                {/* Buttons */}
                <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: '2rem' }}>
                    <SkipBack size={24} color="white" style={{ cursor: 'pointer' }} />
                    <button
                        onClick={togglePlay}
                        style={{
                            width: '60px',
                            height: '60px',
                            borderRadius: '50%',
                            background: 'hsl(var(--accent-primary))',
                            border: 'none',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            boxShadow: '0 0 20px hsla(var(--accent-primary)/0.5)'
                        }}
                    >
                        {isPlaying ? <Pause size={30} color="white" /> : <Play size={30} fill="white" color="white" />}
                    </button>
                    <SkipForward size={24} color="white" style={{ cursor: 'pointer' }} />
                </div>
            </div>
        </div>
    );
};

const formatTime = (secs) => {
    if (isNaN(secs)) return "0:00";
    const minutes = Math.floor(secs / 60);
    const seconds = Math.floor(secs % 60);
    return `${minutes}:${seconds < 10 ? '0' : ''}${seconds}`;
};

const sanitizeLyrics = (data) => {
    if (!data || !Array.isArray(data)) return [];

    // 1. Sort by start time to ensure logic works linearly
    const sortedDetails = [...data].sort((a, b) => {
        const startA = a.words?.[0]?.start_sec || 0;
        const startB = b.words?.[0]?.start_sec || 0;
        return startA - startB;
    });

    return sortedDetails.map(line => {
        if (!line.words || line.words.length === 0) return line;

        const lineStart = line.words[0].start_sec;
        const lineEnd = line.words[line.words.length - 1].end_sec;
        const lineDuration = lineEnd - lineStart;
        const numWords = line.words.length;

        let words = line.words.map((w) => ({ ...w })); // clone

        // Check for "Bunching" artifact:
        // Use optional chaining just in case
        if (numWords > 1 && words[0]?.end_sec && words[0]?.start_sec && (words[0].end_sec - words[0].start_sec) > 5.0) {
            const avgDuration = lineDuration / numWords;

            // Interpolation Strategy:
            // Distribute words evenly across the line duration.
            words = words.map((w, i) => {
                return {
                    ...w,
                    start_sec: lineStart + (i * avgDuration),
                    end_sec: lineStart + ((i + 1) * avgDuration)
                };
            });
        } else {
            // Apply standard clamping for individual anomalies
            words = words.map((word) => {
                const duration = word.end_sec - word.start_sec;
                if (duration > 3.0) {
                    return {
                        ...word,
                        end_sec: Math.max(word.start_sec + 3.0, word.end_sec - (duration - 3.0))
                    };
                }
                return word;
            });
        }

        // Re-calculate line start/end
        return {
            ...line,
            words,
            start_sec: words[0].start_sec,
            end_sec: words[words.length - 1].end_sec
        };
    });
};

export default Player;
