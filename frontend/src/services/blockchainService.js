import { BrowserProvider, Contract } from 'ethers'

export function hasInjectedWallet() {
  return typeof window !== 'undefined' && typeof window.ethereum !== 'undefined'
}

export async function connectMetaMaskWallet(expectedChainId = 31337) {
  if (!hasInjectedWallet()) {
    throw new Error(
      'No Web3 / MetaMask wallet detected in this browser. Install MetaMask and connect to the CertiChain local network (http://localhost:8545, Chain ID 31337).',
    )
  }

  const provider = new BrowserProvider(window.ethereum)
  await provider.send('eth_requestAccounts', [])

  let network = await provider.getNetwork()
  if (Number(network.chainId) !== Number(expectedChainId)) {
    const hexChainId = `0x${Number(expectedChainId).toString(16)}`
    try {
      await window.ethereum.request({
        method: 'wallet_switchEthereumChain',
        params: [{ chainId: hexChainId }],
      })
    } catch (switchErr) {
      if (switchErr?.code === 4902 && Number(expectedChainId) === 31337) {
        await window.ethereum.request({
          method: 'wallet_addEthereumChain',
          params: [
            {
              chainId: hexChainId,
              chainName: 'CertiChain Local Network',
              rpcUrls: ['http://localhost:8545'],
              nativeCurrency: { name: 'Ether', symbol: 'ETH', decimals: 18 },
            },
          ],
        })
      } else {
        throw new Error(`Wrong blockchain network connected (${network.chainId}). Switch MetaMask to Chain ID ${expectedChainId}.`)
      }
    }
    network = await provider.getNetwork()
  }

  const signer = await provider.getSigner()
  const address = await signer.getAddress()
  return { provider, signer, address, chainId: Number(network.chainId) }
}

export async function signOwnershipChallenge({ message, expectedAddress, expectedChainId = 31337 }) {
  const { signer, address, chainId } = await connectMetaMaskWallet(expectedChainId)
  if (address.toLowerCase() !== String(expectedAddress || '').toLowerCase()) {
    throw new Error(`Connected wallet (${address}) does not match requested challenge wallet (${expectedAddress}).`)
  }
  try {
    const signature = await signer.signMessage(message)
    return { signature, address, chainId }
  } catch (err) {
    if (err?.code === 'ACTION_REJECTED' || err?.code === 4001) {
      throw new Error('Wallet signature request was rejected.')
    }
    throw err
  }
}

export async function submitRegisterCertificateTx({
  contractAddress,
  abi,
  certificateIdBytes32,
  documentHashBytes32,
  expectedChainId,
  expectedSender,
}) {
  const { signer, address, chainId } = await connectMetaMaskWallet(expectedChainId)
  if (address.toLowerCase() !== String(expectedSender || '').toLowerCase()) {
    throw new Error(
      `Connected MetaMask wallet (${address}) does not match your institution's verified issuing wallet (${expectedSender}).`,
    )
  }

  const contract = new Contract(contractAddress, abi, signer)
  try {
    const tx = await contract.registerCertificate(certificateIdBytes32, documentHashBytes32)
    return { txHash: tx.hash, senderWallet: address, chainId }
  } catch (err) {
    if (err?.code === 'ACTION_REJECTED' || err?.code === 4001) {
      throw new Error('MetaMask transaction signature was cancelled by user.')
    }
    if (err?.code === 'INSUFFICIENT_FUNDS') {
      throw new Error('Insufficient ETH balance in the selected wallet to cover transaction gas.')
    }
    throw new Error(err?.shortMessage || err?.message || 'Blockchain transaction submission failed.')
  }
}

export async function submitAdminInstitutionTx({
  contractAddress,
  abi,
  action,
  institutionWallet,
  expectedChainId,
}) {
  const { signer, address, chainId } = await connectMetaMaskWallet(expectedChainId)
  const contract = new Contract(contractAddress, abi, signer)
  const methodMap = {
    AUTHORIZE: 'authorizeInstitution',
    SUSPEND: 'suspendInstitution',
    REACTIVATE: 'reactivateInstitution',
  }
  const fnName = methodMap[action]
  if (!fnName) throw new Error(`Unsupported contract action: ${action}`)

  try {
    const tx = await contract[fnName](institutionWallet)
    return { txHash: tx.hash, senderWallet: address, chainId }
  } catch (err) {
    if (err?.code === 'ACTION_REJECTED' || err?.code === 4001) {
      throw new Error('Admin MetaMask transaction signature was rejected.')
    }
    throw new Error(err?.shortMessage || err?.message || 'Admin blockchain transaction failed.')
  }
}

export async function submitRevokeCertificateTx({
  contractAddress,
  abi,
  certificateIdBytes32,
  reasonCodeUint8,
  expectedChainId,
  expectedSender,
}) {
  const { signer, address, chainId } = await connectMetaMaskWallet(expectedChainId)
  if (address.toLowerCase() !== String(expectedSender || '').toLowerCase()) {
    throw new Error(
      `Connected MetaMask wallet (${address}) does not match your institution's authorized issuer wallet (${expectedSender}).`,
    )
  }
  const contract = new Contract(contractAddress, abi, signer)
  try {
    const tx = await contract.revokeCertificate(certificateIdBytes32, reasonCodeUint8)
    return { txHash: tx.hash, senderWallet: address, chainId }
  } catch (err) {
    if (err?.code === 'ACTION_REJECTED' || err?.code === 4001) {
      throw new Error('MetaMask revocation signature was cancelled by user.')
    }
    throw new Error(err?.shortMessage || err?.message || 'Certificate revocation transaction failed.')
  }
}
