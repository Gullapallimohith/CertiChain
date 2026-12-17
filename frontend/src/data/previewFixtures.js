/**
 * TEMPORARY PHASE 2 UI PREVIEW FIXTURES
 * ---------------------------------------------------------------------------
 * These records exist solely to render realistic SaaS layouts, tables, charts,
 * and verification state demonstrations during Phase 2 (Frontend UI/UX).
 *
 * IMPORTANT:
 * - They do NOT represent live PostgreSQL records or live blockchain calls.
 * - Placeholder transaction references are intentionally labeled as preview-only
 *   and will be replaced by real FastAPI + PostgreSQL + Hardhat/Ethereum data
 *   in Phases 3–9.
 */

export const PREVIEW_USERS = {
  SUPER_ADMIN: {
    id: 'preview-admin-01',
    fullName: 'Dr. Kavita Rao',
    email: 'admin@certichain.org',
    role: 'SUPER_ADMIN',
    designation: 'Platform Governance Lead',
  },
  INSTITUTION: {
    id: 'preview-inst-01',
    fullName: 'Prof. Rajesh Menon',
    email: 'registrar@mittech.edu',
    role: 'INSTITUTION',
    institutionName: 'Metropolitan Institute of Technology',
    institutionCode: 'MIT',
    institutionStatus: 'APPROVED', // Toggleable in Phase 2 preview to inspect SUSPENDED UX
    walletAddress: '0x7099...79C8 (Preview)',
  },
  STUDENT: {
    id: 'preview-stu-01',
    fullName: 'Ananya Sharma',
    email: 'ananya.sharma@student.mittech.edu',
    role: 'STUDENT',
    registrationNumber: 'MIT-2022-CS-041',
    institutionName: 'Metropolitan Institute of Technology',
  },
  EMPLOYER: {
    id: 'preview-emp-01',
    fullName: 'Vikram Nair',
    email: 'talent.verify@apexsystems.com',
    role: 'EMPLOYER',
    organization: 'Apex Enterprise Systems',
  },
}

export const PREVIEW_ADMIN_STATS = {
  totalInstitutions: 42,
  approvedInstitutions: 29,
  pendingApplications: 7,
  suspendedInstitutions: 3,
  rejectedInstitutions: 3,
  totalCertificatesIssued: 14820,
  totalVerificationRequests: 615,
  totalSuccessfulVerifications: 29410,
}

export const PREVIEW_MONTHLY_ACTIVITY = [
  { month: 'Jul', issued: 1420, verifications: 2890, legacyApproved: 48 },
  { month: 'Aug', issued: 1890, verifications: 3410, legacyApproved: 62 },
  { month: 'Sep', issued: 2340, verifications: 4120, legacyApproved: 79 },
  { month: 'Oct', issued: 2710, verifications: 4890, legacyApproved: 94 },
  { month: 'Nov', issued: 3180, verifications: 5420, legacyApproved: 112 },
  { month: 'Dec', issued: 3280, verifications: 6180, legacyApproved: 128 },
]

