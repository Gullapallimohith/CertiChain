import { useState } from 'react'
import { Check, Copy, ExternalLink, Blocks, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import StatusBadge from '../common/StatusBadge'

function CopyButton({ value }) {
  const { t } = useTranslation('common')
  const [copied, setCopied] = useState(false)
  if (!value) return null
  return (
    <button
      type="button"
      onClick={() => {
        navigator.clipboard?.writeText(String(value))
        setCopied(true)
        setTimeout(() => setCopied(false), 1500)
      }}
      className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-600 hover:bg-slate-50"
      title={t('actions.copy')}
    >
      {copied ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
      {copied ? t('actions.copied') : t('actions.copy')}
    </button>
  )
}

export default function TransactionDetailsModal({ tx, explorerBaseUrl = '', onClose }) {
  const { t } = useTranslation(['dashboards', 'common'])
  if (!tx) return null

  const explorerTxUrl =
    explorerBaseUrl && Number(tx.chain_id) !== 31337 && tx.tx_hash
      ? `${explorerBaseUrl.replace(/\/$/, '')}/tx/${tx.tx_hash}`
      : null

  const rows = [
    { label: 'Transaction Hash', value: tx.tx_hash || 'Not submitted yet', copy: tx.tx_hash, mono: true },
    { label: 'Transaction Type', value: tx.transaction_type },
    { label: 'Network / Chain ID', value: `${tx.network_name || 'local'} (Chain ID ${tx.chain_id})` },
    { label: 'Contract Address', value: tx.contract_address, copy: tx.contract_address, mono: true },
    { label: 'Sender Wallet', value: tx.sender_wallet, copy: tx.sender_wallet, mono: true },
    { label: 'Block Number', value: tx.block_number != null ? String(tx.block_number) : 'Pending inclusion' },
    {
      label: 'Confirmations',
      value: `${tx.confirmation_count ?? 0} / ${tx.required_confirmations ?? 1}`,
    },
    { label: 'Gas Used', value: tx.gas_used != null ? `${tx.gas_used.toLocaleString()} gas units` : 'Pending' },
    {
      label: 'Submitted At',
      value: tx.submitted_at ? new Date(tx.submitted_at).toLocaleString() : 'N/A',
    },
    {
      label: 'Confirmed At',
      value: tx.confirmed_at ? new Date(tx.confirmed_at).toLocaleString() : 'Awaiting confirmation',
    },
  ]

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
      <div className="w-full max-w-2xl overflow-hidden rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
              <Blocks className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900">{t('panels.txModalTitle')}</h3>
              <p className="text-xs text-slate-500">{t('panels.txModalSubtitle')}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <StatusBadge status={tx.status} />
            <button
              type="button"
              onClick={onClose}
              aria-label="Close transaction modal"
              className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        <div className="max-h-[75vh] overflow-y-auto p-6 space-y-3">
          {tx.failure_reason && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
              <strong>Sanitized Failure Reason:</strong> {tx.failure_reason}
            </div>
          )}

          <dl className="divide-y divide-slate-100 rounded-xl border border-slate-200 bg-slate-50/70">
            {rows.map((item) => (
              <div key={item.label} className="flex flex-col gap-1 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                <dt className="text-xs font-medium text-slate-500">{item.label}</dt>
                <dd className="flex items-center gap-2 text-xs text-slate-900">
                  <span className={`${item.mono ? 'font-mono break-all' : 'font-semibold'}`}>{item.value}</span>
                  {item.copy && <CopyButton value={item.copy} />}
                </dd>
              </div>
            ))}
          </dl>

          {explorerTxUrl ? (
            <a
              href={explorerTxUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-600 hover:underline"
            >
              {t('panels.txExplorerBtn')}
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          ) : (
            <p className="text-[11px] text-slate-500">
              Local Ethereum node (Chain ID {tx.chain_id}): transaction fields above are queried directly from the local RPC node without external explorer links.
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
