import { useState, useEffect } from 'react';
import { X, RotateCcw, Check } from 'lucide-react';

/**
 * Timing calibration component for adjusting lyrics sync offset
 * Helps users compensate for audio latency or systematic timing drift
 */
const TimingCalibration = ({ 
    isOpen, 
    onClose, 
    songId, 
    currentTime, 
    lyrics,
    onOffsetChange 
}) => {
    const [offset, setOffset] = useState(0);
    const [testWord, setTestWord] = useState(null);

    useEffect(() => {
        // Load stored offset
        const storedOffset = localStorage.getItem(`timing_offset_${songId}`);
        if (storedOffset) {
            setOffset(parseFloat(storedOffset));
        }
    }, [songId, isOpen]);

    // Find current word for testing
    useEffect(() => {
        if (!lyrics || !isOpen) return;
        
        for (const line of lyrics) {
            for (const word of line.words) {
                if (currentTime >= word.start_sec && currentTime < word.end_sec) {
                    setTestWord(word.text);
                    return;
                }
            }
        }
        setTestWord(null);
    }, [currentTime, lyrics, isOpen]);

    const handleOffsetChange = (newOffset) => {
        setOffset(newOffset);
        localStorage.setItem(`timing_offset_${songId}`, newOffset.toString());
        onOffsetChange(newOffset);
    };

    const handleReset = () => {
        setOffset(0);
        localStorage.removeItem(`timing_offset_${songId}`);
        onOffsetChange(0);
    };

    const handleSave = () => {
        localStorage.setItem(`timing_offset_${songId}`, offset.toString());
        onClose();
    };

    if (!isOpen) return null;

    return (
        <div style={{
            position: 'fixed',
            inset: 0,
            background: 'hsla(240, 10%, 4%, 0.9)',
            backdropFilter: 'blur(8px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 1000,
            padding: '1rem'
        }}>
            <div 
                className="glass"
                style={{
                    maxWidth: '500px',
                    width: '100%',
                    borderRadius: 'var(--radius-lg)',
                    padding: '2rem',
                    position: 'relative'
                }}
            >
                {/* Close button */}
                <button
                    onClick={onClose}
                    style={{
                        position: 'absolute',
                        top: '1rem',
                        right: '1rem',
                        background: 'none',
                        border: 'none',
                        color: 'hsl(var(--text-muted))',
                        cursor: 'pointer',
                        padding: '0.5rem'
                    }}
                >
                    <X size={20} />
                </button>

                <h3 style={{ marginBottom: '0.5rem' }}>Timing Calibration</h3>
                <p style={{ color: 'hsl(var(--text-secondary))', marginBottom: '1.5rem', fontSize: '0.9rem' }}>
                    Adjust lyrics timing if they appear too early or late
                </p>

                {/* Current word indicator */}
                {testWord && (
                    <div style={{
                        background: 'hsla(var(--accent-primary) / 0.1)',
                        border: '1px solid hsla(var(--accent-primary) / 0.3)',
                        borderRadius: 'var(--radius-sm)',
                        padding: '1rem',
                        marginBottom: '1.5rem',
                        textAlign: 'center'
                    }}>
                        <p style={{ color: 'hsl(var(--text-muted))', fontSize: '0.85rem', marginBottom: '0.5rem' }}>
                            Current word:
                        </p>
                        <p style={{ 
                            fontSize: '1.5rem', 
                            fontWeight: 600,
                            color: 'hsl(var(--accent-primary))'
                        }}>
                            "{testWord}"
                        </p>
                    </div>
                )}

                {/* Offset slider */}
                <div style={{ marginBottom: '1.5rem' }}>
                    <label style={{ 
                        display: 'flex', 
                        justifyContent: 'space-between',
                        marginBottom: '0.75rem',
                        fontSize: '0.9rem'
                    }}>
                        <span>Timing Offset</span>
                        <span style={{ 
                            color: 'hsl(var(--accent-primary))',
                            fontWeight: 600,
                            fontFamily: 'monospace'
                        }}>
                            {offset > 0 ? '+' : ''}{(offset * 1000).toFixed(0)}ms
                        </span>
                    </label>
                    <input
                        type="range"
                        min="-1.0"
                        max="1.0"
                        step="0.05"
                        value={offset}
                        onChange={(e) => handleOffsetChange(parseFloat(e.target.value))}
                        style={{
                            width: '100%',
                            accentColor: 'hsl(var(--accent-primary))'
                        }}
                    />
                    <div style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        fontSize: '0.75rem',
                        color: 'hsl(var(--text-muted))',
                        marginTop: '0.5rem'
                    }}>
                        <span>-1000ms (Earlier)</span>
                        <span>+1000ms (Later)</span>
                    </div>
                </div>

                {/* Explanation */}
                <div style={{
                    background: 'hsla(0, 0%, 100%, 0.03)',
                    borderRadius: 'var(--radius-sm)',
                    padding: '1rem',
                    marginBottom: '1.5rem',
                    fontSize: '0.85rem',
                    color: 'hsl(var(--text-secondary))'
                }}>
                    <p style={{ marginBottom: '0.5rem' }}>
                        <strong style={{ color: 'white' }}>How to calibrate:</strong>
                    </p>
                    <ol style={{ marginLeft: '1rem', lineHeight: 1.6 }}>
                        <li>Play the song and watch the lyrics</li>
                        <li>If words appear <em>before</em> they're sung, move slider right (+)</li>
                        <li>If words appear <em>after</em> they're sung, move slider left (-)</li>
                        <li>Adjust until sync feels natural</li>
                    </ol>
                </div>

                {/* Actions */}
                <div style={{ display: 'flex', gap: '1rem', justifyContent: 'flex-end' }}>
                    <button
                        onClick={handleReset}
                        style={{
                            display: 'flex',
                            alignItems: 'center',
                            gap: '0.5rem',
                            padding: '0.75rem 1.25rem',
                            background: 'hsla(0, 0%, 100%, 0.1)',
                            border: '1px solid hsla(0, 0%, 100%, 0.2)',
                            borderRadius: 'var(--radius-sm)',
                            color: 'white',
                            cursor: 'pointer',
                            fontSize: '0.9rem'
                        }}
                    >
                        <RotateCcw size={16} />
                        Reset
                    </button>
                    <button
                        onClick={handleSave}
                        style={{
                            display: 'flex',
                            alignItems: 'center',
                            gap: '0.5rem',
                            padding: '0.75rem 1.25rem',
                            background: 'hsl(var(--accent-primary))',
                            border: 'none',
                            borderRadius: 'var(--radius-sm)',
                            color: 'white',
                            cursor: 'pointer',
                            fontSize: '0.9rem',
                            fontWeight: 600
                        }}
                    >
                        <Check size={16} />
                        Save Calibration
                    </button>
                </div>
            </div>
        </div>
    );
};

export default TimingCalibration;
