import { useCallback, useEffect, useState } from 'react'
import { Wallet, ShieldCheck, RefreshCw, Activity, Eye, KeyRound, AlertTriangle } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import StatusBadge from '../common/StatusBadge'
import EmptyState from '../common/EmptyState'
import TransactionDetailsModal from '../blockchain/TransactionDetailsModal'
import api from '../../services/api'
import { connectMetaMaskWallet, signOwnershipChallenge } from '../../services/blockchainService'

export default function InstitutionBlockchainPanel({ institution, onRefreshInstitution, onError, onToast }) {
  const { t } = useTranslation('dashboards')
  const [health, setHealth] = useState(null)
  const [wallets, setWallets] = useState([])
  const [transactions, setTransactions] = useState([])
  const [connectedWallet, setConnectedWallet] = useState('')
  const [connectedChainId, setConnectedChainId] = useState(null)
  const [manualWalletInput, setManualWalletInput] = useState('')
  const [changeReason, setChangeReason] = useState('')
  const [isChangeMode, setIsChangeMode] = useState(false)
  const [verifying, setVerifying] = useState(false)
  const [selectedTx, setSelectedTx] = useState(null)

  const loadBlockchainData = useCallback(async () => {
    try {
      const [hRes, wRes, txRes] = await Promise.all([
        api.get('/blockchain/health'),
        api.get('/blockchain/wallet/history'),
        api.get('/blockchain/transactions'),
      ])
      setHealth(hRes.data)
      setWallets(wRes.data || [])
      setTransactions(txRes.data || [])
    } catch (err) {
      onError(err.message || 'Failed to load blockchain telemetry.')
    }
  }, [onError])

  useEffect(() => {
    loadBlockchainData()
  }, [loadBlockchainData])

  const handleConnectWallet = async () => {
    try {
      const expectedChain = health?.expected_chain_id || 31337
      const { address, chainId } = await connectMetaMaskWallet(expectedChain)
      setConnectedWallet(address)
      setConnectedChainId(chainId)
      setManualWalletInput(address)
      onToast(`Connected MetaMask / Web3 wallet ${address} on Chain ${chainId}.`)
    } catch (err) {
      onError(err.message || 'Could not connect Web3 wallet.')
    }
  }

  const handleVerifyOwnership = async (e) => {
    e.preventDefault()
    const targetAddr = (manualWalletInput || connectedWallet || '').trim()
    if (!targetAddr) {
      onError('Connect a wallet or enter your institutional wallet address first.')
      return
    }
    setVerifying(true)
    try {
      const { data: challenge } = await api.post('/blockchain/wallet/challenge', {
        wallet_address: targetAddr,
        is_change_request: isChangeMode || Boolean(institution?.wallet_address),
        change_reason:
          isChangeMode || institution?.wallet_address
            ? changeReason.trim() || 'Institutional wallet association / key rotation'
            : null,
      })

      const { signature, chainId } = await signOwnershipChallenge({
        message: challenge.challenge_message,
        expectedAddress: challenge.wallet_address,
        expectedChainId: challenge.chain_id,
      })
      setConnectedWallet(challenge.wallet_address)
      setConnectedChainId(chainId)

      await api.post('/blockchain/wallet/verify', {
        challenge_id: challenge.challenge_id,
        signature,
      })

      onToast(`Cryptographic ownership verified for ${challenge.wallet_address}.`)
      setChangeReason('')
      setIsChangeMode(false)
      await loadBlockchainData()
      await onRefreshInstitution?.()
    } catch (err) {
      onError(err.message || 'Wallet ownership verification failed.')
    } finally {
      setVerifying(false)
    }
  }

  const handleRefreshTx = async (tx) => {
    try {
      const { data } = await api.post(`/blockchain/transactions/${tx.id}/refresh`)
      setSelectedTx(data)
      await loadBlockchainData()
      await onRefreshInstitution?.()
    } catch (err) {
      onError(err.message || 'Could not refresh transaction status.')
    }
  }

  const expectedChain = health?.expected_chain_id || 31337
  const networkWrong = connectedChainId != null && Number(connectedChainId) !== Number(expectedChain)

  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500">NETWORK CONNECTIVITY</span>
            <Activity className="h-4 w-4 text-indigo-600" />
          </div>
          <div className="flex items-center gap-2">
            <StatusBadge status={health?.status_label || 'DEGRADED'} />
            <span className="text-xs text-slate-600">
              {health?.network_name || 'local'} (Chain {expectedChain})
            </span>
          </div>
          <p className="font-mono text-[11px] text-slate-500 truncate">
            Contract: {health?.contract_address || 'Unconfigured'}
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500">INSTITUTION WALLET</span>
            <Wallet className="h-4 w-4 text-indigo-600" />
          </div>
          <p className="font-mono text-xs font-bold text-slate-900 break-all">
            {institution?.wallet_address || 'Not verified yet'}
          </p>
          <StatusBadge status={institution?.wallet_verified ? 'VERIFIED' : 'NOT_SUBMITTED'} />
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500">SMART CONTRACT AUTH</span>
            <ShieldCheck className="h-4 w-4 text-indigo-600" />
          </div>
          <StatusBadge
            status={
              institution?.blockchain_suspended
                ? 'SUSPENDED'
                : institution?.blockchain_authorized
                  ? 'AUTHORIZED'
                  : 'NOT_AUTHORIZED'
            }
          />
          <p className="text-[11px] text-slate-500">
            {institution?.blockchain_authorized
              ? 'Eligible to sign & register certificates on CertificateRegistry.'
              : 'Requires Super Admin on-chain authorizeInstitution() tx.'}
          </p>
        </div>
      </div>

      {networkWrong && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          Connected MetaMask network is Chain ID {connectedChainId}. Switch to Chain ID {expectedChain} before signing.
        </div>
      )}

      {/* Wallet Connection & Cryptographic Ownership Verification */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              {institution?.wallet_address && !isChangeMode
                ? 'Institutional Wallet Verified'
                : 'Associate & Verify Issuing Wallet'}
            </h3>
            <p className="text-xs text-slate-500">
              CertiChain never asks for private keys or recovery phrases. Ownership is proven by signing a single-use
              EIP-191 nonce challenge in MetaMask.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={handleConnectWallet}
              className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
            >
              <Wallet className="h-3.5 w-3.5" />
              {connectedWallet ? `Connected: ${connectedWallet.slice(0, 6)}...${connectedWallet.slice(-4)}` : 'Connect MetaMask'}
            </button>
            {institution?.wallet_address && !isChangeMode && (
              <button
                type="button"
                onClick={() => setIsChangeMode(true)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-2 text-xs font-semibold text-amber-900"
              >
                <KeyRound className="h-3.5 w-3.5" />
                Request Wallet Change
              </button>
            )}
          </div>
        </div>

        {(!institution?.wallet_verified || isChangeMode) && (
          <form onSubmit={handleVerifyOwnership} className="grid gap-3 border-t border-slate-100 pt-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold text-slate-700">Wallet Address (0x...)</label>
              <input
                type="text"
                required
                value={manualWalletInput}
                onChange={(e) => setManualWalletInput(e.target.value)}
                placeholder="0x..."
                className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 font-mono text-xs"
              />
            </div>
            {(isChangeMode || institution?.wallet_address) && (
              <div>
                <label className="block text-xs font-semibold text-slate-700">Wallet Change Reason *</label>
                <input
                  type="text"
                  required
                  minLength={5}
                  value={changeReason}
                  onChange={(e) => setChangeReason(e.target.value)}
                  placeholder="Reason for wallet rotation..."
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-xs"
                />
              </div>
            )}
            <div className="sm:col-span-2 flex gap-2">
              <button
                type="submit"
                disabled={verifying || institution?.status === 'SUSPENDED'}
                className="rounded-xl bg-indigo-600 px-5 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {verifying ? 'Awaiting MetaMask Signature...' : 'Sign & Verify Wallet Ownership'}
              </button>
              {isChangeMode && (
                <button
                  type="button"
                  onClick={() => setIsChangeMode(false)}
                  className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-700"
                >
                  Cancel
                </button>
              )}
            </div>
          </form>
        )}

        {wallets.length > 0 && (
          <div className="border-t border-slate-100 pt-4 space-y-2">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">{t('panels.instWalletHistory')}</h4>
            {wallets.map((w) => (
              <div key={w.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-50 px-3.5 py-2.5 text-xs">
                <div>
                  <span className="font-mono font-semibold text-slate-900">{w.wallet_address}</span>
                  {w.is_dev_wallet && (
                    <span className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-800">
                      DEV TEST ACCOUNT
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={w.blockchain_auth_status} />
                  {!w.is_active && <StatusBadge status="ARCHIVED" />}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Transaction History */}
      <div className="rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <h3 className="text-sm font-bold text-slate-900">{t('panels.instChainTxs')}</h3>
          <button
            type="button"
            onClick={loadBlockchainData}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
        {transactions.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={Wallet}
              title="No Blockchain Transactions Yet"
              description="Submitted wallet authorizations and certificate registrations appear here with live block confirmations."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Tx Hash</th>
                  <th className="px-4 py-3">Block</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {transactions.map((tx) => (
                  <tr key={tx.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-semibold text-slate-800">{tx.transaction_type}</td>
                    <td className="px-4 py-3 font-mono text-indigo-700">
                      {tx.tx_hash ? `${tx.tx_hash.slice(0, 14)}...${tx.tx_hash.slice(-6)}` : '—'}
                    </td>
                    <td className="px-4 py-3">{tx.block_number != null ? `#${tx.block_number}` : 'Pending'}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={tx.status} />
                    </td>
                    <td className="px-4 py-3 text-right space-x-1.5">
                      {(tx.status === 'SUBMITTED' || tx.status === 'CONFIRMING') && (
                        <button
                          type="button"
                          onClick={() => handleRefreshTx(tx)}
                          className="rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 font-semibold text-indigo-700"
                        >
                          Poll Receipt
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => setSelectedTx(tx)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 font-semibold text-slate-700 hover:bg-slate-100"
                      >
                        <Eye className="h-3.5 w-3.5" />
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <TransactionDetailsModal
        tx={selectedTx}
        explorerBaseUrl={health?.block_explorer_base_url || ''}
        onClose={() => setSelectedTx(null)}
      />
    </div>
  )
}
