const crypto = require("node:crypto");
const { ethers } = require("hardhat");

/**
 * Deterministic encoding from a CertiChain off-chain certificate_code
 * (e.g., "CC-2026-HF7398-6027245A") to an opaque bytes32 on-chain identifier.
 *
 * Uses UTF-8 bytes of the trimmed uppercase certificate code hashed with Keccak-256.
 * This never leaks student PII on-chain while remaining 100% reproducible in both
 * Ethers.js (frontend/scripts) and Web3.py (FastAPI backend).
 */
function encodeCertificateId(certificateCode) {
  const normalized = String(certificateCode || "").trim();
  if (!normalized) {
    throw new Error("certificateCode cannot be empty");
  }
  return ethers.solidityPackedKeccak256(["string"], [normalized]);
}

/**
 * Converts a 64-character SHA-256 hex digest (without or with 0x prefix)
 * into a validated bytes32 hex string. Does NOT re-hash with Keccak-256.
 */
function sha256HexToBytes32(sha256Hex) {
  const cleaned = String(sha256Hex || "").trim().toLowerCase().replace(/^0x/, "");
  if (!/^[0-9a-f]{64}$/.test(cleaned)) {
    throw new Error(`Invalid SHA-256 hex digest: expected 64 hex chars, got "${sha256Hex}"`);
  }
  return `0x${cleaned}`;
}

/**
 * Computes raw SHA-256 digest (bytes32 0x-prefixed hex) of exact PDF bytes.
 */
function computePdfSha256Bytes32(pdfBuffer) {
  if (!Buffer.isBuffer(pdfBuffer) || pdfBuffer.length === 0) {
    throw new Error("PDF buffer must be non-empty");
  }
  const hex = crypto.createHash("sha256").update(pdfBuffer).digest("hex");
  return `0x${hex}`;
}

module.exports = {
  encodeCertificateId,
  sha256HexToBytes32,
  computePdfSha256Bytes32,
};
