require("@nomicfoundation/hardhat-toolbox");
require("dotenv").config();

const LOCAL_CHAIN_ID = Number(process.env.CHAIN_ID || 31337);
const LOCAL_RPC_URL = process.env.HARDHAT_RPC_URL || "http://127.0.0.1:8545";
const SEPOLIA_RPC_URL = process.env.SEPOLIA_RPC_URL || "";
const SEPOLIA_CHAIN_ID = Number(process.env.SEPOLIA_CHAIN_ID || 11155111);
const DEPLOYER_PRIVATE_KEY = process.env.DEPLOYER_PRIVATE_KEY || "";

/** @type import('hardhat/config').HardhatUserConfig */
module.exports = {
  solidity: {
    version: "0.8.24",
    settings: {
      optimizer: {
        enabled: true,
        runs: 200,
      },
      viaIR: false,
    },
  },
  defaultNetwork: "hardhat",
  networks: {
    hardhat: {
      chainId: LOCAL_CHAIN_ID,
    },
    localhost: {
      url: LOCAL_RPC_URL,
      chainId: LOCAL_CHAIN_ID,
    },
    docker: {
      url: "http://blockchain:8545",
      chainId: LOCAL_CHAIN_ID,
    },
    ...(SEPOLIA_RPC_URL && DEPLOYER_PRIVATE_KEY
      ? {
          sepolia: {
            url: SEPOLIA_RPC_URL,
            chainId: SEPOLIA_CHAIN_ID,
            accounts: [DEPLOYER_PRIVATE_KEY],
          },
        }
      : {}),
  },
  gasReporter: {
    enabled: process.env.REPORT_GAS === "true",
    currency: "USD",
    noColors: true,
  },
  paths: {
    sources: "./contracts",
    tests: "./test",
    cache: "./cache",
    artifacts: "./artifacts",
  },
};
