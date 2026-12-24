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
import { useTranslation } from 'react-i18next'
import { parseCertiChainQrPayload } from '../../utils/qrPayload'

function mapCameraError(err, isSecureCtx, t) {
  if (!isSecureCtx) {
    return t('scanner.errors.browserRestricted')
  }
  const name = err?.name || ''
  if (name === 'NotAllowedError' || name === 'PermissionDeniedError' || name === 'SecurityError') {
    return t('scanner.errors.permissionDenied')
  }
  if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
    return t('scanner.errors.noCamera')
  }
  if (name === 'NotReadableError' || name === 'TrackStartError') {
    return t('scanner.errors.cameraInUse')
  }
  return err?.message || t('scanner.errors.noCamera')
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
  const { t } = useTranslation('verify')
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
      const msg = t('scanner.errors.noQrInImage')
      setLocalError(msg)
      onError?.(msg)
      return
    }
    if (file.size > 10 * 1024 * 1024) {
      const msg = t('scanner.errors.noQrInImage')
      setLocalError(msg)
      onError?.(msg)
      return
    }

    setFileName(file.name)
    setDecoding(true)
    try {
      const rawText = await decodeQrFromImageFile(file)
      if (!rawText) {
        const msg = t('scanner.errors.noQrInImage')
        setLocalError(msg)
        onError?.(msg)
        return
      }
      const parsed = parseCertiChainQrPayload(rawText)
      if (!parsed.valid) {
        const msg = parsed.isExternalUrl
          ? t('scanner.errors.unsupportedQr')
          : parsed.error || t('scanner.errors.invalidQr')
        setLocalError(msg)
        onError?.(msg)
        return
      }
      onQrResolved?.(parsed, 'QR_IMAGE')
    } catch (err) {
      const msg = err?.message || t('scanner.errors.noQrInImage')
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
          {decoding ? '...' : fileName || t('scanner.chooseQrImage')}
        </span>
        <span className="mt-1 text-xs text-slate-500">{t('scanner.qrImageHint')}</span>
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
  const { t } = useTranslation('verify')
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
  const [scanStatusNote, setScanStatusNote] = useState('')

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
        const msg = t('scanner.errors.browserRestricted')
        setScannerError(msg)
        setStarting(false)
        setScanStatusNote(msg)
        return
      }

      if (!mediaSupported) {
        setScannerError(t('scanner.errors.noCamera'))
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
        setScanStatusNote(t('scanner.scanningHint'))
        rafRef.current = requestAnimationFrame(scanFrameLoop)
      } catch (err) {
        stopCamera(t('scanner.cameraStopped'))
        setScannerError(mapCameraError(err, isSecureContext, t))
        await refreshDevices()
      }
    },
    [facingMode, isSecureContext, mediaSupported, refreshDevices, scanFrameLoop, selectedDeviceId, stopCamera, t],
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
          <p>{t('scanner.mobileHttpsNotice')}</p>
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
            {starting ? '...' : t('scanner.startCamera')}
          </button>
        ) : (
          <button
            type="button"
            onClick={() => stopCamera(t('scanner.cameraStopped'))}
            className="inline-flex items-center gap-2 rounded-xl bg-rose-600 px-4 py-2.5 text-xs font-semibold text-white shadow-xs transition hover:bg-rose-700"
          >
            <CameraOff className="h-4 w-4" />
            {t('scanner.stopCamera')}
          </button>
        )}

        <button
          type="button"
          onClick={handleSwitchCamera}
          disabled={starting}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          {t('scanner.switchCamera')}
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
            {torchEnabled ? t('scanner.flashlightOff') : t('scanner.flashlightOn')}
          </button>
        )}

        {cameras.length > 0 && (
          <select
            aria-label={t('scanner.cameraLabel')}
            value={selectedDeviceId}
            onChange={handleSelectCamera}
            className="min-w-0 max-w-xs rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700 outline-none focus:border-indigo-500"
          >
            <option value="">{t('scanner.cameraLabel')}</option>
            {cameras.map((cam, idx) => (
              <option key={cam.deviceId || idx} value={cam.deviceId}>
                {cam.label || `${t('scanner.cameraLabel')} ${idx + 1}`}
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
          <div className="flex flex-wrap gap-2 ps-6">
            {onFallbackToImage && (
              <button
                type="button"
                onClick={onFallbackToImage}
                className="rounded-lg bg-white px-2.5 py-1 font-semibold text-rose-800 ring-1 ring-rose-300 hover:bg-rose-100"
              >
                {t('page.tabs.qrImage')}
              </button>
            )}
            {onFallbackToId && (
              <button
                type="button"
                onClick={onFallbackToId}
                className="rounded-lg bg-white px-2.5 py-1 font-semibold text-rose-800 ring-1 ring-rose-300 hover:bg-rose-100"
              >
                {t('page.tabs.id')}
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
              <span className="absolute top-0 start-0 h-7 w-7 rounded-tl-xl border-t-4 border-l-4 border-emerald-400" />
              <span className="absolute top-0 end-0 h-7 w-7 rounded-tr-xl border-t-4 border-r-4 border-emerald-400" />
              <span className="absolute bottom-0 start-0 h-7 w-7 rounded-bl-xl border-b-4 border-l-4 border-emerald-400" />
              <span className="absolute bottom-0 end-0 h-7 w-7 rounded-br-xl border-b-4 border-r-4 border-emerald-400" />
            </div>
            <span className="mt-3 rounded-full bg-slate-900/80 px-3 py-1 text-[11px] font-medium text-white backdrop-blur-xs">
              {t('scanner.scanningHint')}
            </span>
          </div>
        ) : (
          <div className="flex flex-col items-center justify-center px-6 py-12 text-center text-slate-300">
            <QrCode className="h-10 w-10 text-indigo-400" />
            <p className="mt-3 text-xs font-medium text-slate-200">
              {scanStatusNote || t('scanner.cameraStopped')}
            </p>
            <p className="mt-1 max-w-md text-[11px] text-slate-400">{t('scanner.scanningHint')}</p>
          </div>
        )}
      </div>
    </div>
  )
}
