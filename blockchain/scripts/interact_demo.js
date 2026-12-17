const fs = require("node:fs");
const path = require("node:path");
const hre = require("hardhat");
const { encodeCertificateId, computePdfSha256Bytes32 } = require("./utils/encoding");

async function expectCustomError(txPromise, registry, expectedErrorName) {
  try {
    const tx = await txPromise;
    await tx.wait();
    throw new Error(`Expected custom error ${expectedErrorName}, but transaction succeeded.`);
  } catch (err) {
    const rawData = typeof err?.data === "string" ? err.data : err?.data?.data;
    if (rawData) {
      const parsed = registry.interface.parseError(rawData);
      if (parsed && parsed.name === expectedErrorName) {
        return parsed.name;
      }
    }
    const msg = String(err?.message || err);
    if (msg.includes(expectedErrorName)) {
      return expectedErrorName;
    }
    throw new Error(`Unexpected revert while waiting for ${expectedErrorName}: ${msg}`);
  }
}

async function main() {
  const { ethers, network } = hre;
  const netInfo = await ethers.provider.getNetwork();
  if (Number(netInfo.chainId) !== 31337) {
    throw new Error(`interact_demo.js is restricted to local development network (chainId=31337), got ${netInfo.chainId}`);
  }

  const deploymentsPath = path.resolve(__dirname, "..", "deployments", `${network.name}.json`);
  if (!fs.existsSync(deploymentsPath)) {
    throw new Error(`Missing deployment metadata at ${deploymentsPath}. Run deploy:local first.`);
  }
  const deployment = JSON.parse(fs.readFileSync(deploymentsPath, "utf8"));

  const [admin, fictionalInstWallet, unauthorizedWallet] = await ethers.getSigners();
  const registry = await ethers.getContractAt("CertificateRegistry", deployment.contractAddress, admin);

  const txLog = {
    networkName: network.name,
    chainId: Number(netInfo.chainId),
    contractAddress: deployment.contractAddress,
    deploymentTxHash: deployment.deploymentTxHash,
    steps: {},
  };

  console.log("=== 1. Authorize Fictional Institution Wallet ===");
  const instRec = await registry.getInstitutionRecord(fictionalInstWallet.address);
  if (instRec.status === 0n) {
    const authTx = await registry.connect(admin).authorizeInstitution(fictionalInstWallet.address);
    const authReceipt = await authTx.wait();
    txLog.steps.authorizeInstitution = {
      txHash: authReceipt.hash,
      blockNumber: authReceipt.blockNumber,
      gasUsed: authReceipt.gasUsed.toString(),
      institutionWallet: fictionalInstWallet.address,
    };
    console.log("Authorized Horizon Fictional Inst:", authReceipt.hash);
  } else if (instRec.status === 2n) {
    const reactInit = await registry.connect(admin).reactivateInstitution(fictionalInstWallet.address);
    const reactInitReceipt = await reactInit.wait();
    txLog.steps.reactivateInitialInstitution = {
      txHash: reactInitReceipt.hash,
      blockNumber: reactInitReceipt.blockNumber,
      gasUsed: reactInitReceipt.gasUsed.toString(),
    };
    console.log("Reactivated Horizon Fictional Inst:", reactInitReceipt.hash);
  } else {
    console.log("Fictional institution wallet already active:", fictionalInstWallet.address);
  }

  console.log("\n=== 2. Compute Actual SHA-256 of Phase 5 Sample PDF & Register ===");
  const samplePdfPath =
    process.env.SAMPLE_PDF_PATH || path.resolve(__dirname, "..", "fixtures", "fictional_phase5_sample.pdf");
  const pdfBytes = fs.readFileSync(samplePdfPath);
  const pdfSha256Bytes32 = computePdfSha256Bytes32(pdfBytes);

  // Use CC-2026-HF7398-6027245A on first run; allow repeatable demo suffix if already registered
  let certCode1 = "CC-2026-HF7398-6027245A";
  let certId1 = encodeCertificateId(certCode1);
  if (await registry.certificateExists(certId1)) {
    const runTag = Date.now().toString(16).toUpperCase().slice(-6);
    certCode1 = `CC-2026-HF7398-DEMO${runTag}`;
    certId1 = encodeCertificateId(certCode1);
  }

  // Ensure a distinct hash if certificate 1 was already registered earlier on persistent node
  let docHash1 = pdfSha256Bytes32;
  const existingVerify = await registry.verifyCertificate(certId1, docHash1);
  if (existingVerify.exists) {
    throw new Error("Unexpected collision on demo certificateId");
  }

  // Check if pdfSha256Bytes32 was previously bound to another code on the same running node
  const firstCode = encodeCertificateId("CC-2026-HF7398-6027245A");
  const firstAssigned = await registry.certificateExists(firstCode);
  if (certCode1 !== "CC-2026-HF7398-6027245A" && firstAssigned) {
    docHash1 = computePdfSha256Bytes32(Buffer.concat([pdfBytes, Buffer.from(certCode1, "utf8")]));
  }

  const regTx1 = await registry.connect(fictionalInstWallet).registerCertificate(certId1, docHash1);
  const regReceipt1 = await regTx1.wait();
  txLog.steps.registerSamplePdfCertificate = {
    certificateCode: certCode1,
    certificateIdBytes32: certId1,
    sha256DocumentHashBytes32: docHash1,
    txHash: regReceipt1.hash,
    blockNumber: regReceipt1.blockNumber,
    gasUsed: regReceipt1.gasUsed.toString(),
  };
  console.log("Registered Phase 5 PDF certificate:", certCode1, "tx:", regReceipt1.hash);

  console.log("\n=== 3. Retrieve Record & Verify Matching vs. Tampered SHA-256 ===");
  const record1 = await registry.getCertificate(certId1);
  const validCheck = await registry.verifyCertificate(certId1, docHash1);
  const tamperedHash = "0x" + "f".repeat(64);
  const tamperedCheck = await registry.verifyCertificate(certId1, tamperedHash);
  const unregisteredCheck = await registry.verifyCertificate(encodeCertificateId("CC-2026-NONEXISTENT-0001"), docHash1);
  console.log("Stored issuer:", record1.issuer);
  console.log("Valid PDF verification:", validCheck.verificationStatus, "hashMatches=", validCheck.hashMatches);
  console.log("Tampered PDF verification:", tamperedCheck.verificationStatus, "hashMatches=", tamperedCheck.hashMatches);
  console.log("Unregistered check:", unregisteredCheck.verificationStatus);

  console.log("\n=== 4. Register Second Certificate Before Testing Suspension ===");
  const certCode2 = `CC-2026-HF7398-SEC${Date.now().toString(16).toUpperCase().slice(-5)}`;
  const certId2 = encodeCertificateId(certCode2);
  const docHash2 = computePdfSha256Bytes32(Buffer.from(`fictional-second-credential-${certCode2}`, "utf8"));
  const regTx2 = await registry.connect(fictionalInstWallet).registerCertificate(certId2, docHash2);
  const regReceipt2 = await regTx2.wait();
  txLog.steps.registerSecondCertificate = {
    certificateCode: certCode2,
    certificateIdBytes32: certId2,
    txHash: regReceipt2.hash,
    blockNumber: regReceipt2.blockNumber,
    gasUsed: regReceipt2.gasUsed.toString(),
  };

  console.log("\n=== 5. Suspend Institution, Reject Issuance, Confirm Existing Cert Remains Valid, Reactivate ===");
  const suspTx = await registry.connect(admin).suspendInstitution(fictionalInstWallet.address);
  const suspReceipt = await suspTx.wait();
  txLog.steps.suspendInstitution = {
    txHash: suspReceipt.hash,
    blockNumber: suspReceipt.blockNumber,
    gasUsed: suspReceipt.gasUsed.toString(),
  };

  const blockedCode = encodeCertificateId("CC-2026-HF7398-BLOCKED");
  const blockedHash = computePdfSha256Bytes32(Buffer.from("blocked-while-suspended", "utf8"));
  const blockedErr = await expectCustomError(
    registry.connect(fictionalInstWallet).registerCertificate(blockedCode, blockedHash),
    registry,
    "InstitutionIsSuspended"
  );
  console.log("Suspended issuance rejected cleanly with:", blockedErr);

  const checkWhileSuspended = await registry.verifyCertificate(certId1, docHash1);
  console.log(
    "Previously issued cert while suspended -> status:",
    checkWhileSuspended.verificationStatus,
    "issuerCurrentlyAuthorized:",
    checkWhileSuspended.issuerCurrentlyAuthorized
  );

  // Also test unauthorized wallet fails cleanly
  await expectCustomError(
    registry.connect(unauthorizedWallet).registerCertificate(blockedCode, blockedHash),
    registry,
    "UnauthorizedInstitution"
  );

  const reactTx = await registry.connect(admin).reactivateInstitution(fictionalInstWallet.address);
  const reactReceipt = await reactTx.wait();
  txLog.steps.reactivateInstitution = {
    txHash: reactReceipt.hash,
    blockNumber: reactReceipt.blockNumber,
    gasUsed: reactReceipt.gasUsed.toString(),
  };

  console.log("\n=== 6. Issuer Revocation (reasonCode=1) & Admin Emergency Revocation (reasonCode=5) ===");
  const revTx = await registry.connect(fictionalInstWallet).revokeCertificate(certId1, 1);
  const revReceipt = await revTx.wait();
  const revokedCheck1 = await registry.verifyCertificate(certId1, docHash1);
  txLog.steps.revokeCertificate = {
    certificateCode: certCode1,
    reasonCode: 1,
    txHash: revReceipt.hash,
    blockNumber: revReceipt.blockNumber,
    gasUsed: revReceipt.gasUsed.toString(),
    verificationStatusAfter: revokedCheck1.verificationStatus,
  };
  console.log("Certificate 1 revoked -> status:", revokedCheck1.verificationStatus, "tx:", revReceipt.hash);

  const emergTx = await registry.connect(admin).emergencyRevokeCertificate(certId2, 5);
  const emergReceipt = await emergTx.wait();
  const revokedCheck2 = await registry.verifyCertificate(certId2, docHash2);
  txLog.steps.emergencyRevokeCertificate = {
    certificateCode: certCode2,
    reasonCode: 5,
    txHash: emergReceipt.hash,
    blockNumber: emergReceipt.blockNumber,
    gasUsed: emergReceipt.gasUsed.toString(),
    verificationStatusAfter: revokedCheck2.verificationStatus,
  };
  console.log("Certificate 2 emergency revoked -> status:", revokedCheck2.verificationStatus, "tx:", emergReceipt.hash);

  const outPath = path.resolve(__dirname, "..", "deployments", "demo_transactions.json");
  fs.writeFileSync(outPath, JSON.stringify(txLog, null, 2) + "\n", "utf8");
  console.log("\nSaved interaction proof summary to:", outPath);
}

main().catch((err) => {
  console.error("[CertiChain] Interaction demo failed:", err);
  process.exitCode = 1;
});
