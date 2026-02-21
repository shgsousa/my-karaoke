import { useState, useEffect } from 'react';
import { X, Save, Music } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import api from '../api';

const MetadataEditor = ({ song, isOpen, onClose, onSave }) => {
    const [formData, setFormData] = useState({
        title: '',
        artist: '',
        album: '',
        year: '',
        genre: '',
        language: '',
        cover_art_url: '',
        bpm: ''
    });
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState(null);

    // Initialize form with song data
    useEffect(() => {
        if (song) {
            setFormData({
                title: song.title || '',
                artist: song.artist || '',
                album: song.album || '',
                year: song.year || '',
                genre: song.genre || '',
                language: song.language || '',
                cover_art_url: song.cover_art_url || '',
                bpm: song.bpm || ''
            });
        }
    }, [song]);

    const handleChange = (e) => {
        const { name, value } = e.target;
        setFormData(prev => ({ ...prev, [name]: value }));
    };

    const handleSave = async () => {
        setSaving(true);
        setError(null);
        
        try {
            // Build update object with only changed fields
            const update = {};
            if (formData.title !== song.title) update.title = formData.title;
            if (formData.artist !== song.artist) update.artist = formData.artist;
            if (formData.album !== (song.album || '')) update.album = formData.album || null;
            if (formData.year !== (song.year || '')) update.year = formData.year ? parseInt(formData.year) : null;
            if (formData.genre !== (song.genre || '')) update.genre = formData.genre || null;
            if (formData.language !== (song.language || '')) update.language = formData.language || null;
            if (formData.cover_art_url !== (song.cover_art_url || '')) update.cover_art_url = formData.cover_art_url || null;
            if (formData.bpm !== (song.bpm || '')) update.bpm = formData.bpm ? parseFloat(formData.bpm) : null;

            if (Object.keys(update).length === 0) {
                onClose();
                return;
            }

            const response = await api.patch(`/songs/${song.song_id}`, update);
            onSave(response.data);
            onClose();
        } catch (err) {
            console.error('Failed to save metadata:', err);
            setError(err.response?.data?.detail || 'Failed to save changes');
        } finally {
            setSaving(false);
        }
    };

    if (!isOpen || !song) return null;

    return (
        <AnimatePresence>
            <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="modal-overlay"
                style={{
                    position: 'fixed',
                    top: 0,
                    left: 0,
                    right: 0,
                    bottom: 0,
                    backgroundColor: 'rgba(0, 0, 0, 0.8)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    zIndex: 1000,
                    padding: '1rem'
                }}
                onClick={onClose}
            >
                <motion.div
                    initial={{ scale: 0.95, opacity: 0 }}
                    animate={{ scale: 1, opacity: 1 }}
                    exit={{ scale: 0.95, opacity: 0 }}
                    className="glass-card"
                    style={{
                        width: '100%',
                        maxWidth: '500px',
                        maxHeight: '90vh',
                        overflow: 'auto',
                        padding: '1.5rem'
                    }}
                    onClick={e => e.stopPropagation()}
                >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
                        <h2 style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                            <Music size={24} />
                            Edit Metadata
                        </h2>
                        <button
                            onClick={onClose}
                            style={{
                                background: 'none',
                                border: 'none',
                                color: 'inherit',
                                cursor: 'pointer',
                                padding: '0.5rem'
                            }}
                        >
                            <X size={24} />
                        </button>
                    </div>

                    {error && (
                        <div style={{ 
                            padding: '0.75rem', 
                            marginBottom: '1rem', 
                            borderRadius: 'var(--radius-sm)',
                            backgroundColor: 'rgba(239, 68, 68, 0.2)',
                            color: '#ef4444'
                        }}>
                            {error}
                        </div>
                    )}

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                        <div>
                            <label style={{ display: 'block', marginBottom: '0.5rem', fontSize: '0.9rem', color: 'hsl(var(--text-secondary))' }}>
                                Title
                            </label>
                            <input
                                type="text"
                                name="title"
                                value={formData.title}
                                onChange={handleChange}
                                className="glass"
                                style={{
                                    width: '100%',
                                    padding: '0.75rem',
                                    borderRadius: 'var(--radius-sm)',
                                    border: '1px solid hsla(0,0%,100%,0.1)',
                                    backgroundColor: 'hsla(0,0%,100%,0.05)',
                                    color: 'white',
                                    fontSize: '1rem'
                                }}
                            />
                        </div>

                        <div>
                            <label style={{ display: 'block', marginBottom: '0.5rem', fontSize: '0.9rem', color: 'hsl(var(--text-secondary))' }}>
                                Artist
                            </label>
                            <input
                                type="text"
                                name="artist"
                                value={formData.artist}
                                onChange={handleChange}
                                className="glass"
                                style={{
                                    width: '100%',
                                    padding: '0.75rem',
                                    borderRadius: 'var(--radius-sm)',
                                    border: '1px solid hsla(0,0%,100%,0.1)',
                                    backgroundColor: 'hsla(0,0%,100%,0.05)',
                                    color: 'white',
                                    fontSize: '1rem'
                                }}
                            />
                        </div>

                        <div>
                            <label style={{ display: 'block', marginBottom: '0.5rem', fontSize: '0.9rem', color: 'hsl(var(--text-secondary))' }}>
                                Album
                            </label>
                            <input
                                type="text"
                                name="album"
                                value={formData.album}
                                onChange={handleChange}
                                className="glass"
                                style={{
                                    width: '100%',
                                    padding: '0.75rem',
                                    borderRadius: 'var(--radius-sm)',
                                    border: '1px solid hsla(0,0%,100%,0.1)',
                                    backgroundColor: 'hsla(0,0%,100%,0.05)',
                                    color: 'white',
                                    fontSize: '1rem'
                                }}
                            />
                        </div>

                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                            <div>
                                <label style={{ display: 'block', marginBottom: '0.5rem', fontSize: '0.9rem', color: 'hsl(var(--text-secondary))' }}>
                                    Year
                                </label>
                                <input
                                    type="number"
                                    name="year"
                                    value={formData.year}
                                    onChange={handleChange}
                                    className="glass"
                                    style={{
                                        width: '100%',
                                        padding: '0.75rem',
                                        borderRadius: 'var(--radius-sm)',
                                        border: '1px solid hsla(0,0%,100%,0.1)',
                                        backgroundColor: 'hsla(0,0%,100%,0.05)',
                                        color: 'white',
                                        fontSize: '1rem'
                                    }}
                                />
                            </div>

                            <div>
                                <label style={{ display: 'block', marginBottom: '0.5rem', fontSize: '0.9rem', color: 'hsl(var(--text-secondary))' }}>
                                    BPM
                                </label>
                                <input
                                    type="number"
                                    step="0.1"
                                    name="bpm"
                                    value={formData.bpm}
                                    onChange={handleChange}
                                    className="glass"
                                    style={{
                                        width: '100%',
                                        padding: '0.75rem',
                                        borderRadius: 'var(--radius-sm)',
                                        border: '1px solid hsla(0,0%,100%,0.1)',
                                        backgroundColor: 'hsla(0,0%,100%,0.05)',
                                        color: 'white',
                                        fontSize: '1rem'
                                    }}
                                />
                            </div>
                        </div>

                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                            <div>
                                <label style={{ display: 'block', marginBottom: '0.5rem', fontSize: '0.9rem', color: 'hsl(var(--text-secondary))' }}>
                                    Genre
                                </label>
                                <input
                                    type="text"
                                    name="genre"
                                    value={formData.genre}
                                    onChange={handleChange}
                                    className="glass"
                                    style={{
                                        width: '100%',
                                        padding: '0.75rem',
                                        borderRadius: 'var(--radius-sm)',
                                        border: '1px solid hsla(0,0%,100%,0.1)',
                                        backgroundColor: 'hsla(0,0%,100%,0.05)',
                                        color: 'white',
                                        fontSize: '1rem'
                                    }}
                                />
                            </div>

                            <div>
                                <label style={{ display: 'block', marginBottom: '0.5rem', fontSize: '0.9rem', color: 'hsl(var(--text-secondary))' }}>
                                    Language
                                </label>
                                <input
                                    type="text"
                                    name="language"
                                    value={formData.language}
                                    onChange={handleChange}
                                    placeholder="e.g., en, es, pt"
                                    className="glass"
                                    style={{
                                        width: '100%',
                                        padding: '0.75rem',
                                        borderRadius: 'var(--radius-sm)',
                                        border: '1px solid hsla(0,0%,100%,0.1)',
                                        backgroundColor: 'hsla(0,0%,100%,0.05)',
                                        color: 'white',
                                        fontSize: '1rem'
                                    }}
                                />
                            </div>
                        </div>

                        <div>
                            <label style={{ display: 'block', marginBottom: '0.5rem', fontSize: '0.9rem', color: 'hsl(var(--text-secondary))' }}>
                                Cover Art URL
                            </label>
                            <input
                                type="text"
                                name="cover_art_url"
                                value={formData.cover_art_url}
                                onChange={handleChange}
                                placeholder="https://..."
                                className="glass"
                                style={{
                                    width: '100%',
                                    padding: '0.75rem',
                                    borderRadius: 'var(--radius-sm)',
                                    border: '1px solid hsla(0,0%,100%,0.1)',
                                    backgroundColor: 'hsla(0,0%,100%,0.05)',
                                    color: 'white',
                                    fontSize: '1rem'
                                }}
                            />
                        </div>

                        <div style={{ display: 'flex', gap: '1rem', marginTop: '0.5rem' }}>
                            <button
                                onClick={onClose}
                                disabled={saving}
                                style={{
                                    flex: 1,
                                    padding: '0.75rem 1.5rem',
                                    borderRadius: 'var(--radius-sm)',
                                    border: '1px solid hsla(0,0%,100%,0.2)',
                                    backgroundColor: 'transparent',
                                    color: 'white',
                                    cursor: 'pointer',
                                    fontSize: '1rem'
                                }}
                            >
                                Cancel
                            </button>
                            <button
                                onClick={handleSave}
                                disabled={saving}
                                style={{
                                    flex: 1,
                                    padding: '0.75rem 1.5rem',
                                    borderRadius: 'var(--radius-sm)',
                                    border: 'none',
                                    backgroundColor: 'hsl(var(--accent-primary))',
                                    color: 'white',
                                    cursor: 'pointer',
                                    fontSize: '1rem',
                                    display: 'flex',
                                    alignItems: 'center',
                                    justifyContent: 'center',
                                    gap: '0.5rem'
                                }}
                            >
                                <Save size={18} />
                                {saving ? 'Saving...' : 'Save Changes'}
                            </button>
                        </div>
                    </div>
                </motion.div>
            </motion.div>
        </AnimatePresence>
    );
};

export default MetadataEditor;
