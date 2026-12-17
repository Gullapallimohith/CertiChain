import { useState } from 'react'
import { Link } from 'react-router-dom'
import { UserPlus, AlertCircle, CheckCircle2 } from 'lucide-react'
import api from '../services/api'

export default function RegisterPage() {
  const [form, setForm] = useState({
    fullName: '',
    email: '',
    role: 'STUDENT',
    password: '',
    confirmPassword: '',
  })
  const [notice, setNotice] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setNotice(null)
    if (form.password.length < 8) {
      setNotice({ type: 'error', text: 'Password must be at least 8 characters long.' })
      return
    }
    if (!/[A-Za-z]/.test(form.password) || !/\d/.test(form.password)) {
      setNotice({ type: 'error', text: 'Password must include at least one letter and one digit.' })
      return
    }
    if (form.password !== form.confirmPassword) {
      setNotice({ type: 'error', text: 'Passwords do not match.' })
      return
    }

    setSubmitting(true)
    try {
      await api.post('/auth/register', {
        full_name: form.fullName.trim(),
        email: form.email.trim(),
        role: form.role,
        password: form.password,
      })
      setNotice({
        type: 'success',
        text: 'Account created successfully in PostgreSQL. You can now sign in.',
      })
      setForm((f) => ({ ...f, password: '', confirmPassword: '' }))
    } catch (err) {
      setNotice({
        type: 'error',
        text: err.message || 'Registration failed.',
      })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="mx-auto max-w-xl px-4 py-12 sm:px-6">
      <form
        onSubmit={handleSubmit}
        className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8 space-y-5"
      >
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
            <UserPlus className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Create Student or Employer Account</h1>
            <p className="text-xs text-slate-500">
              Representing an educational institution?{' '}
              <Link to="/register-institution" className="font-semibold text-indigo-600 underline">
                Use Institution Onboarding
              </Link>
            </p>
          </div>
        </div>

        {notice && (
          <div
            className={`flex items-start gap-2.5 rounded-xl border p-3.5 text-xs ${
              notice.type === 'error'
                ? 'border-rose-200 bg-rose-50 text-rose-800'
                : 'border-emerald-200 bg-emerald-50 text-emerald-900'
            }`}
          >
            {notice.type === 'success' ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            ) : (
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            )}
            <span>{notice.text}</span>
          </div>
        )}

        <div>
          <label className="block text-xs font-semibold text-slate-700">Account Role</label>
          <div className="mt-1.5 grid grid-cols-2 gap-3">
            {[
              { value: 'STUDENT', title: 'Student', desc: 'Download & submit legacy certs' },
              { value: 'EMPLOYER', title: 'Employer / Verifier', desc: 'Track verification history & consent' },
            ].map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => setForm((f) => ({ ...f, role: opt.value }))}
                className={`rounded-xl border p-3 text-left transition ${
                  form.role === opt.value
                    ? 'border-indigo-500 bg-indigo-50/70 ring-1 ring-indigo-500'
                    : 'border-slate-200 hover:bg-slate-50'
                }`}
              >
                <p className="text-sm font-semibold text-slate-900">{opt.title}</p>
                <p className="mt-0.5 text-[11px] text-slate-500">{opt.desc}</p>
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700">Full Name</label>
          <input
            type="text"
            required
            value={form.fullName}
            onChange={(e) => setForm((f) => ({ ...f, fullName: e.target.value }))}
            placeholder="Ananya Sharma"
            className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-indigo-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700">Email Address</label>
          <input
            type="email"
            required
            value={form.email}
            onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
            placeholder="ananya@example.com"
            className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-indigo-500"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-semibold text-slate-700">Password</label>
            <input
              type="password"
              required
              value={form.password}
              onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
              placeholder="Min 8 chars (letter + digit)"
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-indigo-500"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700">Confirm Password</label>
            <input
              type="password"
              required
              value={form.confirmPassword}
              onChange={(e) => setForm((f) => ({ ...f, confirmPassword: e.target.value }))}
              placeholder="Repeat password"
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-indigo-500"
            />
          </div>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-xl bg-indigo-600 py-3 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {submitting ? 'Creating Account...' : 'Create Account'}
        </button>

        <p className="text-center text-xs text-slate-500">
          Already registered?{' '}
          <Link to="/login" className="font-semibold text-indigo-600 hover:underline">
            Sign in here
          </Link>
        </p>
      </form>
    </div>
  )
}
