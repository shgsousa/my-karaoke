import { useState, useEffect, useRef, useMemo } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import api from '../api';
import { Play, Pause, SkipBack, SkipForward, Volume2, Volume1, VolumeX, Music, Settings, Edit2, ArrowLeft, Mic, MicOff, Sliders } from 'lucide-react';
import MetadataEditor from './MetadataEditor';
import TimingCalibration from './TimingCalibration';
import WaveformVisualizer from './WaveformVisualizer';
import { motion, AnimatePresence } from 'framer-motion';
import { useAudioPlayer } from '../hooks/useAudioPlayer';
import {
    getWordState,
    getLineState,
    findNextEvent,
    findInstrumentalBreaks,
    formatTime,
    applyTimingOffset
} from '../utils/lyricsTiming';

const PlayerV2 = () => {
    const { id } = useParams();
    const navigate = useNavigate();
    const [song, setSong] = useState(null);
    const [lyrics, setLyrics] = useState([]);
    const [timingOffset, setTimingOffset] = useState(0);
    const [showCalibration, setShowCalibration] = useState(false);
    const [showMetadataEditor, setShowMetadataEditor] = useState(false);

    // Independent stem controls
    const [vocalsVol, setVocalsVol] = useState(1.0);
    const [vocalsMuted, setVocalsMuted] = useState(true); // Muted by default
    const [instVol, setInstVol] = useState(1.0);
    const [instMuted, setInstMuted] = useState(false);

    const lyricsContainerRef = useRef(null);
    const scrollTimeoutRef = useRef(null);

    const audioSources = useMemo(() => ({
        instrumental: `http://localhost:8000/api/songs/${id}/audio?stem=no_vocals`,
        vocals: `http://localhost:8000/api/songs/${id}/audio?stem=vocals`
    }), [id]);

    const {
        isPlaying,
        currentTime,
        duration,
        volume: masterVolume,
        isLoading,
        audioLatency,
        togglePlay,
        seek,
        setVolume,
        setStemVolume,
        getAnalyser
    } = useAudioPlayer(audioSources);

    // Apply per-stem volumes
    useEffect(() => {
        if (!isLoading) {
            setStemVolume('vocals', vocalsMuted ? 0 : vocalsVol);
            setStemVolume('instrumental', instMuted ? 0 : instVol);
        }
    }, [vocalsVol, vocalsMuted, instVol, instMuted, isLoading, setStemVolume]);

    // Fetch song data
    useEffect(() => {
        const fetchSongData = async () => {
            try {
                const [songRes, lyricsRes] = await Promise.all([
                    api.get(`/songs/${id}`),
                    api.get(`/songs/${id}/lyrics`)
                ]);
                setSong(songRes.data);
                const storedOffset = localStorage.getItem(`timing_offset_${id}`);
                const offset = storedOffset ? parseFloat(storedOffset) : 0;
                setTimingOffset(offset);
                const adjustedLyrics = applyTimingOffset(sanitizeLyrics(lyricsRes.data), offset);
                setLyrics(adjustedLyrics);
            } catch (err) {
                console.error("Failed to fetch song data", err);
            }
        };
        fetchSongData();
        return () => {
            if (scrollTimeoutRef.current) clearTimeout(scrollTimeoutRef.current);
        };
    }, [id]);

    const lineStates = useMemo(() => {
        return lyrics.map(line => getLineState(line, currentTime, 3));
    }, [lyrics, currentTime]);

    const activeLineIndex = useMemo(() => {
        const activeIdx = lineStates.findIndex(l => l.state === 'active');
        const upcomingIdx = lineStates.findIndex(l => l.state === 'upcoming');
        return activeIdx >= 0 ? activeIdx : upcomingIdx;
    }, [lineStates]);

    useEffect(() => {
        if (activeLineIndex < 0 || !lyricsContainerRef.current) return;
        if (scrollTimeoutRef.current) clearTimeout(scrollTimeoutRef.current);
        scrollTimeoutRef.current = setTimeout(() => {
            const activeEl = lyricsContainerRef.current?.children[activeLineIndex];
            if (activeEl) activeEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }, 100);
    }, [activeLineIndex]);

    useEffect(() => {
        if (!isLoading && duration > 0) {
            const timer = setTimeout(() => togglePlay(), 500);
            return () => clearTimeout(timer);
        }
    }, [isLoading, duration]);

    const handleOffsetChange = (newOffset) => {
        setTimingOffset(newOffset);
        const adjustedLyrics = applyTimingOffset(lyrics, newOffset - timingOffset);
        setLyrics(adjustedLyrics);
    };

    useEffect(() => {
        const handleKeyPress = (e) => {
            if (e.code === 'Space') {
                e.preventDefault();
                togglePlay();
            } else if (e.code === 'ArrowLeft') {
                seek(Math.max(0, currentTime - 5));
            } else if (e.code === 'ArrowRight') {
                seek(Math.min(duration, currentTime + 5));
            }
        };
        window.addEventListener('keydown', handleKeyPress);
        return () => window.removeEventListener('keydown', handleKeyPress);
    }, [togglePlay, seek, currentTime, duration, timingOffset]);

    if (isLoading) return <div className="flex-center" style={{ height: '100vh', color: 'white' }}>Loading Stems...</div>;
    if (!song) return <div className="flex-center" style={{ height: '100vh', color: 'white' }}>Song not found</div>;

    return (
        <div style={{
            height: '100vh',
            display: 'flex',
            background: 'hsl(var(--bg-primary))',
            color: 'white',
            overflow: 'hidden'
        }}>
            {/* Left Sidebar - Controls & Mixing */}
            <div className="glass" style={{
                width: '350px',
                borderRight: '1px solid hsla(0,0%,100%,0.1)',
                display: 'flex',
                flexDirection: 'column',
                padding: '1.5rem',
                gap: '2rem',
                zIndex: 10
            }}>
                {/* Back button and Meta */}
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: '1rem' }}>
                    <button onClick={() => navigate('/library')} className="btn-icon">
                        <ArrowLeft size={20} />
                    </button>
                    <div style={{ overflow: 'hidden' }}>
                        <h2 style={{ fontSize: '1.1rem', margin: 0, whiteSpace: 'nowrap', textOverflow: 'ellipsis', overflow: 'hidden' }}>{song.title}</h2>
                        <p style={{ fontSize: '0.85rem', color: 'hsl(var(--text-muted))', margin: 0 }}>{song.artist}</p>
                    </div>
                </div>

                {/* Mixing Desk */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: 'hsl(var(--text-muted))' }}>
                        <Sliders size={16} />
                        <span style={{ fontSize: '0.75rem', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em' }}>Mixing Desk</span>
                    </div>

                    {/* Instrumental Channel */}
                    <div className="glass" style={{ padding: '1rem', borderRadius: 'var(--radius-md)', background: 'hsla(0,0%,100%,0.03)' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.75rem', alignItems: 'center' }}>
                            <span style={{ fontSize: '0.85rem', fontWeight: 500 }}>Instrumental</span>
                            <button
                                onClick={() => setInstMuted(!instMuted)}
                                style={{ background: 'none', border: 'none', cursor: 'pointer', color: instMuted ? 'hsl(var(--accent-primary))' : 'white' }}
                            >
                                {instMuted ? <VolumeX size={18} /> : <Volume2 size={18} />}
                            </button>
                        </div>
                        <WaveformVisualizer analyser={getAnalyser('instrumental')} color="hsl(var(--accent-secondary))" />
                        <input
                            type="range" min="0" max="1" step="0.01"
                            value={instVol}
                            onChange={(e) => setInstVol(parseFloat(e.target.value))}
                            style={{ width: '100%', marginTop: '0.75rem', accentColor: 'hsl(var(--accent-secondary))' }}
                        />
                    </div>

                    {/* Vocals Channel */}
                    <div className="glass" style={{ padding: '1rem', borderRadius: 'var(--radius-md)', background: 'hsla(0,0%,100%,0.03)' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.75rem', alignItems: 'center' }}>
                            <span style={{ fontSize: '0.85rem', fontWeight: 500 }}>Vocals</span>
                            <button
                                onClick={() => setVocalsMuted(!vocalsMuted)}
                                style={{ background: 'none', border: 'none', cursor: 'pointer', color: vocalsMuted ? 'hsl(var(--accent-primary))' : 'white' }}
                            >
                                {vocalsMuted ? <MicOff size={18} /> : <Mic size={18} />}
                            </button>
                        </div>
                        <WaveformVisualizer analyser={getAnalyser('vocals')} color="hsl(var(--accent-primary))" />
                        <input
                            type="range" min="0" max="1" step="0.01"
                            value={vocalsVol}
                            onChange={(e) => setVocalsVol(parseFloat(e.target.value))}
                            style={{ width: '100%', marginTop: '0.75rem', accentColor: 'hsl(var(--accent-primary))' }}
                        />
                    </div>
                </div>

                <div style={{ flex: 1 }} />

                {/* Main Playback Controls */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                    <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: '1.5rem' }}>
                        <button onClick={() => seek(Math.max(0, currentTime - 10))} className="btn-icon"><SkipBack size={20} /></button>
                        <button
                            onClick={togglePlay}
                            style={{
                                width: '60px', height: '60px', borderRadius: '50%',
                                background: 'linear-gradient(135deg, hsl(var(--accent-primary)), hsl(var(--accent-glow)))',
                                border: 'none', display: 'flex', alignItems: 'center', justifyContent: 'center',
                                boxShadow: '0 0 20px hsla(var(--accent-primary) / 0.3)', cursor: 'pointer'
                            }}
                        >
                            {isPlaying ? <Pause size={28} color="white" /> : <Play size={28} fill="white" color="white" />}
                        </button>
                        <button onClick={() => seek(Math.min(duration, currentTime + 10))} className="btn-icon"><SkipForward size={20} /></button>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                        <span style={{ fontSize: '0.75rem', fontVariantNumeric: 'tabular-nums', width: '35px' }}>{formatTime(currentTime)}</span>
                        <input
                            type="range" min="0" max={duration || 100}
                            value={currentTime}
                            onChange={(e) => seek(parseFloat(e.target.value))}
                            style={{ flex: 1, accentColor: 'hsl(var(--accent-primary))' }}
                        />
                        <span style={{ fontSize: '0.75rem', fontVariantNumeric: 'tabular-nums', width: '35px' }}>{formatTime(duration)}</span>
                    </div>
                </div>

                {/* Settings Toggle */}
                <button onClick={() => setShowCalibration(true)} className="btn-icon" style={{ alignSelf: 'center', opacity: 0.5 }}>
                    <Settings size={18} />
                </button>
            </div>

            {/* Right Side - Lyrics Rendering */}
            <div style={{
                flex: 1,
                position: 'relative',
                overflow: 'hidden',
                background: 'linear-gradient(to bottom, transparent, hsla(0,0%,0%,0.2))'
            }}>
                <div
                    ref={lyricsContainerRef}
                    style={{
                        height: '100%',
                        overflowY: 'auto',
                        padding: '6rem 4rem',
                        display: 'flex',
                        flexDirection: 'column',
                        alignItems: 'center'
                    }}
                >
                    {lyrics.map((line, idx) => {
                        const lineState = lineStates[idx];
                        if (lineState.state === 'hidden' && lineState.distanceSec > 30) return null;

                        return (
                            <motion.div
                                key={idx}
                                initial={{ opacity: 0, y: 20 }}
                                animate={{ opacity: lineState.state === 'past' ? 0.3 : lineState.state === 'active' ? 1 : 0.6, y: 0 }}
                                transition={{ duration: 0.4 }}
                                style={{
                                    textAlign: 'center',
                                    marginBottom: '3rem',
                                    display: 'flex',
                                    flexWrap: 'wrap',
                                    justifyContent: 'center',
                                    gap: '0.6rem',
                                    maxWidth: '85%',
                                    filter: lineState.state === 'past' ? 'blur(1px)' : 'none'
                                }}
                            >
                                {line.words.map((word, wIdx) => {
                                    const wordState = getWordState(word, currentTime, 0.3);
                                    const isCurrent = wordState.state === 'current';
                                    return (
                                        <motion.span
                                            key={wIdx}
                                            animate={{
                                                color: isCurrent ? 'hsl(var(--accent-primary))' : lineState.state === 'past' ? 'hsl(var(--text-muted))' : 'white',
                                                textShadow: isCurrent ? `0 0 20px hsla(var(--accent-primary) / 0.5)` : 'none'
                                            }}
                                            style={{
                                                fontSize: '2rem',
                                                fontWeight: isCurrent ? 700 : 400,
                                                display: 'inline-block'
                                            }}
                                        >
                                            {word.text}
                                        </motion.span>
                                    );
                                })}
                            </motion.div>
                        );
                    })}
                </div>
            </div>

            <TimingCalibration
                isOpen={showCalibration}
                onClose={() => setShowCalibration(false)}
                songId={id}
                currentTime={currentTime}
                lyrics={lyrics}
                onOffsetChange={handleOffsetChange}
            />

            <MetadataEditor
                song={song}
                isOpen={showMetadataEditor}
                onClose={() => setShowMetadataEditor(false)}
                onSave={(updatedSong) => setSong(updatedSong)}
            />
        </div>
    );
};

const sanitizeLyrics = (data) => {
    if (!data || !Array.isArray(data)) return [];
    const sortedLines = [...data].sort((a, b) => {
        const startA = a.words?.[0]?.start_sec || 0;
        const startB = b.words?.[0]?.start_sec || 0;
        return startA - startB;
    });
    return sortedLines.map(line => {
        if (!line.words || line.words.length === 0) return line;
        return {
            ...line,
            start_sec: line.words[0].start_sec,
            end_sec: line.words[line.words.length - 1].end_sec
        };
    });
};

export default PlayerV2;
