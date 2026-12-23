const SAFE_CODE_REGEX = /^[A-Za-z0-9][A-Za-z0-9._-]{1,119}$/

/**
 * Safely parse and validate scanned or pasted QR payloads without allowing
 * external redirects, javascript: URIs, or arbitrary unsafe input.
 */
export function parseCertiChainQrPayload(rawValue) {
  const raw = String(rawValue || '').trim()
  if (!raw) {
    return { valid: false, error: 'Empty QR code payload.' }
  }
  if (raw.length > 512 || /[\r\n\0<>]/.test(raw)) {
    return { valid: false, error: 'Invalid QR code: unsafe or unsupported characters detected.' }
  }

  const lower = raw.toLowerCase()
  if (lower.startsWith('javascript:') || lower.startsWith('data:') || lower.startsWith('vbscript:')) {
    return { valid: false, error: 'Blocked unsafe QR payload scheme.' }
  }

  if (SAFE_CODE_REGEX.test(raw)) {
    if (raw.toUpperCase().startsWith('RCP-')) {
      return { valid: true, kind: 'receipt', code: raw.toUpperCase(), raw }
    }
    return { valid: true, kind: 'certificate', code: raw, raw }
  }

  if (lower.startsWith('http://') || lower.startsWith('https://')) {
    let url
    try {
      url = new URL(raw)
    } catch {
      return { valid: false, error: 'Invalid QR code: malformed URL.' }
    }

    const pathname = url.pathname || ''
    const verifyMatch = pathname.match(/^\/verify\/([^/?#]+)\/?$/i)
    if (verifyMatch) {
      let decoded = ''
      try {
        decoded = decodeURIComponent(verifyMatch[1]).trim()
      } catch {
        return { valid: false, error: 'Invalid QR code: malformed certificate encoding.' }
      }
      if (!SAFE_CODE_REGEX.test(decoded)) {
        return { valid: false, error: 'Invalid QR code: extracted certificate identifier is invalid.' }
      }
      return { valid: true, kind: 'certificate', code: decoded, raw }
    }

    const receiptMatch = pathname.match(/^\/receipts\/([^/?#]+)\/?$/i)
    if (receiptMatch) {
      let decoded = ''
      try {
        decoded = decodeURIComponent(receiptMatch[1]).trim().toUpperCase()
      } catch {
        return { valid: false, error: 'Invalid QR code: malformed receipt encoding.' }
      }
      if (!SAFE_CODE_REGEX.test(decoded)) {
        return { valid: false, error: 'Invalid QR code: extracted receipt identifier is invalid.' }
      }
      return { valid: true, kind: 'receipt', code: decoded, raw }
    }

    return {
      valid: false,
      error:
        'Unsupported QR format: this QR points to an unrelated or external URL. Automatic navigation was blocked for your security.',
    }
  }

  if (raw.startsWith('/verify/') || raw.startsWith('/receipts/')) {
    const cleanPath = raw.split('?')[0].split('#')[0]
    const parts = cleanPath.split('/').filter(Boolean)
    if (parts.length === 2 && SAFE_CODE_REGEX.test(parts[1])) {
      return {
        valid: true,
        kind: parts[0].toLowerCase() === 'receipts' ? 'receipt' : 'certificate',
        code: parts[1],
        raw,
      }
    }
  }

  return {
    valid: false,
    error: 'Unsupported QR code format. Expected a CertiChain verification URL (/verify/ID) or Certificate ID.',
  }
}