export const PREVIEW_INSTITUTIONS = [
  {
    id: 'inst-101',
    name: 'Metropolitan Institute of Technology',
    code: 'MIT',
    registrationNumber: 'EDU-REG-2014-8821',
    type: 'Autonomous Engineering University',
    location: 'Bengaluru, India',
    status: 'APPROVED',
    representativesCount: 3,
    documentsCount: 4,
    certificatesIssued: 4210,
    submittedAt: '2026-10-12',
    walletStatus: 'Bound (Preview)',
  },
  {
    id: 'inst-102',
    name: 'National School of Data Science',
    code: 'NSDS',
    registrationNumber: 'EDU-REG-2021-4410',
    type: 'Postgraduate Institute',
    location: 'Hyderabad, India',
    status: 'UNDER_REVIEW',
    representativesCount: 2,
    documentsCount: 3,
    certificatesIssued: 0,
    submittedAt: '2026-12-09',
    walletStatus: 'Pending Binding',
  },
  {
    id: 'inst-103',
    name: 'Vanguard Polytechnic Academy',
    code: 'VPA',
    registrationNumber: 'EDU-REG-2019-1190',
    type: 'Technical Polytechnic',
    location: 'Pune, India',
    status: 'PENDING',
    representativesCount: 1,
    documentsCount: 2,
    certificatesIssued: 0,
    submittedAt: '2026-12-14',
    walletStatus: 'Not Bound',
  },
  {
    id: 'inst-104',
    name: 'Eastern Horizon Skill Institute',
    code: 'EHSI',
    registrationNumber: 'EDU-REG-2017-9053',
    type: 'Vocational & Training Institute',
    location: 'Chennai, India',
    status: 'SUSPENDED',
    representativesCount: 2,
    documentsCount: 3,
    certificatesIssued: 840,
    submittedAt: '2026-08-03',
    walletStatus: 'Suspended On-Chain (Preview)',
    statusReason: 'Periodic compliance audit pending updated charter renewal.',
  },
]

export const PREVIEW_REVOCATION_REQUESTS = [
  {
    id: 'rev-req-01',
    certificateCode: 'CC-2025-EHSI-9012AF',
    institutionName: 'Eastern Horizon Skill Institute',
    institutionStatus: 'SUSPENDED',
    maskedStudentName: 'R**** K****',
    degreeOrCourse: 'Industrial Automation Diploma',
    reason: 'Duplicate clerical issuance detected during internal registrar reconciliation.',
    requestedAt: '2026-12-13 16:40 UTC',
    requestStatus: 'PENDING_ADMIN_APPROVAL',
  },
  {
    id: 'rev-req-02',
    certificateCode: 'CC-2026-MIT-4410BC',
    institutionName: 'Metropolitan Institute of Technology',
    institutionStatus: 'APPROVED',
    maskedStudentName: 'S**** P****',
    degreeOrCourse: 'B.Tech Computer Science & Engineering',
    reason: 'Disciplinary academic integrity annulment by Academic Senate.',
    requestedAt: '2026-12-10 11:15 UTC',
    requestStatus: 'APPROVED',
  },
]

