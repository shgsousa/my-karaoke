import { useEffect, useRef } from 'react';

const WaveformVisualizer = ({ analyser, color = 'hsl(var(--accent-primary))', height = 60 }) => {
    const canvasRef = useRef(null);
    const animationRef = useRef(null);
    const historyRef = useRef(new Float32Array(300).fill(0)); // 5 seconds @ 60fps = 300 samples

    useEffect(() => {
        const canvas = canvasRef.current;
        if (!canvas || !analyser) return;

        const ctx = canvas.getContext('2d');
        const bufferLength = analyser.frequencyBinCount;
        const dataArray = new Uint8Array(bufferLength);

        const draw = () => {
            animationRef.current = requestAnimationFrame(draw);
            analyser.getByteTimeDomainData(dataArray);

            // Calculate peak for this snapshot
            let max = 0;
            for (let i = 0; i < bufferLength; i++) {
                const amplitude = Math.abs(dataArray[i] - 128) / 128;
                if (amplitude > max) max = amplitude;
            }

            // Update rolling history
            const history = historyRef.current;
            for (let i = 0; i < history.length - 1; i++) {
                history[i] = history[i + 1];
            }
            history[history.length - 1] = max;

            // Render
            ctx.clearRect(0, 0, canvas.width, canvas.height);
            ctx.lineWidth = 1.5;
            ctx.strokeStyle = color;
            ctx.beginPath();

            const step = canvas.width / history.length;
            for (let i = 0; i < history.length; i++) {
                const h = history[i] * canvas.height;
                const x = i * step;
                const y = (canvas.height - h) / 2;

                if (i === 0) {
                    ctx.moveTo(x, y);
                } else {
                    ctx.lineTo(x, y);
                }
            }

            // Mirror it for a "wave" look
            for (let i = history.length - 1; i >= 0; i--) {
                const h = history[i] * canvas.height;
                const x = i * step;
                const y = (canvas.height + h) / 2;
                ctx.lineTo(x, y);
            }

            ctx.closePath();
            ctx.fillStyle = color;
            ctx.globalAlpha = 0.3;
            ctx.fill();
            ctx.globalAlpha = 1.0;
            ctx.stroke();
        };

        draw();

        return () => {
            if (animationRef.current) {
                cancelAnimationFrame(animationRef.current);
            }
        };
    }, [analyser, color]);

    return (
        <canvas
            ref={canvasRef}
            width={300}
            height={height}
            style={{ width: '100%', height: `${height}px`, opacity: 0.8 }}
        />
    );
};

export default WaveformVisualizer;
