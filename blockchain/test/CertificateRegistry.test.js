const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const { expect } = require("chai");
const { ethers } = require("hardhat");
const { anyValue } = require("@nomicfoundation/hardhat-chai-matchers/withArgs");
const { time } = require("@nomicfoundation/hardhat-network-helpers");

function encodeCertificateId(certificateCode) {
  return ethers.solidityPackedKeccak256(["string"], [certificateCode.trim()]);
}

function sha256Bytes32(data) {
  return "0x" + crypto.createHash("sha256").update(data).digest("hex");
}

describe("CertificateRegistry", function () {
  const TRANSFER_DELAY = 3600; // 1 hour

  async function deployFixture() {
    const [admin, instA, instB, attacker, newAdmin] = await ethers.getSigners();
    const Factory = await ethers.getContractFactory("CertificateRegistry");
    const registry = await Factory.deploy(admin.address, TRANSFER_DELAY);
    await registry.waitForDeployment();

    const INSTITUTION_ROLE = await registry.INSTITUTION_ROLE();
    const DEFAULT_ADMIN_ROLE = await registry.DEFAULT_ADMIN_ROLE();

    return {
      registry,
      Factory,
      admin,
      instA,
      instB,
      attacker,
      newAdmin,
      INSTITUTION_ROLE,
      DEFAULT_ADMIN_ROLE,
    };
  }

  // ---------------------------------------------------------------------------
  // 1-4. Deployment Tests
  // ---------------------------------------------------------------------------
  describe("Deployment & Admin Configuration", function () {
    it("1. Deploys successfully and exports valid address & receipt", async function () {
      const { registry } = await deployFixture();
      expect(await registry.getAddress()).to.be.properAddress;
      const receipt = await registry.deploymentTransaction().wait();
      expect(receipt.status).to.equal(1);
    });

    it("2. Assigns the initial DEFAULT_ADMIN_ROLE and defaultAdminDelay correctly", async function () {
      const { registry, admin, DEFAULT_ADMIN_ROLE } = await deployFixture();
      expect(await registry.defaultAdmin()).to.equal(admin.address);
      expect(await registry.hasRole(DEFAULT_ADMIN_ROLE, admin.address)).to.be.true;
      expect(await registry.defaultAdminDelay()).to.equal(TRANSFER_DELAY);
    });

    it("3. Rejects unauthorized administrative access", async function () {
      const { registry, instA, attacker, DEFAULT_ADMIN_ROLE } = await deployFixture();
      await expect(registry.connect(attacker).authorizeInstitution(instA.address))
        .to.be.revertedWithCustomError(registry, "AccessControlUnauthorizedAccount")
        .withArgs(attacker.address, DEFAULT_ADMIN_ROLE);
    });

    it("4. Rejects invalid administrator configuration (zero admin or excessive delay)", async function () {
      const [admin] = await ethers.getSigners();
      const Factory = await ethers.getContractFactory("CertificateRegistry");

      await expect(Factory.deploy(ethers.ZeroAddress, TRANSFER_DELAY))
        .to.be.revertedWithCustomError(Factory, "AccessControlInvalidDefaultAdmin")
        .withArgs(ethers.ZeroAddress);

      const overMaxDelay = 31 * 24 * 3600;
      await expect(Factory.deploy(admin.address, overMaxDelay)).to.be.revertedWithCustomError(
        Factory,
        "InvalidAdminConfiguration"
      );
    });
  });

  // ---------------------------------------------------------------------------
  // 5-10. Institution Authorization Tests
  // ---------------------------------------------------------------------------
  describe("Institution Authorization Lifecycle", function () {
    it("5. Authorizes an institution wallet and emits InstitutionAuthorized", async function () {
      const { registry, admin, instA, INSTITUTION_ROLE } = await deployFixture();

      await expect(registry.connect(admin).authorizeInstitution(instA.address))
        .to.emit(registry, "InstitutionAuthorized")
        .withArgs(instA.address, admin.address, anyValue);

      expect(await registry.isInstitutionAuthorized(instA.address)).to.be.true;
      expect(await registry.hasRole(INSTITUTION_ROLE, instA.address)).to.be.true;
      const rec = await registry.getInstitutionRecord(instA.address);
      expect(rec.status).to.equal(1); // ACTIVE
    });

    it("6. Rejects institution authorization by non-admin wallets", async function () {
      const { registry, instA, attacker, DEFAULT_ADMIN_ROLE } = await deployFixture();
      await expect(registry.connect(attacker).authorizeInstitution(instA.address))
        .to.be.revertedWithCustomError(registry, "AccessControlUnauthorizedAccount")
        .withArgs(attacker.address, DEFAULT_ADMIN_ROLE);
    });

    it("7. Rejects zero-address in authorize, suspend, and reactivate", async function () {
      const { registry, admin } = await deployFixture();
      await expect(registry.connect(admin).authorizeInstitution(ethers.ZeroAddress)).to.be.revertedWithCustomError(
        registry,
        "ZeroAddressNotAllowed"
      );
      await expect(registry.connect(admin).suspendInstitution(ethers.ZeroAddress)).to.be.revertedWithCustomError(
        registry,
        "ZeroAddressNotAllowed"
      );
      await expect(registry.connect(admin).reactivateInstitution(ethers.ZeroAddress)).to.be.revertedWithCustomError(
        registry,
        "ZeroAddressNotAllowed"
      );
    });

    it("8. Suspends an active institution and emits InstitutionSuspended", async function () {
      const { registry, admin, instA, INSTITUTION_ROLE } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);

      await expect(registry.connect(admin).suspendInstitution(instA.address))
        .to.emit(registry, "InstitutionSuspended")
        .withArgs(instA.address, admin.address, anyValue);

      expect(await registry.isInstitutionAuthorized(instA.address)).to.be.false;
      expect(await registry.hasRole(INSTITUTION_ROLE, instA.address)).to.be.false;
      const rec = await registry.getInstitutionRecord(instA.address);
      expect(rec.status).to.equal(2); // SUSPENDED
    });

    it("9. Reactivates a suspended institution and emits InstitutionReactivated", async function () {
      const { registry, admin, instA, INSTITUTION_ROLE } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);
      await registry.connect(admin).suspendInstitution(instA.address);

      await expect(registry.connect(admin).reactivateInstitution(instA.address))
        .to.emit(registry, "InstitutionReactivated")
        .withArgs(instA.address, admin.address, anyValue);

      expect(await registry.isInstitutionAuthorized(instA.address)).to.be.true;
      expect(await registry.hasRole(INSTITUTION_ROLE, instA.address)).to.be.true;
    });

    it("10. Rejects invalid institution state transitions", async function () {
      const { registry, admin, instA } = await deployFixture();

      // Cannot suspend NONE
      await expect(registry.connect(admin).suspendInstitution(instA.address))
        .to.be.revertedWithCustomError(registry, "InvalidInstitutionState")
        .withArgs(instA.address, 0);

      // Cannot reactivate NONE
      await expect(registry.connect(admin).reactivateInstitution(instA.address))
        .to.be.revertedWithCustomError(registry, "InvalidInstitutionState")
        .withArgs(instA.address, 0);

      await registry.connect(admin).authorizeInstitution(instA.address);

      // Cannot re-authorize ACTIVE
      await expect(registry.connect(admin).authorizeInstitution(instA.address))
        .to.be.revertedWithCustomError(registry, "InvalidInstitutionState")
        .withArgs(instA.address, 1);

      // Cannot reactivate ACTIVE
      await expect(registry.connect(admin).reactivateInstitution(instA.address))
        .to.be.revertedWithCustomError(registry, "InvalidInstitutionState")
        .withArgs(instA.address, 1);

      await registry.connect(admin).suspendInstitution(instA.address);

      // Cannot suspend already SUSPENDED
      await expect(registry.connect(admin).suspendInstitution(instA.address))
        .to.be.revertedWithCustomError(registry, "InvalidInstitutionState")
        .withArgs(instA.address, 2);
    });
  });

  // ---------------------------------------------------------------------------
  // 11-18. Certificate Registration Tests
  // ---------------------------------------------------------------------------
  describe("Certificate Registration", function () {
    it("11 & 17 & 18. Registers a certificate with SHA-256 PDF hash, records issuer, and emits event", async function () {
      const { registry, admin, instA } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);

      const samplePdfPath = path.resolve(__dirname, "..", "fixtures", "fictional_phase5_sample.pdf");
      const pdfBytes = fs.existsSync(samplePdfPath)
        ? fs.readFileSync(samplePdfPath)
        : Buffer.from(
            "%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Title (CertiChain Deterministic CI Sample) >>\nendobj\n%%EOF\n",
            "utf8"
          );
      const certId = encodeCertificateId("CC-2026-HF7398-6027245A");
      const pdfSha256 = sha256Bytes32(pdfBytes);

      await expect(registry.connect(instA).registerCertificate(certId, pdfSha256))
        .to.emit(registry, "CertificateRegistered")
        .withArgs(certId, pdfSha256, instA.address, anyValue);

      const rec = await registry.getCertificate(certId);
      expect(rec.certificateId).to.equal(certId);
      expect(rec.documentHash).to.equal(pdfSha256);
      expect(rec.issuer).to.equal(instA.address);
      expect(rec.state).to.equal(1); // REGISTERED
      expect(rec.revokedAt).to.equal(0);
    });

    it("12. Rejects certificate registration from unauthorized wallets", async function () {
      const { registry, attacker } = await deployFixture();
      const certId = encodeCertificateId("CC-2026-UNAUTH-01");
      const hash = sha256Bytes32(Buffer.from("unauth-pdf"));

      await expect(registry.connect(attacker).registerCertificate(certId, hash))
        .to.be.revertedWithCustomError(registry, "UnauthorizedInstitution")
        .withArgs(attacker.address);
    });

    it("13. Rejects certificate registration from suspended institutions (and allows again after reactivation)", async function () {
      const { registry, admin, instA } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);
      await registry.connect(admin).suspendInstitution(instA.address);

      const certId = encodeCertificateId("CC-2026-SUSP-01");
      const hash = sha256Bytes32(Buffer.from("suspended-pdf"));

      await expect(registry.connect(instA).registerCertificate(certId, hash))
        .to.be.revertedWithCustomError(registry, "InstitutionIsSuspended")
        .withArgs(instA.address);

      await registry.connect(admin).reactivateInstitution(instA.address);
      await expect(registry.connect(instA).registerCertificate(certId, hash)).to.emit(
        registry,
        "CertificateRegistered"
      );
    });

    it("14. Rejects duplicate certificate ID and duplicate document hash", async function () {
      const { registry, admin, instA, instB } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);
      await registry.connect(admin).authorizeInstitution(instB.address);

      const certId = encodeCertificateId("CC-2026-DUP-01");
      const hash = sha256Bytes32(Buffer.from("original-pdf"));
      const hash2 = sha256Bytes32(Buffer.from("second-pdf"));

      await registry.connect(instA).registerCertificate(certId, hash);

      await expect(registry.connect(instA).registerCertificate(certId, hash2))
        .to.be.revertedWithCustomError(registry, "CertificateAlreadyExists")
        .withArgs(certId);

      const certId2 = encodeCertificateId("CC-2026-DUP-02");
      await expect(registry.connect(instB).registerCertificate(certId2, hash))
        .to.be.revertedWithCustomError(registry, "DuplicateDocumentHash")
        .withArgs(hash);
    });

    it("15. Rejects empty (bytes32(0)) certificate ID", async function () {
      const { registry, admin, instA } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);
      const hash = sha256Bytes32(Buffer.from("pdf"));

      await expect(registry.connect(instA).registerCertificate(ethers.ZeroHash, hash)).to.be.revertedWithCustomError(
        registry,
        "EmptyCertificateId"
      );
    });

    it("16. Rejects empty (bytes32(0)) document hash", async function () {
      const { registry, admin, instA } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);
      const certId = encodeCertificateId("CC-2026-EMPTYHASH-01");

      await expect(registry.connect(instA).registerCertificate(certId, ethers.ZeroHash)).to.be.revertedWithCustomError(
        registry,
        "EmptyDocumentHash"
      );
    });
  });

  // ---------------------------------------------------------------------------
  // 19-23. Verification Tests
  // ---------------------------------------------------------------------------
  describe("Public Read-Only Verification", function () {
    it("19. Verifies matching certificate document hash as VERIFIED", async function () {
      const { registry, admin, instA } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);

      const certId = encodeCertificateId("CC-2026-VER-01");
      const hash = sha256Bytes32(Buffer.from("authentic-pdf-bytes"));
      await registry.connect(instA).registerCertificate(certId, hash);

      expect(await registry.certificateExists(certId)).to.be.true;
      const res = await registry.verifyCertificate(certId, hash);
      expect(res.exists).to.be.true;
      expect(res.hashMatches).to.be.true;
      expect(res.isRevoked).to.be.false;
      expect(res.verificationStatus).to.equal("VERIFIED");
      expect(res.issuer).to.equal(instA.address);
      expect(res.issuerCurrentlyAuthorized).to.be.true;
    });

    it("20. Detects modified/tampered PDF hash mismatch as TAMPERED", async function () {
      const { registry, admin, instA } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);

      const certId = encodeCertificateId("CC-2026-VER-02");
      const originalBytes = Buffer.from("authentic-pdf-bytes");
      const modifiedBytes = Buffer.from("authentic-pdf-bytez"); // single byte changed
      await registry.connect(instA).registerCertificate(certId, sha256Bytes32(originalBytes));

      const res = await registry.verifyCertificate(certId, sha256Bytes32(modifiedBytes));
      expect(res.exists).to.be.true;
      expect(res.hashMatches).to.be.false;
      expect(res.isRevoked).to.be.false;
      expect(res.verificationStatus).to.equal("TAMPERED");
    });

    it("21. Distinguishes unregistered certificate IDs cleanly as UNREGISTERED", async function () {
      const { registry } = await deployFixture();
      const missingId = encodeCertificateId("CC-2026-MISSING-99");
      expect(await registry.certificateExists(missingId)).to.be.false;

      const res = await registry.verifyCertificate(missingId, sha256Bytes32(Buffer.from("any")));
      expect(res.exists).to.be.false;
      expect(res.hashMatches).to.be.false;
      expect(res.isRevoked).to.be.false;
      expect(res.verificationStatus).to.equal("UNREGISTERED");
    });

    it("22 & 35. Preserves validity of previously issued certificates after institution suspension", async function () {
      const { registry, admin, instA } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);

      const certId = encodeCertificateId("CC-2026-PRESUSP-01");
      const hash = sha256Bytes32(Buffer.from("pre-suspension-pdf"));
      await registry.connect(instA).registerCertificate(certId, hash);

      await registry.connect(admin).suspendInstitution(instA.address);

      const res = await registry.verifyCertificate(certId, hash);
      expect(res.exists).to.be.true;
      expect(res.hashMatches).to.be.true;
      expect(res.isRevoked).to.be.false;
      expect(res.verificationStatus).to.equal("VERIFIED");
      expect(res.issuerCurrentlyAuthorized).to.be.false;
    });

    it("23. Detects revoked certificates distinctly as REVOKED", async function () {
      const { registry, admin, instA } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);

      const certId = encodeCertificateId("CC-2026-REVCHECK-01");
      const hash = sha256Bytes32(Buffer.from("revoked-pdf"));
      await registry.connect(instA).registerCertificate(certId, hash);
      await registry.connect(instA).revokeCertificate(certId, 2);

      const res = await registry.verifyCertificate(certId, hash);
      expect(res.exists).to.be.true;
      expect(res.hashMatches).to.be.true;
      expect(res.isRevoked).to.be.true;
      expect(res.verificationStatus).to.equal("REVOKED");
      expect(res.revocationReasonCode).to.equal(2);

      const status = await registry.getCertificateStatus(certId);
      expect(status.state).to.equal(2); // REVOKED
      expect(status.revokedAt).to.be.greaterThan(0n);
    });
  });

  // ---------------------------------------------------------------------------
  // 24-30. Revocation Tests
  // ---------------------------------------------------------------------------
  describe("Certificate Revocation & Emergency Governance", function () {
    it("24 & 30. Allows original active issuer to revoke and emits CertificateRevoked", async function () {
      const { registry, admin, instA } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);

      const certId = encodeCertificateId("CC-2026-REV-01");
      const hash = sha256Bytes32(Buffer.from("revoke-me"));
      await registry.connect(instA).registerCertificate(certId, hash);

      await expect(registry.connect(instA).revokeCertificate(certId, 1))
        .to.emit(registry, "CertificateRevoked")
        .withArgs(certId, instA.address, 1, anyValue);
    });

    it("25 & 26. Rejects unauthorized and cross-institution revocation attempts", async function () {
      const { registry, admin, instA, instB, attacker } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);
      await registry.connect(admin).authorizeInstitution(instB.address);

      const certId = encodeCertificateId("CC-2026-CROSSREV-01");
      const hash = sha256Bytes32(Buffer.from("cross-inst"));
      await registry.connect(instA).registerCertificate(certId, hash);

      await expect(registry.connect(attacker).revokeCertificate(certId, 1))
        .to.be.revertedWithCustomError(registry, "NotCertificateIssuer")
        .withArgs(attacker.address, instA.address);

      await expect(registry.connect(instB).revokeCertificate(certId, 1))
        .to.be.revertedWithCustomError(registry, "NotCertificateIssuer")
        .withArgs(instB.address, instA.address);
    });

    it("27. Rejects direct revocation by a suspended issuer", async function () {
      const { registry, admin, instA } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);

      const certId = encodeCertificateId("CC-2026-SUSPREV-01");
      const hash = sha256Bytes32(Buffer.from("susp-revoke"));
      await registry.connect(instA).registerCertificate(certId, hash);
      await registry.connect(admin).suspendInstitution(instA.address);

      await expect(registry.connect(instA).revokeCertificate(certId, 1))
        .to.be.revertedWithCustomError(registry, "SuspendedInstitutionCannotDirectlyRevoke")
        .withArgs(instA.address);
    });

    it("28. Allows Super Admin emergency revocation even when issuer is suspended", async function () {
      const { registry, admin, instA, attacker } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);

      const certId = encodeCertificateId("CC-2026-EMERGREV-01");
      const hash = sha256Bytes32(Buffer.from("emerg-revoke"));
      await registry.connect(instA).registerCertificate(certId, hash);
      await registry.connect(admin).suspendInstitution(instA.address);

      await expect(registry.connect(attacker).emergencyRevokeCertificate(certId, 5)).to.be.revertedWithCustomError(
        registry,
        "AccessControlUnauthorizedAccount"
      );

      await expect(registry.connect(admin).emergencyRevokeCertificate(certId, 5))
        .to.emit(registry, "EmergencyCertificateRevoked")
        .withArgs(certId, admin.address, instA.address, 5, anyValue)
        .and.to.emit(registry, "CertificateRevoked")
        .withArgs(certId, admin.address, 5, anyValue);
    });

    it("29. Rejects duplicate revocation, unregistered revocation, and zero reasonCode", async function () {
      const { registry, admin, instA } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);

      const certId = encodeCertificateId("CC-2026-DUPREV-01");
      const missingId = encodeCertificateId("CC-2026-MISSING-REV");
      const hash = sha256Bytes32(Buffer.from("dup-revoke"));

      await expect(registry.connect(instA).revokeCertificate(missingId, 1))
        .to.be.revertedWithCustomError(registry, "CertificateNotFound")
        .withArgs(missingId);

      await registry.connect(instA).registerCertificate(certId, hash);

      await expect(registry.connect(instA).revokeCertificate(certId, 0)).to.be.revertedWithCustomError(
        registry,
        "InvalidRevocationReasonCode"
      );

      await registry.connect(instA).revokeCertificate(certId, 3);

      await expect(registry.connect(instA).revokeCertificate(certId, 3))
        .to.be.revertedWithCustomError(registry, "CertificateAlreadyRevoked")
        .withArgs(certId);

      await expect(registry.connect(admin).emergencyRevokeCertificate(certId, 5))
        .to.be.revertedWithCustomError(registry, "CertificateAlreadyRevoked")
        .withArgs(certId);
    });
  });

  // ---------------------------------------------------------------------------
  // 31-34. Security, Privilege Escalation & Role Transfer Tests
  // ---------------------------------------------------------------------------
  describe("Security, Role Integrity & Admin Transfer", function () {
    it("31 & 32. Prevents privilege escalation via direct grantRole/revokeRole/renounceRole", async function () {
      const { registry, admin, instA, attacker, DEFAULT_ADMIN_ROLE, INSTITUTION_ROLE } = await deployFixture();

      await expect(
        registry.connect(admin).grantRole(DEFAULT_ADMIN_ROLE, attacker.address)
      ).to.be.revertedWithCustomError(registry, "AccessControlEnforcedDefaultAdminRules");

      await expect(
        registry.connect(admin).grantRole(INSTITUTION_ROLE, instA.address)
      ).to.be.revertedWithCustomError(registry, "UseInstitutionLifecycleFunctions");

      await registry.connect(admin).authorizeInstitution(instA.address);
      await expect(
        registry.connect(admin).revokeRole(INSTITUTION_ROLE, instA.address)
      ).to.be.revertedWithCustomError(registry, "UseInstitutionLifecycleFunctions");
      await expect(
        registry.connect(instA).renounceRole(INSTITUTION_ROLE, instA.address)
      ).to.be.revertedWithCustomError(registry, "UseInstitutionLifecycleFunctions");
    });

    it("33. Enforces 2-step time-delayed DEFAULT_ADMIN_ROLE transfer", async function () {
      const { registry, admin, newAdmin, attacker, DEFAULT_ADMIN_ROLE } = await deployFixture();

      await expect(
        registry.connect(attacker).beginDefaultAdminTransfer(attacker.address)
      ).to.be.revertedWithCustomError(registry, "AccessControlUnauthorizedAccount");

      await registry.connect(admin).beginDefaultAdminTransfer(newAdmin.address);
      const pending = await registry.pendingDefaultAdmin();
      expect(pending[0]).to.equal(newAdmin.address);

      // Cannot accept immediately before delay elapses
      await expect(registry.connect(newAdmin).acceptDefaultAdminTransfer()).to.be.revertedWithCustomError(
        registry,
        "AccessControlEnforcedDefaultAdminDelay"
      );

      // Advance time past delay and accept
      await time.increase(TRANSFER_DELAY + 1);
      await registry.connect(newAdmin).acceptDefaultAdminTransfer();

      expect(await registry.defaultAdmin()).to.equal(newAdmin.address);
      expect(await registry.hasRole(DEFAULT_ADMIN_ROLE, admin.address)).to.be.false;
      expect(await registry.hasRole(DEFAULT_ADMIN_ROLE, newAdmin.address)).to.be.true;
    });

    it("34. Enforces immutability of registered certificate records except irreversible revocation", async function () {
      const { registry, admin, instA } = await deployFixture();
      await registry.connect(admin).authorizeInstitution(instA.address);

      const certId = encodeCertificateId("CC-2026-IMMUT-01");
      const hash1 = sha256Bytes32(Buffer.from("immutable-pdf-v1"));
      const hash2 = sha256Bytes32(Buffer.from("mutated-pdf-v2"));

      await registry.connect(instA).registerCertificate(certId, hash1);
      const before = await registry.getCertificate(certId);

      // Cannot re-register same certificateId with modified hash
      await expect(registry.connect(instA).registerCertificate(certId, hash2)).to.be.revertedWithCustomError(
        registry,
        "CertificateAlreadyExists"
      );

      const after = await registry.getCertificate(certId);
      expect(after.documentHash).to.equal(before.documentHash);
      expect(after.issuer).to.equal(before.issuer);
      expect(after.issuedAt).to.equal(before.issuedAt);
    });
  });
});