export const PREVIEW_CERTIFICATES = [
  {
    id: 'cert-001',
    certificateCode: 'CC-2026-MIT-8F3A91',
    studentName: 'Ananya Sharma',
    maskedStudentName: 'A***** S*****',
    registrationNumber: 'MIT-2022-CS-041',
    degreeOrCourse: 'B.Tech Computer Science and Engineering',
    department: 'Computer Science & Engineering',
    certificateType: 'DEGREE',
    credentialOrigin: 'BLOCKCHAIN_ISSUED',
    institutionName: 'Metropolitan Institute of Technology',
    institutionStatus: 'APPROVED',
    graduationYear: 2026,
    issueDate: '2026-06-15',
    status: 'ISSUED',
    verificationStatus: 'VERIFIED',
    documentHashPreview: 'e3b0c44298fc1c149afbf4c8996fb924... (Phase 2 Preview)',
  },
  {
    id: 'cert-002',
    certificateCode: 'CC-2024-MIT-LEGACY-19C2',
    studentName: 'Ananya Sharma',
    maskedStudentName: 'A***** S*****',
    registrationNumber: 'MIT-2022-CS-041',
    degreeOrCourse: 'Cloud Architecture Summer Internship',
    department: 'Computer Science & Engineering',
    certificateType: 'INTERNSHIP',
    credentialOrigin: 'LEGACY_INSTITUTION_VERIFIED',
    institutionName: 'Metropolitan Institute of Technology',
    institutionStatus: 'APPROVED',
    graduationYear: 2024,
    issueDate: '2024-08-20',
    status: 'ISSUED',
    verificationStatus: 'VERIFIED',
    documentHashPreview: '9f86d081884c7d659a2feaa0c55ad015... (Phase 2 Preview)',
  },
  {
    id: 'cert-003',
    certificateCode: 'CC-2025-EHSI-3041DE',
    studentName: 'Rohan Kulkarni',
    maskedStudentName: 'R**** K*******',
    registrationNumber: 'EHSI-2023-EE-118',
    degreeOrCourse: 'Certified Embedded Systems Specialist',
    department: 'Electronics & Embedded Systems',
    certificateType: 'TRAINING',
    credentialOrigin: 'BLOCKCHAIN_ISSUED',
    institutionName: 'Eastern Horizon Skill Institute',
    institutionStatus: 'SUSPENDED',
    graduationYear: 2025,
    issueDate: '2025-05-10',
    status: 'ISSUED',
    verificationStatus: 'VERIFIED',
    documentHashPreview: '4b227777d4dd1fc61c6f884f48641d02... (Phase 2 Preview)',
  },
  {
    id: 'cert-004',
    certificateCode: 'CC-2025-MIT-7721FA',
    studentName: 'Siddharth Patel',
    maskedStudentName: 'S******** P****',
    registrationNumber: 'MIT-2021-IT-019',
    degreeOrCourse: 'B.Tech Information Technology',
    department: 'Information Technology',
    certificateType: 'DEGREE',
    credentialOrigin: 'BLOCKCHAIN_ISSUED',
    institutionName: 'Metropolitan Institute of Technology',
    institutionStatus: 'APPROVED',
    graduationYear: 2025,
    issueDate: '2025-06-18',
    status: 'REVOKED',
    verificationStatus: 'REVOKED',
    revocationReason: 'Academic Senate annulment order #AS-2026-09.',
    documentHashPreview: 'ef2d127de37b942baad06145e54b0c61... (Phase 2 Preview)',
  },
]

export const PREVIEW_LEGACY_REQUESTS = [
  {
    id: 'leg-01',
    requestCode: 'REQ-LEG-2026-0084',
    studentName: 'Ananya Sharma',
    registrationNumber: 'MIT-2022-CS-041',
    institutionName: 'Metropolitan Institute of Technology',
    degreeOrCourse: 'Full-Stack Web Engineering Bootcamp',
    certificateType: 'COURSE_COMPLETION',
    graduationYear: 2023,
    submittedAt: '2026-12-11',
    status: 'UNDER_REVIEW',
    extractedNote: 'Assistive PDF text match: "Metropolitan Institute", "2023" (manual review required).',
  },
  {
    id: 'leg-02',
    requestCode: 'REQ-LEG-2026-0071',
    studentName: 'Ananya Sharma',
    registrationNumber: 'MIT-2022-CS-041',
    institutionName: 'Metropolitan Institute of Technology',
    degreeOrCourse: 'Cloud Architecture Summer Internship',
    certificateType: 'INTERNSHIP',
    graduationYear: 2024,
    submittedAt: '2026-11-28',
    status: 'APPROVED',
    extractedNote: 'Approved by Registrar; recorded as Institution-Verified Legacy Credential.',
  },
]

export const PREVIEW_STUDENTS = [
  {
    id: 'stu-01',
    registrationNumber: 'MIT-2022-CS-041',
    fullName: 'Ananya Sharma',
    email: 'ananya.sharma@student.mittech.edu',
    department: 'Computer Science & Engineering',
    program: 'B.Tech CSE',
    graduationYear: 2026,
    certificatesCount: 2,
  },
  {
    id: 'stu-02',
    registrationNumber: 'MIT-2022-CS-089',
    fullName: 'Arjun Deshmukh',
    email: 'arjun.d@student.mittech.edu',
    department: 'Computer Science & Engineering',
    program: 'B.Tech CSE',
    graduationYear: 2026,
    certificatesCount: 1,
  },
  {
    id: 'stu-03',
    registrationNumber: 'MIT-2023-AI-014',
    fullName: 'Meera Iyer',
    email: 'meera.iyer@student.mittech.edu',
    department: 'Artificial Intelligence & Data Science',
    program: 'B.Tech AI & DS',
    graduationYear: 2027,
    certificatesCount: 1,
  },
]

