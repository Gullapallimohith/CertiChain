import { useCallback, useEffect, useRef, useState } from 'react'
import jsQR from 'jsqr'
import {
  Camera,
  CameraOff,
  RefreshCw,
  Flashlight,
  Upload,
  AlertTriangle,
  QrCode,
  ShieldAlert,
} from 'lucide-react'
import { parseCertiChainQrPayload } from '../../utils/qrPayload'

function mapCameraError(err, isSecureCtx) {
  if (!isSecureCtx) {
    return 'Browser camera access is restricted on insecure HTTP network addresses. Use localhost, deploy over HTTPS, or use Upload QR Code Image / Enter Certificate ID.'
  }
  const name = err?.name || ''
  if (name === 'NotAllowedError' || name === 'PermissionDeniedError' || name === 'SecurityError') {
    return 'Camera permission denied. Allow camera access in your browser site settings or use Upload QR Code Image / Enter Certificate ID.'
  }
  if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
    return 'No camera detected on this device. Connect a webcam or use Upload QR Code Image / Enter Certificate ID.'
  }
  if (name === 'NotReadableError' || name === 'TrackStartError') {
    return 'Camera is already in use by another application or browser tab. Close the other app and try again.'
  }
  if (name === 'OverconstrainedError' || name === 'ConstraintNotSatisfiedError') {
    return 'Selected camera could not start with the requested configuration. Choose another camera or try switching front/rear mode.'
  }
  return err?.message || 'Unable to access camera. You can fall back to Upload QR Code Image or Enter Certificate ID.'
}

/**
 * Decodes QR payloads from an uploaded image file via Canvas + jsQR.
 * Retries with quiet-zone white padding so tightly cropped QR PNGs also decode reliably.
 */
export async function decodeQrFromImageFile(file) {
  const dataUrl = await new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(new Error('Failed to read uploaded image file.'))
    reader.readAsDataURL(file)
  })

  const img = await new Promise((resolve, reject) => {
    const el = new Image()
    el.onload = () => resolve(el)
    el.onerror = () => reject(new Error('Unsupported or corrupted image format.'))
    el.src = dataUrl
  })

  const attempts = [
    { scale: 1, pad: 0 },
    { scale: 1, pad: 24 },
    { scale: 2, pad: 32 },
  ]
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) {
    throw new Error('Canvas 2D context is not available in this browser.')
  }

  for (const { scale, pad } of attempts) {
    const w = Math.max(1, Math.round(img.width * scale) + pad * 2)
    const h = Math.max(1, Math.round(img.height * scale) + pad * 2)
    canvas.width = w
    canvas.height = h
    ctx.fillStyle = '#ffffff'
    ctx.fillRect(0, 0, w, h)
    ctx.imageSmoothingEnabled = false
    ctx.drawImage(img, pad, pad, Math.round(img.width * scale), Math.round(img.height * scale))
    const imageData = ctx.getImageData(0, 0, w, h)
    const result = jsQR(imageData.data, w, h, { inversionAttempts: 'attemptBoth' })
    if (result?.data) {
      return result.data
    }
  }
  return null
}

export function QrImageUploadBox({ onQrResolved, onError }) {
  const [decoding, setDecoding] = useState(false)
  const [fileName, setFileName] = useState('')
  const [localError, setLocalError] = useState('')

  const handleFileChange = async (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return

    setLocalError('')
    onError?.('')

    const allowedExt = /\.(png|jpe?g|webp|gif|bmp)$/i
    if (!allowedExt.test(file.name) && !file.type.startsWith('image/')) {
      const msg = 'Unsupported image format. Upload a PNG, JPG, JPEG, or WebP QR code image.'
      setLocalError(msg)
      onError?.(msg)
      return
    }
    if (file.size > 10 * 1024 * 1024) {
      const msg = 'QR image must be 10 MB or smaller.'
      setLocalError(msg)
      onError?.(msg)
      return
    }

    setFileName(file.name)
    setDecoding(true)
    try {
      const rawText = await decodeQrFromImageFile(file)
      if (!rawText) {
        const msg = 'No readable QR code found in the uploaded image. Try a clearer image or Enter Certificate ID.'
        setLocalError(msg)
        onError?.(msg)
        return
      }
      const parsed = parseCertiChainQrPayload(rawText)
      if (!parsed.valid) {
        setLocalError(parsed.error)
        onError?.(parsed.error)
        return
      }
      onQrResolved?.(parsed, 'QR_IMAGE')
    } catch (err) {
      const msg = err?.message || 'Unable to decode QR image.'
      setLocalError(msg)
      onError?.(msg)
    } finally {
      setDecoding(false)
    }
  }

  return (
    <div className="space-y-3">
      <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 px-6 py-8 text-center transition hover:border-indigo-400 hover:bg-indigo-50/30">
        <Upload className="h-8 w-8 text-indigo-600" />
        <span className="mt-2 text-sm font-semibold text-slate-800">
          {decoding ? 'Decoding QR code image...' : fileName || 'Upload QR Code Image (.png, .jpg, .jpeg, .webp)'}
        </span>
        <span className="mt-1 text-xs text-slate-500">
          Decoded locally inside your browser — image never leaves your device. Safe against external URL redirects.
        </span>
        <input
          type="file"
          accept="image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp"
          className="hidden"
          onChange={handleFileChange}
        />
      </label>

      {localError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900"
        >
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
          <span>{localError}</span>
        </div>
      )}
    </div>
  )
}

