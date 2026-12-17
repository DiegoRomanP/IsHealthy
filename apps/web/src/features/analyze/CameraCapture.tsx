import { useEffect, useRef, useState } from 'react';

interface CameraCaptureProps {
  onCapture: (blob: Blob) => void;
  onClose: () => void;
}

/**
 * Modal de cámara: getUserMedia con facingMode 'environment' (cámara trasera en
 * móvil; webcam en desktop). Captura frame → Blob WebP y llama onCapture.
 */
export default function CameraCapture({ onCapture, onClose }: CameraCaptureProps): JSX.Element {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let stream: MediaStream | null = null;
    navigator.mediaDevices
      ?.getUserMedia({ video: { facingMode: 'environment' } })
      .then((mediaStream) => {
        if (cancelled) {
          mediaStream.getTracks().forEach((track) => track.stop());
          return;
        }
        stream = mediaStream;
        const video = videoRef.current;
        if (video !== null) {
          video.srcObject = mediaStream;
          void video.play();
        }
      })
      .catch(() => {
        if (!cancelled) {
          setError('No se pudo acceder a la cámara. Usa "Subir foto".');
        }
      });
    return () => {
      cancelled = true;
      stream?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  function handleCapture(): void {
    const video = videoRef.current;
    if (video === null || video.videoWidth === 0) return;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext('2d');
    if (context === null) return;
    context.drawImage(video, 0, 0);
    canvas.toBlob(
      (blob) => {
        if (blob !== null) onCapture(blob);
      },
      'image/webp',
      0.9,
    );
  }

  return (
    <div className="camera-modal" role="dialog" aria-modal="true" aria-label="Capturar foto">
      <div className="camera-modal__panel">
        <video ref={videoRef} className="camera-modal__video" playsInline muted autoPlay />
        {error !== null ? (
          <p className="form-error" role="alert">
            {error}
          </p>
        ) : null}
        <div className="camera-modal__actions">
          <button type="button" className="btn btn--secondary" onClick={onClose}>
            Cancelar
          </button>
          <button type="button" className="btn btn--primary" onClick={handleCapture} disabled={error !== null}>
            📸 Capturar
          </button>
        </div>
      </div>
    </div>
  );
}
