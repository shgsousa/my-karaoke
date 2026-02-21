import { useState, useEffect } from 'react';
import { Upload, X, Loader2, CheckCircle2, AlertCircle } from 'lucide-react';
import api from '../api';
import { motion, AnimatePresence } from 'framer-motion';

const IngestModal = ({ isOpen, onClose, onComplete }) => {
    const [file, setFile] = useState(null);
    const [jobId, setJobId] = useState(null);
    const [status, setStatus] = useState('idle'); // idle, uploading, processing, completed, failed
    const [error, setError] = useState(null);
    const [progress, setProgress] = useState(0);

    useEffect(() => {
        let interval;
        if (status === 'processing' && jobId) {
            interval = setInterval(async () => {
                try {
                    const res = await api.get(`/ingest/status/${jobId}`);
                    if (res.data.status === 'completed') {
                        setStatus('completed');
                        clearInterval(interval);
                        if (onComplete) onComplete();
                    } else if (res.data.status === 'failed') {
                        setStatus('failed');
                        setError(res.data.error || 'Processing failed');
                        clearInterval(interval);
                    }
                } catch (err) {
                    console.error("Failed to poll status", err);
                }
            }, 3000);
        }
        return () => clearInterval(interval);
    }, [status, jobId, onComplete]);

    const handleFileChange = (e) => {
        if (e.target.files && e.target.files[0]) {
            setFile(e.target.files[0]);
            setError(null);
        }
    };

    const handleUpload = async () => {
        if (!file) return;

        setStatus('uploading');
        const formData = new FormData();
        formData.append('file', file);

        try {
            const res = await api.post('/ingest/ingest', formData, {
                headers: { 'Content-Type': 'multipart/form-data' },
                onUploadProgress: (progressEvent) => {
                    const percentCompleted = Math.round((progressEvent.loaded * 100) / progressEvent.total);
                    setProgress(percentCompleted);
                }
            });
            setJobId(res.data.job_id);
            setStatus('processing');
        } catch (err) {
            console.error("Upload failed", err);
            setStatus('failed');
            setError(err.response?.data?.detail || "Upload failed");
        }
    };

    if (!isOpen) return null;

    return (
        <AnimatePresence>
            <div className="modal-overlay flex-center" style={{
                position: 'fixed',
                top: 0,
                left: 0,
                right: 0,
                bottom: 0,
                backgroundColor: 'rgba(0,0,0,0.8)',
                zIndex: 1000,
                backdropFilter: 'blur(8px)'
            }}>
                <motion.div
                    initial={{ opacity: 0, scale: 0.9, y: 20 }}
                    animate={{ opacity: 1, scale: 1, y: 0 }}
                    exit={{ opacity: 0, scale: 0.9, y: 20 }}
                    className="glass-card"
                    style={{
                        width: '100%',
                        maxWidth: '500px',
                        padding: '2rem',
                        position: 'relative',
                        border: '1px solid hsla(0,0%,100%,0.1)'
                    }}
                >
                    <button
                        onClick={onClose}
                        style={{
                            position: 'absolute',
                            top: '1rem',
                            right: '1rem',
                            background: 'none',
                            border: 'none',
                            color: 'hsl(var(--text-muted))',
                            cursor: 'pointer'
                        }}
                    >
                        <X size={24} />
                    </button>

                    <h2 style={{ marginBottom: '1.5rem', display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                        <Upload size={24} color="hsl(var(--accent-primary))" />
                        Add New Song
                    </h2>

                    {status === 'idle' && (
                        <div style={{ textAlign: 'center' }}>
                            <div
                                style={{
                                    border: '2px dashed hsla(0,0%,100%,0.1)',
                                    borderRadius: 'var(--radius-lg)',
                                    padding: '3rem 2rem',
                                    marginBottom: '1.5rem',
                                    cursor: 'pointer',
                                    transition: 'border-color 0.2s'
                                }}
                                onClick={() => document.getElementById('file-upload').click()}
                                onDragOver={(e) => e.preventDefault()}
                                onDrop={(e) => {
                                    e.preventDefault();
                                    if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]);
                                }}
                            >
                                <input
                                    id="file-upload"
                                    type="file"
                                    accept="audio/*"
                                    onChange={handleFileChange}
                                    style={{ display: 'none' }}
                                />
                                <Music size={48} color="hsla(var(--text-muted)/0.3)" style={{ marginBottom: '1rem' }} />
                                <p style={{ color: 'hsl(var(--text-secondary))' }}>
                                    {file ? file.name : "Drag and drop or click to upload audio"}
                                </p>
                            </div>
                            <button
                                className="btn-primary"
                                disabled={!file}
                                onClick={handleUpload}
                                style={{ width: '100%', padding: '1rem' }}
                            >
                                Start Ingestion
                            </button>
                        </div>
                    )}

                    {(status === 'uploading' || status === 'processing') && (
                        <div style={{ textAlign: 'center', padding: '2rem 0' }}>
                            <Loader2 size={48} className="spin" color="hsl(var(--accent-primary))" style={{ marginBottom: '1.5rem' }} />
                            <h3 style={{ marginBottom: '0.5rem' }}>
                                {status === 'uploading' ? `Uploading... ${progress}%` : "Processing Song..."}
                            </h3>
                            <p style={{ color: 'hsl(var(--text-muted))', fontSize: '0.9rem' }}>
                                {status === 'uploading'
                                    ? "Sending file to server"
                                    : "This may take a few minutes (Demucs/WhisperX)"}
                            </p>

                            <div style={{
                                width: '100%',
                                height: '4px',
                                background: 'hsla(0,0%,100%,0.05)',
                                borderRadius: '2px',
                                marginTop: '1.5rem',
                                overflow: 'hidden'
                            }}>
                                <motion.div
                                    animate={{
                                        width: status === 'uploading' ? `${progress}%` : '100%'
                                    }}
                                    transition={{ duration: 0.5 }}
                                    style={{
                                        height: '100%',
                                        background: 'hsl(var(--accent-primary))'
                                    }}
                                />
                            </div>
                        </div>
                    )}

                    {status === 'completed' && (
                        <div style={{ textAlign: 'center', padding: '2rem 0' }}>
                            <CheckCircle2 size={48} color="#10b981" style={{ marginBottom: '1.5rem' }} />
                            <h3 style={{ marginBottom: '0.5rem' }}>Ingestion Complete!</h3>
                            <p style={{ color: 'hsl(var(--text-muted))', marginBottom: '2rem' }}>
                                The song has been added to your library.
                            </p>
                            <button
                                className="btn-primary"
                                onClick={onClose}
                                style={{ width: '100%', padding: '1rem' }}
                            >
                                Done
                            </button>
                        </div>
                    )}

                    {status === 'failed' && (
                        <div style={{ textAlign: 'center', padding: '2rem 0' }}>
                            <AlertCircle size={48} color="#ef4444" style={{ marginBottom: '1.5rem' }} />
                            <h3 style={{ marginBottom: '0.5rem' }}>Processing Failed</h3>
                            <p style={{ color: 'hsl(var(--text-muted))', marginBottom: '2rem' }}>
                                {error || "An unknown error occurred during ingestion."}
                            </p>
                            <button
                                className="btn-primary"
                                onClick={() => setStatus('idle')}
                                style={{ width: '100%', padding: '1rem' }}
                            >
                                Try Again
                            </button>
                        </div>
                    )}
                </motion.div>
            </div>
        </AnimatePresence>
    );
};

// Simple Music icon fallback if not imported
const Music = ({ size, color, style }) => (
    <svg
        xmlns="http://www.w3.org/2000/svg"
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        stroke={color}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        style={style}
    >
        <path d="M9 18V5l12-2v13"></path>
        <circle cx="6" cy="18" r="3"></circle>
        <circle cx="18" cy="16" r="3"></circle>
    </svg>
);

export default IngestModal;
