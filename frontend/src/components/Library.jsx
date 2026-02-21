import { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Music, Mic2, Play, Edit2 } from 'lucide-react';
import api from '../api';
import { motion } from 'framer-motion';
import MetadataEditor from './MetadataEditor';
import IngestModal from './IngestModal';
import { Plus } from 'lucide-react';

const Library = () => {
    const [songs, setSongs] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [search, setSearch] = useState('');
    const [editingSong, setEditingSong] = useState(null);
    const [isEditorOpen, setIsEditorOpen] = useState(false);
    const [isIngestOpen, setIsIngestOpen] = useState(false);
    const navigate = useNavigate();

    useEffect(() => {
        fetchSongs();
    }, [search]);

    const fetchSongs = async () => {
        try {
            const res = await api.get('/songs', { params: { query: search } });
            setSongs(res.data);
            setError(null);
        } catch (err) {
            console.error("Failed to fetch songs", err);
            setError("Failed to load songs. Check backend.");
        } finally {
            setLoading(false);
        }
    };

    const handleEdit = (e, song) => {
        e.preventDefault();
        e.stopPropagation();
        setEditingSong(song);
        setIsEditorOpen(true);
    };

    const handleSave = (updatedSong) => {
        // Update the song in the local list
        setSongs(prev => prev.map(s =>
            s.song_id === updatedSong.song_id ? updatedSong : s
        ));
    };

    const handleCardClick = (songId) => {
        // Navigate to player - autoplay will be triggered in PlayerV2
        navigate(`/play/${songId}`);
    };

    return (
        <div className="library-container" style={{ padding: '2rem', maxWidth: '1200px', margin: '0 auto' }}>
            <header style={{ marginBottom: '2rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <h1 style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <Mic2 size={40} color="hsl(var(--accent-primary))" />
                    Karaoke Library
                </h1>
                <input
                    type="text"
                    placeholder="Search songs..."
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    className="glass"
                    style={{
                        padding: '0.8rem 1.2rem',
                        borderRadius: 'var(--radius-lg)',
                        border: '1px solid hsla(0,0%,100%,0.1)',
                        color: 'white',
                        width: '300px',
                        fontSize: '1rem',
                        outline: 'none'
                    }}
                />

                <button
                    onClick={() => setIsIngestOpen(true)}
                    className="btn-primary"
                    style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: '0.5rem',
                        padding: '0.8rem 1.5rem'
                    }}
                >
                    <Plus size={20} />
                    Add Song
                </button>
            </header>

            {loading ? (
                <div style={{ textAlign: 'center', padding: '2rem' }}>Loading...</div>
            ) : error ? (
                <div style={{ textAlign: 'center', padding: '2rem', color: 'red' }}>{error}</div>
            ) : (
                <div style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fill, minmax(250px, 1fr))',
                    gap: '1.5rem'
                }}>
                    {songs.map((song) => (
                        <motion.div
                            key={song.song_id}
                            initial={{ opacity: 0, y: 20 }}
                            animate={{ opacity: 1, y: 0 }}
                            transition={{ duration: 0.3 }}
                        >
                            <div
                                className="glass-card"
                                style={{ height: '100%', display: 'flex', flexDirection: 'column', cursor: 'pointer', position: 'relative' }}
                                onClick={() => handleCardClick(song.song_id)}
                            >
                                <button
                                    onClick={(e) => handleEdit(e, song)}
                                    style={{
                                        position: 'absolute',
                                        top: '0.75rem',
                                        right: '0.75rem',
                                        background: 'hsla(0,0%,0%,0.5)',
                                        border: 'none',
                                        borderRadius: 'var(--radius-sm)',
                                        padding: '0.5rem',
                                        cursor: 'pointer',
                                        zIndex: 10,
                                        display: 'flex',
                                        alignItems: 'center',
                                        justifyContent: 'center'
                                    }}
                                    title="Edit metadata"
                                >
                                    <Edit2 size={16} color="white" />
                                </button>
                                <div style={{
                                    aspectRatio: '1',
                                    backgroundColor: 'hsla(0,0%,100%,0.05)',
                                    borderRadius: 'var(--radius-sm)',
                                    marginBottom: '1rem',
                                    display: 'flex',
                                    alignItems: 'center',
                                    justifyContent: 'center'
                                }}>
                                    {song.cover_art_url ? (
                                        <img src={song.cover_art_url} alt={song.title} style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: 'var(--radius-sm)' }} />
                                    ) : (
                                        <Music size={48} color="hsla(var(--text-muted)/0.5)" />
                                    )}
                                </div>
                                <h3 style={{ marginBottom: '0.5rem', fontSize: '1.1rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{song.title}</h3>
                                <p style={{ color: 'hsl(var(--text-secondary))', marginBottom: 'auto' }}>{song.artist}</p>

                                <div style={{ marginTop: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem', color: 'hsl(var(--accent-secondary))', fontSize: '0.9rem' }}>
                                    <Play size={16} fill="currentColor" />
                                    Play
                                </div>
                            </div>
                        </motion.div>
                    ))}
                </div>
            )}

            <MetadataEditor
                song={editingSong}
                isOpen={isEditorOpen}
                onClose={() => setIsEditorOpen(false)}
                onSave={handleSave}
            />

            <IngestModal
                isOpen={isIngestOpen}
                onClose={() => setIsIngestOpen(false)}
                onComplete={() => {
                    fetchSongs();
                }}
            />
        </div>
    );
};

export default Library;
