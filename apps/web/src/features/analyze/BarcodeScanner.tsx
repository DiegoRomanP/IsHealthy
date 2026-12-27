import { useEffect, useId, useRef, useState } from 'react';
import { Button, Icon } from '../../components/ui';

interface DetectedBarcode {
  rawValue: string;
}

interface BarcodeDetectorLike {
  detect(source: HTMLVideoElement): Promise<DetectedBarcode[]>;
}

interface BarcodeDetectorConstructor {
  new (options?: { formats?: string[] }): BarcodeDetectorLike;
}

function getBarcodeDetector(): BarcodeDetectorConstructor | null {
  if (typeof window === 'undefined') return null;
  const candidate = (window as unknown as { BarcodeDetector?: BarcodeDetectorConstructor })
    .BarcodeDetector;
  return typeof candidate === 'function' ? candidate : null;
}

interface BarcodeScannerProps {
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
}

export default function BarcodeScanner({
  value,
  onChange,
  disabled = false,
}: BarcodeScannerProps): JSX.Element {
  const inputId = useId();
  const hintId = useId();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [scanning, setScanning] = useState(false);
  const [scanError, setScanError] = useState<string | null>(null);
  const supported = getBarcodeDetector() !== null;

  useEffect(() => {
    if (!scanning) return;

    const Detector = getBarcodeDetector();
    if (Detector === null) {
      setScanError('Este navegador no soporta escaneo directo. Ingresa el código manualmente.');
      setScanning(false);
      return;
    }

    let cancelled = false;
    let stream: MediaStream | null = null;
    let frameId = 0;

    async function start(): Promise<void> {
      try {
        if (!navigator.mediaDevices?.getUserMedia) {
          setScanError('No hay acceso a la cámara. Ingresa el código manualmente.');
          setScanning(false);
          return;
        }
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'environment' },
        });
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        const video = videoRef.current;
        if (video !== null) {
          video.srcObject = stream;
          await video.play();
        }
        const detector = new Detector!({
          formats: ['ean_13', 'ean_8', 'upc_a', 'upc_e'],
        });

        const tick = async (): Promise<void> => {
          if (cancelled) return;
          const currentVideo = videoRef.current;
          if (currentVideo !== null && currentVideo.readyState >= 2) {
            try {
              const results = await detector.detect(currentVideo);
              const found = results.find((item) => item.rawValue.trim() !== '');
              if (found !== undefined) {
                onChange(found.rawValue.trim());
                setScanning(false);
                return;
              }
            } catch {
              setScanError('No se pudo leer el código. Intenta ingresarlo manualmente.');
              setScanning(false);
              return;
            }
          }
          frameId = window.requestAnimationFrame(() => {
            void tick();
          });
        };

        void tick();
      } catch {
        if (!cancelled) {
          setScanError('No se pudo abrir la cámara para escanear. Ingresa el código manualmente.');
          setScanning(false);
        }
      }
    }

    void start();

    return () => {
      cancelled = true;
      if (frameId !== 0) window.cancelAnimationFrame(frameId);
      stream?.getTracks().forEach((track) => track.stop());
    };
  }, [scanning, onChange]);

  function handleStartScan(): void {
    setScanError(null);
    if (!supported) {
      setScanError('Tu navegador no soporta BarcodeDetector. Ingresa el EAN-13 o UPC-A manualmente.');
      return;
    }
    setScanning(true);
  }

  return (
    <div className="barcode-scanner">
      <label className="field__label" htmlFor={inputId}>
        Código de barras (opcional)
      </label>
      <div className="barcode-scanner__row">
        <input
          id={inputId}
          type="text"
          inputMode="numeric"
          autoComplete="off"
          className="field__input"
          placeholder="Ej. 7501055300013 (EAN-13 / UPC-A)"
          value={value}
          disabled={disabled}
          aria-describedby={hintId}
          onChange={(event) => onChange(event.target.value)}
        />
        {supported ? (
          <Button
            type="button"
            variant="secondary"
            size="md"
            disabled={disabled}
            onClick={scanning ? () => setScanning(false) : handleStartScan}
          >
            <Icon name="barcode" size={18} />
            {scanning ? 'Detener escáner' : 'Escanear código'}
          </Button>
        ) : null}
        {value !== '' ? (
          <Button
            type="button"
            variant="ghost"
            size="md"
            disabled={disabled}
            onClick={() => onChange('')}
            aria-label="Limpiar código de barras"
          >
            Limpiar
          </Button>
        ) : null}
      </div>
      <p id={hintId} className="muted barcode-scanner__hint">
        {supported
          ? 'Ingresa EAN-13/UPC-A o usa la cámara para leerlo automáticamente.'
          : 'Escaneo automático no disponible en este navegador; usa la entrada manual.'}
      </p>
      {scanError !== null ? (
        <p className="form-error" role="alert">
          {scanError}
        </p>
      ) : null}
      {scanning ? (
        <div className="barcode-scanner__preview">
          <video ref={videoRef} className="barcode-scanner__video" playsInline muted autoPlay />
          <p className="muted">Apunta la cámara al código de barras del envase.</p>
        </div>
      ) : null}
    </div>
  );
}