export const PREVIEW_EMPLOYER_HISTORY = [
  {
    id: 'vh-01',
    certificateCode: 'CC-2026-MIT-8F3A91',
    maskedStudentName: 'A***** S*****',
    institutionName: 'Metropolitan Institute of Technology',
    method: 'QR_SCAN',
    resultStatus: 'VERIFIED',
    checkedAt: '2026-12-16 09:42 UTC',
  },
  {
    id: 'vh-02',
    certificateCode: 'CC-2025-MIT-7721FA',
    maskedStudentName: 'S******** P****',
    institutionName: 'Metropolitan Institute of Technology',
    method: 'ID_LOOKUP',
    resultStatus: 'REVOKED',
    checkedAt: '2026-12-15 17:10 UTC',
  },
  {
    id: 'vh-03',
    certificateCode: 'CC-2021-UNKNOWN-990',
    maskedStudentName: 'Not Disclosed',
    institutionName: 'Unregistered / Not on CertiChain',
    method: 'PDF_UPLOAD',
    resultStatus: 'UNREGISTERED',
    checkedAt: '2026-12-14 14:22 UTC',
  },
]

export const PREVIEW_AUDIT_LOGS = [
  {
    id: 'aud-01',
    timestamp: '2026-12-16 10:05 UTC',
    actor: 'Dr. Kavita Rao (SUPER_ADMIN)',
    action: 'INSTITUTION_SUSPENDED',
    target: 'Eastern Horizon Skill Institute (EHSI)',
    note: 'Compliance audit hold — issuance disabled; legacy revocation requests retained.',
  },
  {
    id: 'aud-02',
    timestamp: '2026-12-15 14:28 UTC',
    actor: 'Prof. Rajesh Menon (INSTITUTION)',
    action: 'LEGACY_REQUEST_APPROVED',
    target: 'REQ-LEG-2026-0071',
    note: 'Verified against 2024 registrar archive.',
  },
  {
    id: 'aud-03',
    timestamp: '2026-12-14 09:12 UTC',
    actor: 'Prof. Rajesh Menon (INSTITUTION)',
    action: 'CERTIFICATE_ISSUED',
    target: 'CC-2026-MIT-8F3A91',
    note: 'Phase 2 UI preview entry.',
  },
]

export const VERIFICATION_STATUS_META = {
  VERIFIED: {
    label: 'VERIFIED',
    title: 'Authentic & Unaltered Certificate',
    description:
      'Certificate exists in CertiChain and its SHA-256 document fingerprint matches the immutable record.',
    tone: 'emerald',
  },
  TAMPERED: {
    label: 'TAMPERED',
    title: 'Document Hash Mismatch Detected',
    description:
      'The certificate ID exists, but the uploaded PDF SHA-256 hash does not match the registered record.',
    tone: 'rose',
  },
  INVALID: {
    label: 'INVALID',
    title: 'Invalid Certificate Format or Record',
    description: 'The provided identifier or document could not be matched to a valid credential.',
    tone: 'rose',
  },
  REVOKED: {
    label: 'REVOKED',
    title: 'Certificate Revoked by Issuing Authority',
    description:
      'This credential was previously issued but has been formally revoked. It must not be treated as valid.',
    tone: 'red',
  },
  PENDING: {
    label: 'PENDING',
    title: 'Institutional Verification Pending',
    description:
      'This legacy credential verification request is awaiting review by the issuing institution.',
    tone: 'amber',
  },
  UNREGISTERED: {
    label: 'UNREGISTERED',
    title: 'Not Registered on CertiChain',
    description:
      'No matching record was found on CertiChain. Unregistered does NOT automatically mean a certificate is fake — it may predate the institution joining CertiChain.',
    tone: 'slate',
  },
}
