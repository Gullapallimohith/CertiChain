export function normalizeVerifyPayload(data) {
  if (!data) return null
  return {
    certificateCode: data.certificate_code,
    verificationStatus: data.verification_status,
    verificationLabel: data.verification_label,
    message: data.message,
    verificationMethod: data.verification_method,
    pdfChecked: Boolean(data.pdf_checked),
    uploadedPdfSha256: data.uploaded_pdf_sha256,
    registeredHashSha256: data.registered_hash_sha256,
    maskedStudentName: data.masked_student_name,
    degreeOrCourse: data.degree_or_course,
    certificateTitle: data.certificate_title,
    certificateType: data.certificate_type,
    institutionName: data.institution_name,
    institutionStatus: data.institution_status,
    issueDate: data.issue_date,
    credentialOrigin: data.credential_origin,
    originLabel: data.origin_label,
    legacyStatus: data.legacy_status,
    institutionVerified: Boolean(data.institution_verified),
    originalCertificateNumber: data.original_certificate_number,
    institutionalVerificationStatus: data.institutional_verification_status,
    blockchainRegistrationStatus: data.blockchain_registration_status,
    documentIntegrityStatus: data.document_integrity_status,
    onChainAnchored: Boolean(data.on_chain_anchored),
    blockchainRegisteredAt: data.blockchain_registered_at,
    txHash: data.tx_hash,
    blockNumber: data.block_number,
    networkName: data.network_name,
    chainId: data.chain_id,
    contractAddress: data.contract_address,
    isDevelopmentNetwork: Boolean(data.is_development_network),
    isRevoked: Boolean(data.is_revoked),
    revokedAt: data.revoked_at,
    revocationReasonCategory: data.revocation_reason_category,
    revocationTxHash: data.revocation_tx_hash,
    isSuperseded: Boolean(data.is_superseded),
    supersededByCode: data.superseded_by_code,
    verifiedAt: data.verified_at,
    verificationSteps: Array.isArray(data.verification_steps) ? data.verification_steps : [],
    receiptAttestationToken: data.receipt_attestation_token || null,
  }
}

export function formatUtcTimestamp(value) {
  if (!value) return 'Not available'
  const dt = new Date(value)
  if (Number.isNaN(dt.getTime())) return String(value)
  return `${dt.toISOString().replace('T', ' ').slice(0, 19)} UTC`
}
