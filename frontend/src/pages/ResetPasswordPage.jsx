import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Lock, CheckCircle2 } from 'lucide-react'
import api from '../services/api'

export default function ResetPasswordPage() {
  const [params] = useSearchParams()
  const [token, setToken] = useState(() => params.get('token') || '')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setMessage('')
    if (newPassword !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }
    setSubmitting(true)
    try {
      const { data } = await api.post('/auth/reset-password', {
        token: token.trim(),
        new_password: newPassword,
      })
      setMessage(data.message || 'Password updated cleanly.')
    } catch (err) {
      setError(err.message || 'Invalid or expired reset token.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="mx-auto max-w-md px-4 py-16">
      <form onSubmit={handleSubmit} className="rounded-3xl border border-slate-200 bg-white p-7 shadow-sm space-y-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Set New Password</h1>
          <p className="mt-1 text-xs text-slate-500">
            Requires at least 8 characters with uppercase, lowercase, and a digit.
          </p>
        </div>
        {error && <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">{error}</div>}
        {message && (
          <div className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p>{message}</p>
              <Link to="/login" className="mt-1 inline-block font-bold text-indigo-700 underline">
                Proceed to Sign In
              </Link>
            </div>
          </div>
        )}

        <div>
          <label className="block text-xs font-semibold text-slate-700">Reset Token *</label>
          <input
            type="text"
            required
            value={token}
            onChange={(e) => setToken(e.target.value)}
            className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-xs"
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700">New Password *</label>
          <div className="relative mt-1">
            <Lock className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="password"
              required
              minLength={8}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-300 py-2 pl-9 pr-3 text-xs"
            />
          </div>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700">Confirm New Password *</label>
          <input
            type="password"
            required
            minLength={8}
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
          />
        </div>
        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-xl bg-indigo-600 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {submitting ? 'Updating...' : 'Reset Password'}
        </button>
      </form>
    </div>
  )
}
