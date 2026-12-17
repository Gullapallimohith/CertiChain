const fs = require("node:fs");
const path = require("node:path");
const hre = require("hardhat");

async function main() {
  const { ethers, network, artifacts } = hre;
  const [deployer] = await ethers.getSigners();
  const netInfo = await ethers.provider.getNetwork();
  const chainId = Number(netInfo.chainId);

  if (chainId === 1) {
    throw new Error("Refusing automated deployment to Ethereum Mainnet (chainId=1).");
  }

  const transferDelay = Number(process.env.ADMIN_TRANSFER_DELAY_SECONDS || 3600);
  console.log(`[CertiChain] Deploying CertificateRegistry to network="${network.name}" (chainId=${chainId})`);
  console.log(`[CertiChain] Deployer / Initial Admin public address: ${deployer.address}`);
  console.log(`[CertiChain] Admin transfer delay: ${transferDelay}s`);

  const Factory = await ethers.getContractFactory("CertificateRegistry");
  const registry = await Factory.deploy(deployer.address, transferDelay);
  await registry.waitForDeployment();

  const deployTx = registry.deploymentTransaction();
  const receipt = await deployTx.wait();
  const contractAddress = await registry.getAddress();

  const artifact = await artifacts.readArtifact("CertificateRegistry");
  const deploymentsDir = path.resolve(__dirname, "..", "deployments");
  fs.mkdirSync(deploymentsDir, { recursive: true });

  const abiFileName = `${network.name}-CertificateRegistry.abi.json`;
  const abiPath = path.join(deploymentsDir, abiFileName);
  fs.writeFileSync(abiPath, JSON.stringify(artifact.abi, null, 2) + "\n", "utf8");
  fs.writeFileSync(
    path.join(deploymentsDir, "CertificateRegistry.abi.json"),
    JSON.stringify(artifact.abi, null, 2) + "\n",
    "utf8"
  );

  const metadata = {
    networkName: network.name,
    chainId,
    contractName: "CertificateRegistry",
    contractAddress,
    deploymentTxHash: receipt.hash,
    deploymentBlockNumber: receipt.blockNumber,
    deploymentBlockHash: receipt.blockHash,
    gasUsed: receipt.gasUsed.toString(),
    deployerAddress: deployer.address,
    adminTransferDelaySeconds: transferDelay,
    abiReference: `deployments/${abiFileName}`,
    deployedAt: new Date().toISOString(),
  };

  const networkMetaPath = path.join(deploymentsDir, `${network.name}.json`);
  fs.writeFileSync(networkMetaPath, JSON.stringify(metadata, null, 2) + "\n", "utf8");
  fs.writeFileSync(path.join(deploymentsDir, "latest.json"), JSON.stringify(metadata, null, 2) + "\n", "utf8");

  console.log("[CertiChain] Deployment confirmed:");
  console.log(JSON.stringify(metadata, null, 2));
}

main().catch((err) => {
  console.error("[CertiChain] Deployment failed:", err);
  process.exitCode = 1;
});