export default function QrScannerPanel({
  active = true,
  onQrResolved,
  onFallbackToId,
  onFallbackToImage,
}) {
  const videoRef = useRef(null)
  const canvasRef = useRef(null)
  const streamRef = useRef(null)
  const rafRef = useRef(null)
  const scanningLockRef = useRef(false)
  const lastHandledRef = useRef({ raw: '', ts: 0 })

  const [cameraActive, setCameraActive] = useState(false)
  const [starting, setStarting] = useState(false)
  const [cameras, setCameras] = useState([])
  const [selectedDeviceId, setSelectedDeviceId] = useState('')
  const [facingMode, setFacingMode] = useState('environment')
  const [torchSupported, setTorchSupported] = useState(false)
  const [torchEnabled, setTorchEnabled] = useState(false)
  const [scannerError, setScannerError] = useState('')
  const [scanStatusNote, setScanStatusNote] = useState('Click "Start Camera" to scan a CertiChain QR code.')

  const isSecureContext = typeof window !== 'undefined' ? window.isSecureContext : true
  const mediaSupported =
    typeof navigator !== 'undefined' && Boolean(navigator.mediaDevices?.getUserMedia)

  const refreshDevices = useCallback(async () => {
    if (!navigator.mediaDevices?.enumerateDevices) return []
    try {
      const devices = await navigator.mediaDevices.enumerateDevices()
      const videoInputs = devices.filter((d) => d.kind === 'videoinput')
      setCameras(videoInputs)
      return videoInputs
    } catch {
      return []
    }
  }, [])

  const stopCamera = useCallback((note = 'Camera stopped.') => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current)
      rafRef.current = null
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => {
        try {
          track.stop()
        } catch {
          // Ignore track teardown errors
        }
      })
      streamRef.current = null
    }
    if (videoRef.current) {
      try {
        videoRef.current.pause()
        videoRef.current.srcObject = null
      } catch {
        // Ignore cleanup errors
      }
    }
    scanningLockRef.current = false
    setCameraActive(false)
    setStarting(false)
    setTorchSupported(false)
    setTorchEnabled(false)
    setScanStatusNote(note)
  }, [])

  const handleDecodedQr = useCallback(
    (rawText) => {
      const now = Date.now()
      if (lastHandledRef.current.raw === rawText && now - lastHandledRef.current.ts < 3000) {
        return
      }
      lastHandledRef.current = { raw: rawText, ts: now }

      const parsed = parseCertiChainQrPayload(rawText)
      if (!parsed.valid) {
        setScannerError(parsed.error)
        return
      }

      if (scanningLockRef.current) return
      scanningLockRef.current = true
      setScannerError('')
      stopCamera(`QR code detected (${parsed.code}). Camera stopped cleanly.`)
      onQrResolved?.(parsed, 'QR_SCAN')
    },
    [onQrResolved, stopCamera],
  )

  const scanFrameLoop = useCallback(() => {
    const video = videoRef.current
    const canvas = canvasRef.current
    if (!video || !canvas || !streamRef.current) return

    if (video.readyState >= video.HAVE_ENOUGH_DATA && video.videoWidth > 0 && video.videoHeight > 0) {
      const w = video.videoWidth
      const h = video.videoHeight
      if (canvas.width !== w) canvas.width = w
      if (canvas.height !== h) canvas.height = h
      const ctx = canvas.getContext('2d', { willReadFrequently: true })
      if (ctx) {
        ctx.drawImage(video, 0, 0, w, h)
        const imageData = ctx.getImageData(0, 0, w, h)
        const code = jsQR(imageData.data, w, h, { inversionAttempts: 'dontInvert' })
        if (code?.data) {
          handleDecodedQr(code.data)
          return
        }
      }
    }
    rafRef.current = requestAnimationFrame(scanFrameLoop)
  }, [handleDecodedQr])

  const startCamera = useCallback(
    async (overrideDeviceId = null, overrideFacing = null) => {
      stopCamera('Initializing camera...')
      setScannerError('')
      setStarting(true)

      if (!isSecureContext) {
        const msg =
          'Camera access blocked: mobile and modern browsers restrict WebRTC cameras on non-HTTPS LAN IPs. Use localhost, HTTPS, or Upload QR Image.'
        setScannerError(msg)
        setStarting(false)
        setScanStatusNote('Camera blocked by browser security context.')
        return
      }

      if (!mediaSupported) {
        setScannerError('This browser does not support camera access (mediaDevices.getUserMedia unavailable).')
        setStarting(false)
        return
      }

      const targetDevice = overrideDeviceId !== null ? overrideDeviceId : selectedDeviceId
      const targetFacing = overrideFacing !== null ? overrideFacing : facingMode
      const videoConstraint = targetDevice
        ? { deviceId: { exact: targetDevice } }
        : { facingMode: { ideal: targetFacing }, width: { ideal: 1280 }, height: { ideal: 720 } }

      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: videoConstraint,
          audio: false,
        })
        streamRef.current = stream

        const video = videoRef.current
        if (!video) {
          stopCamera()
          return
        }
        video.srcObject = stream
        await video.play()

        const tracks = stream.getVideoTracks()
        const primaryTrack = tracks[0]
        if (primaryTrack) {
          const settings = primaryTrack.getSettings?.() || {}
          if (settings.deviceId) {
            setSelectedDeviceId(settings.deviceId)
          }
          const caps = primaryTrack.getCapabilities?.() || {}
          setTorchSupported(Boolean(caps.torch))
        }

        await refreshDevices()
        scanningLockRef.current = false
        setCameraActive(true)
        setStarting(false)
        setScanStatusNote('Scanning live camera feed... Align CertiChain QR inside the frame.')
        rafRef.current = requestAnimationFrame(scanFrameLoop)
      } catch (err) {
        stopCamera('Camera failed to start.')
        setScannerError(mapCameraError(err, isSecureContext))
        await refreshDevices()
      }
    },
    [facingMode, isSecureContext, mediaSupported, refreshDevices, scanFrameLoop, selectedDeviceId, stopCamera],
  )

  const handleToggleTorch = async () => {
    const track = streamRef.current?.getVideoTracks?.()[0]
    if (!track || !torchSupported) return
    const next = !torchEnabled
    try {
      await track.applyConstraints({ advanced: [{ torch: next }] })
      setTorchEnabled(next)
    } catch {
      setScannerError('Flashlight/torch toggle is not supported on this camera hardware.')
    }
  }

  const handleSwitchCamera = async () => {
    if (cameras.length > 1 && selectedDeviceId) {
      const idx = cameras.findIndex((c) => c.deviceId === selectedDeviceId)
      const nextCam = cameras[(idx + 1) % cameras.length]
      if (nextCam) {
        setSelectedDeviceId(nextCam.deviceId)
        await startCamera(nextCam.deviceId, null)
        return
      }
    }
    const nextFacing = facingMode === 'environment' ? 'user' : 'environment'
    setFacingMode(nextFacing)
    setSelectedDeviceId('')
    await startCamera('', nextFacing)
  }

  const handleSelectCamera = async (e) => {
    const devId = e.target.value
    setSelectedDeviceId(devId)
    if (cameraActive) {
      await startCamera(devId, null)
    }
  }

  useEffect(() => {
    refreshDevices()
    const onPageHide = () => stopCamera('Camera stopped on page navigation.')
    window.addEventListener('pagehide', onPageHide)
    return () => {
      window.removeEventListener('pagehide', onPageHide)
      stopCamera('Scanner closed.')
    }
  }, [refreshDevices, stopCamera])

  useEffect(() => {
    if (!active && cameraActive) {
      stopCamera('Camera paused after switching verification method.')
    }
  }, [active, cameraActive, stopCamera])

  return (
    <div className="space-y-4">
      {!isSecureContext && (
        <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-950">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
          <div>
            <p className="font-semibold">Unsecured HTTP Context Detected</p>
            <p className="mt-0.5">
              Accessing CertiChain from a mobile browser via an unsecured local network IP (e.g.,{' '}
              <code>http://192.168.x.x:5173</code>) prevents camera access. Use <code>localhost</code>, HTTPS, or fall back to{' '}
              <strong>Upload QR Image</strong>.
            </p>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2.5">
        {!cameraActive ? (
          <button
            type="button"
            onClick={() => startCamera()}
            disabled={starting}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:opacity-60"
          >
            <Camera className="h-4 w-4" />
            {starting ? 'Starting Camera...' : 'Start Camera'}
          </button>
        ) : (
          <button
            type="button"
            onClick={() => stopCamera('Camera stopped by user.')}
            className="inline-flex items-center gap-2 rounded-xl bg-rose-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs transition hover:bg-rose-700"
          >
            <CameraOff className="h-4 w-4" />
            Stop Camera
          </button>
        )}

        <button
          type="button"
          onClick={handleSwitchCamera}
          disabled={starting}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Switch Camera ({facingMode === 'environment' ? 'Rear / External' : 'Front'})
        </button>

        {torchSupported && cameraActive && (
          <button
            type="button"
            onClick={handleToggleTorch}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold ${
              torchEnabled
                ? 'border-amber-300 bg-amber-100 text-amber-900'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            <Flashlight className="h-3.5 w-3.5" />
            {torchEnabled ? 'Flashlight On' : 'Flashlight Off'}
          </button>
        )}

        {cameras.length > 0 && (
          <select
            aria-label="Select Camera"
            value={selectedDeviceId}
            onChange={handleSelectCamera}
            className="min-w-0 max-w-xs rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700 outline-none focus:border-indigo-500"
          >
            <option value="">Auto-select Camera</option>
            {cameras.map((cam, idx) => (
              <option key={cam.deviceId || idx} value={cam.deviceId}>
                {cam.label || `Camera ${idx + 1}`}
              </option>
            ))}
          </select>
        )}
      </div>

      {scannerError && (
        <div
          role="alert"
          className="space-y-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900"
        >
          <div className="flex items-start gap-2">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
            <span>{scannerError}</span>
          </div>
          <div className="flex flex-wrap gap-2 pl-6">
            {onFallbackToImage && (
              <button
                type="button"
                onClick={onFallbackToImage}
                className="rounded-lg bg-white px-2.5 py-1 font-semibold text-rose-800 ring-1 ring-rose-300 hover:bg-rose-100"
              >
                Use QR Image Upload
              </button>
            )}
            {onFallbackToId && (
              <button
                type="button"
                onClick={onFallbackToId}
                className="rounded-lg bg-white px-2.5 py-1 font-semibold text-rose-800 ring-1 ring-rose-300 hover:bg-rose-100"
              >
                Enter Certificate ID Manually
              </button>
            )}
          </div>
        </div>
      )}

      <div className="relative overflow-hidden rounded-2xl border border-slate-200 bg-slate-950">
        <video
          ref={videoRef}
          playsInline
          muted
          autoPlay
          className={`aspect-video w-full object-cover ${cameraActive ? 'block' : 'hidden'}`}
        />
        <canvas ref={canvasRef} className="hidden" />

        {cameraActive ? (
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            <div className="relative h-48 w-48 sm:h-56 sm:w-56">
              <span className="absolute top-0 left-0 h-7 w-7 rounded-tl-xl border-t-4 border-l-4 border-emerald-400" />
              <span className="absolute top-0 right-0 h-7 w-7 rounded-tr-xl border-t-4 border-r-4 border-emerald-400" />
              <span className="absolute bottom-0 left-0 h-7 w-7 rounded-bl-xl border-b-4 border-l-4 border-emerald-400" />
              <span className="absolute bottom-0 right-0 h-7 w-7 rounded-br-xl border-b-4 border-r-4 border-emerald-400" />
            </div>
            <span className="mt-3 rounded-full bg-slate-900/80 px-3 py-1 text-[11px] font-medium text-white backdrop-blur-xs">
              Align CertiChain QR code inside the frame
            </span>
          </div>
        ) : (
          <div className="flex flex-col items-center justify-center px-6 py-12 text-center text-slate-300">
            <QrCode className="h-10 w-10 text-indigo-400" />
            <p className="mt-3 text-xs font-medium text-slate-200">{scanStatusNote}</p>
            <p className="mt-1 max-w-md text-[11px] text-slate-400">
              Your camera only turns on when you press Start Camera and shuts off automatically the moment a valid
              CertiChain QR code is recognized.
            </p>
          </div>
        )}
      </div>
    </div>
  )
}
