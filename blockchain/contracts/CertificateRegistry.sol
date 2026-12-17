// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControlDefaultAdminRules} from "@openzeppelin/contracts/access/extensions/AccessControlDefaultAdminRules.sol";

/**
 * @title CertificateRegistry
 * @notice Minimal, privacy-preserving on-chain credential registry for CertiChain.
 * @dev Stores only opaque certificate identifiers (keccak256 of off-chain certificate_code),
 *      exact PDF SHA-256 hashes (bytes32), issuer wallet addresses, timestamps, and revocation state.
 *      No student PII or document payloads are ever stored on-chain.
 *
 *      Trust Model:
 *      - Single DEFAULT_ADMIN_ROLE holder protected by 2-step time-delayed transfer (AccessControlDefaultAdminRules).
 *      - Platform admin authorizes, suspends, and reactivates verified institution wallets, and retains
 *        emergency revocation authority (including acting on admin-approved revocation requests from suspended institutions).
 *      - Only ACTIVE authorized institution wallets can register new certificates or directly revoke their own certificates.
 *      - Suspending an institution blocks future issuance and direct revocation, without invalidating previously issued credentials.
 */
contract CertificateRegistry is AccessControlDefaultAdminRules {
    bytes32 public constant INSTITUTION_ROLE = keccak256("INSTITUTION_ROLE");
    uint48 public constant MAX_ADMIN_TRANSFER_DELAY = 30 days;

    enum InstitutionAuthStatus {
        NONE,
        ACTIVE,
        SUSPENDED
    }

    enum CertificateState {
        UNREGISTERED,
        REGISTERED,
        REVOKED
    }

    struct InstitutionRecord {
        InstitutionAuthStatus status;
        uint64 authorizedAt;
        uint64 updatedAt;
        address lastUpdatedBy;
    }

    struct CertificateRecord {
        bytes32 certificateId;
        bytes32 documentHash;
        address issuer;
        uint64 issuedAt;
        CertificateState state;
        uint64 revokedAt;
        uint8 revocationReasonCode;
    }

    mapping(address => InstitutionRecord) private _institutions;
    mapping(bytes32 => CertificateRecord) private _certificates;
    mapping(bytes32 => bool) private _usedDocumentHashes;

    // -------------------------------------------------------------------------
    // Events (indexed for efficient off-chain monitoring; zero PII)
    // -------------------------------------------------------------------------

    event InstitutionAuthorized(address indexed institution, address indexed admin, uint256 timestamp);
    event InstitutionSuspended(address indexed institution, address indexed admin, uint256 timestamp);
    event InstitutionReactivated(address indexed institution, address indexed admin, uint256 timestamp);

    event CertificateRegistered(
        bytes32 indexed certificateId,
        bytes32 indexed documentHash,
        address indexed issuer,
        uint256 timestamp
    );

    event CertificateRevoked(
        bytes32 indexed certificateId,
        address indexed revokedBy,
        uint8 reasonCode,
        uint256 timestamp
    );

    event EmergencyCertificateRevoked(
        bytes32 indexed certificateId,
        address indexed admin,
        address indexed issuer,
        uint8 reasonCode,
        uint256 timestamp
    );

    // -------------------------------------------------------------------------
    // Custom Errors
    // -------------------------------------------------------------------------

    error InvalidAdminConfiguration();
    error ZeroAddressNotAllowed();
    error UseInstitutionLifecycleFunctions();
    error UnauthorizedInstitution(address caller);
    error InstitutionIsSuspended(address institution);
    error InvalidInstitutionState(address institution, InstitutionAuthStatus currentStatus);
    error EmptyCertificateId();
    error EmptyDocumentHash();
    error CertificateAlreadyExists(bytes32 certificateId);
    error DuplicateDocumentHash(bytes32 documentHash);
    error CertificateNotFound(bytes32 certificateId);
    error CertificateAlreadyRevoked(bytes32 certificateId);
    error NotCertificateIssuer(address caller, address actualIssuer);
    error SuspendedInstitutionCannotDirectlyRevoke(address institution);
    error InvalidRevocationReasonCode();

    constructor(
        address initialAdmin,
        uint48 initialTransferDelay
    ) AccessControlDefaultAdminRules(initialTransferDelay, initialAdmin) {
        if (initialTransferDelay > MAX_ADMIN_TRANSFER_DELAY) {
            revert InvalidAdminConfiguration();
        }
    }

    // -------------------------------------------------------------------------
    // Institutional Trust Lifecycle (Super Admin Governance Wallet Only)
    // -------------------------------------------------------------------------

    /**
     * @notice Grants on-chain issuing authority to a verified educational institution wallet.
     */
    function authorizeInstitution(address institution) external onlyRole(DEFAULT_ADMIN_ROLE) {
        if (institution == address(0)) revert ZeroAddressNotAllowed();

        InstitutionRecord storage record = _institutions[institution];
        if (record.status != InstitutionAuthStatus.NONE) {
            revert InvalidInstitutionState(institution, record.status);
        }

        uint64 nowTs = uint64(block.timestamp);
        record.status = InstitutionAuthStatus.ACTIVE;
        record.authorizedAt = nowTs;
        record.updatedAt = nowTs;
        record.lastUpdatedBy = _msgSender();

        _grantRole(INSTITUTION_ROLE, institution);
        emit InstitutionAuthorized(institution, _msgSender(), block.timestamp);
    }

    /**
     * @notice Suspends an active institution wallet, halting new issuance and direct revocation.
     * @dev Previously registered certificates issued by this institution remain valid unless explicitly revoked.
     */
    function suspendInstitution(address institution) external onlyRole(DEFAULT_ADMIN_ROLE) {
        if (institution == address(0)) revert ZeroAddressNotAllowed();

        InstitutionRecord storage record = _institutions[institution];
        if (record.status != InstitutionAuthStatus.ACTIVE) {
            revert InvalidInstitutionState(institution, record.status);
        }

        record.status = InstitutionAuthStatus.SUSPENDED;
        record.updatedAt = uint64(block.timestamp);
        record.lastUpdatedBy = _msgSender();

        _revokeRole(INSTITUTION_ROLE, institution);
        emit InstitutionSuspended(institution, _msgSender(), block.timestamp);
    }

    /**
     * @notice Reactivates a previously suspended institution wallet, restoring issuance permissions.
     */
    function reactivateInstitution(address institution) external onlyRole(DEFAULT_ADMIN_ROLE) {
        if (institution == address(0)) revert ZeroAddressNotAllowed();

        InstitutionRecord storage record = _institutions[institution];
        if (record.status != InstitutionAuthStatus.SUSPENDED) {
            revert InvalidInstitutionState(institution, record.status);
        }

        record.status = InstitutionAuthStatus.ACTIVE;
        record.updatedAt = uint64(block.timestamp);
        record.lastUpdatedBy = _msgSender();

        _grantRole(INSTITUTION_ROLE, institution);
        emit InstitutionReactivated(institution, _msgSender(), block.timestamp);
    }

    /**
     * @notice Returns true only if the institution wallet is currently active and authorized.
     */
    function isInstitutionAuthorized(address institution) external view returns (bool) {
        return
            _institutions[institution].status == InstitutionAuthStatus.ACTIVE &&
            hasRole(INSTITUTION_ROLE, institution);
    }

    /**
     * @notice Returns the complete on-chain authorization record for an institution wallet.
     */
    function getInstitutionRecord(address institution) external view returns (InstitutionRecord memory) {
        return _institutions[institution];
    }

    // -------------------------------------------------------------------------
    // Certificate Registration & Revocation
    // -------------------------------------------------------------------------

    /**
     * @notice Registers a certificate's opaque identifier and final-PDF SHA-256 hash on-chain.
     * @param certificateId Deterministic bytes32 key = keccak256(abi.encodePacked(certificateCode))
     * @param documentHash Raw 32-byte SHA-256 digest of the finalized certificate PDF bytes
     */
    function registerCertificate(bytes32 certificateId, bytes32 documentHash) external {
        address caller = _msgSender();
        InstitutionRecord storage inst = _institutions[caller];
        if (inst.status == InstitutionAuthStatus.SUSPENDED) {
            revert InstitutionIsSuspended(caller);
        }
        if (inst.status != InstitutionAuthStatus.ACTIVE || !hasRole(INSTITUTION_ROLE, caller)) {
            revert UnauthorizedInstitution(caller);
        }

        if (certificateId == bytes32(0)) revert EmptyCertificateId();
        if (documentHash == bytes32(0)) revert EmptyDocumentHash();
        if (_certificates[certificateId].state != CertificateState.UNREGISTERED) {
            revert CertificateAlreadyExists(certificateId);
        }
        if (_usedDocumentHashes[documentHash]) {
            revert DuplicateDocumentHash(documentHash);
        }

        uint64 nowTs = uint64(block.timestamp);
        _certificates[certificateId] = CertificateRecord({
            certificateId: certificateId,
            documentHash: documentHash,
            issuer: caller,
            issuedAt: nowTs,
            state: CertificateState.REGISTERED,
            revokedAt: 0,
            revocationReasonCode: 0
        });
        _usedDocumentHashes[documentHash] = true;

        emit CertificateRegistered(certificateId, documentHash, caller, block.timestamp);
    }

    /**
     * @notice Irreversibly revokes a certificate directly by its original active issuing institution.
     * @dev Suspended institutions cannot call this function directly and must route revocations through
     *      the Super Admin review workflow (emergencyRevokeCertificate).
     * @param certificateId On-chain opaque certificate identifier
     * @param reasonCode Non-zero numerical reason code (detailed reason stays off-chain in PostgreSQL)
     */
    function revokeCertificate(bytes32 certificateId, uint8 reasonCode) external {
        if (certificateId == bytes32(0)) revert EmptyCertificateId();
        if (reasonCode == 0) revert InvalidRevocationReasonCode();

        CertificateRecord storage record = _certificates[certificateId];
        if (record.state == CertificateState.UNREGISTERED) revert CertificateNotFound(certificateId);
        if (record.state == CertificateState.REVOKED) revert CertificateAlreadyRevoked(certificateId);

        address caller = _msgSender();
        if (caller != record.issuer) {
            revert NotCertificateIssuer(caller, record.issuer);
        }

        InstitutionRecord storage inst = _institutions[caller];
        if (inst.status == InstitutionAuthStatus.SUSPENDED) {
            revert SuspendedInstitutionCannotDirectlyRevoke(caller);
        }
        if (inst.status != InstitutionAuthStatus.ACTIVE || !hasRole(INSTITUTION_ROLE, caller)) {
            revert UnauthorizedInstitution(caller);
        }

        record.state = CertificateState.REVOKED;
        record.revokedAt = uint64(block.timestamp);
        record.revocationReasonCode = reasonCode;

        emit CertificateRevoked(certificateId, caller, reasonCode, block.timestamp);
    }

    /**
     * @notice Emergency or admin-approved certificate revocation executed by the platform Super Admin.
     * @dev Enables revocation even when the original institution is suspended or compromised.
     */
    function emergencyRevokeCertificate(
        bytes32 certificateId,
        uint8 reasonCode
    ) external onlyRole(DEFAULT_ADMIN_ROLE) {
        if (certificateId == bytes32(0)) revert EmptyCertificateId();
        if (reasonCode == 0) revert InvalidRevocationReasonCode();

        CertificateRecord storage record = _certificates[certificateId];
        if (record.state == CertificateState.UNREGISTERED) revert CertificateNotFound(certificateId);
        if (record.state == CertificateState.REVOKED) revert CertificateAlreadyRevoked(certificateId);

        record.state = CertificateState.REVOKED;
        record.revokedAt = uint64(block.timestamp);
        record.revocationReasonCode = reasonCode;

        emit EmergencyCertificateRevoked(certificateId, _msgSender(), record.issuer, reasonCode, block.timestamp);
        emit CertificateRevoked(certificateId, _msgSender(), reasonCode, block.timestamp);
    }

    // -------------------------------------------------------------------------
    // Public Read-Only Verification Views (Zero Gas for Eth Calls)
    // -------------------------------------------------------------------------

    function certificateExists(bytes32 certificateId) external view returns (bool) {
        return _certificates[certificateId].state != CertificateState.UNREGISTERED;
    }

    function getCertificate(bytes32 certificateId) external view returns (CertificateRecord memory) {
        return _certificates[certificateId];
    }

    function getCertificateStatus(
        bytes32 certificateId
    )
        external
        view
        returns (
            CertificateState state,
            address issuer,
            uint64 issuedAt,
            uint64 revokedAt,
            uint8 revocationReasonCode,
            bool issuerCurrentlyAuthorized
        )
    {
        CertificateRecord storage record = _certificates[certificateId];
        bool auth = record.issuer != address(0) &&
            _institutions[record.issuer].status == InstitutionAuthStatus.ACTIVE &&
            hasRole(INSTITUTION_ROLE, record.issuer);
        return (
            record.state,
            record.issuer,
            record.issuedAt,
            record.revokedAt,
            record.revocationReasonCode,
            auth
        );
    }

    /**
     * @notice Compares a candidate SHA-256 PDF hash against the immutable on-chain record.
     * @dev Distinguishes VERIFIED, TAMPERED, REVOKED, and UNREGISTERED cleanly.
     *      Institution suspension alone does not revoke or invalidate previously registered credentials.
     */
    function verifyCertificate(
        bytes32 certificateId,
        bytes32 documentHash
    )
        external
        view
        returns (
            bool exists,
            bool hashMatches,
            bool isRevoked,
            string memory verificationStatus,
            address issuer,
            uint64 issuedAt,
            uint64 revokedAt,
            uint8 revocationReasonCode,
            bool issuerCurrentlyAuthorized
        )
    {
        CertificateRecord storage record = _certificates[certificateId];
        if (record.state == CertificateState.UNREGISTERED) {
            return (false, false, false, "UNREGISTERED", address(0), 0, 0, 0, false);
        }

        bool matches = (documentHash != bytes32(0) && record.documentHash == documentHash);
        bool auth = _institutions[record.issuer].status == InstitutionAuthStatus.ACTIVE &&
            hasRole(INSTITUTION_ROLE, record.issuer);

        if (record.state == CertificateState.REVOKED) {
            return (
                true,
                matches,
                true,
                "REVOKED",
                record.issuer,
                record.issuedAt,
                record.revokedAt,
                record.revocationReasonCode,
                auth
            );
        }

        if (!matches) {
            return (true, false, false, "TAMPERED", record.issuer, record.issuedAt, 0, 0, auth);
        }

        return (true, true, false, "VERIFIED", record.issuer, record.issuedAt, 0, 0, auth);
    }

    // -------------------------------------------------------------------------
    // Role Integrity Guards
    // -------------------------------------------------------------------------

    /**
     * @dev Forces institution wallet permissions exclusively through lifecycle functions so
     *      InstitutionRecord state and INSTITUTION_ROLE can never diverge.
     */
    function grantRole(
        bytes32 role,
        address account
    ) public virtual override(AccessControlDefaultAdminRules) {
        if (role == INSTITUTION_ROLE) revert UseInstitutionLifecycleFunctions();
        super.grantRole(role, account);
    }

    function revokeRole(
        bytes32 role,
        address account
    ) public virtual override(AccessControlDefaultAdminRules) {
        if (role == INSTITUTION_ROLE) revert UseInstitutionLifecycleFunctions();
        super.revokeRole(role, account);
    }

    function renounceRole(
        bytes32 role,
        address callerConfirmation
    ) public virtual override(AccessControlDefaultAdminRules) {
        if (role == INSTITUTION_ROLE) revert UseInstitutionLifecycleFunctions();
        super.renounceRole(role, callerConfirmation);
    }
}
