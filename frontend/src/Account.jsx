import { useState } from 'react'
import { Alert, Button, TextField, Typography } from '@mui/material'
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from './auth'
import { errorMessage, publicApi } from './api'
import { Brand, PageHeading } from './ui'
import { dateTime } from './format'

const copy = {
  login: ['Welcome back', 'Sign in to analyze recordings and revisit your results.'],
  register: ['Create an account', 'Save recordings and keep your instrument analyses in one place.'],
  forgot: ['Forgot your password?', 'Enter your email to request a password reset code.'],
  reset: ['Reset your password', 'Enter the code from your email and choose a new password.'],
  verify: ['Verify your email', 'Request a verification code or enter the code you received.'],
}

export function Account({ mode }) {
  const { user, login, notice, reloadProfile, logout } = useAuth()
  const [params] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [title, description] = copy[mode]
  const [resetDone, setResetDone] = useState(false)

  async function submit(event, action = mode) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    setMessage('')
    try {
      if (action === 'login') {
        await login(fields)
        navigate(location.state?.from || '/', { replace: true })
      } else if (action === 'register') {
        await publicApi.post('/api/auth/register', fields)
        navigate('/login', { replace: true, state: {
          from: location.state?.from, message: 'Account created. Sign in to start analyzing.',
        } })
      } else if (action === 'forgot' || action === 'send') {
        await publicApi.post('/api/auth/' + (action === 'send' ? 'request-verification' : 'forgot-password'), fields)
        setMessage('If the account is eligible, a code will be sent.')
      } else if (action === 'reset') {
        await publicApi.post('/api/auth/reset-password', fields)
        await logout()
        setResetDone(true)
        setMessage('Password reset. Sign in with your new password.')
      } else {
        await publicApi.post('/api/auth/verify-email', fields)
        await reloadProfile()
        setMessage('Your email address is verified.')
      }
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  if (user && ['login', 'register'].includes(mode)) {
    return <Navigate to={location.state?.from || '/'} replace />
  }

  const email = <TextField name="email" label="Email address" type="email" required
    autoComplete="email" defaultValue={user?.email || ''} fullWidth />
  const token = <TextField name="token" label={mode === 'reset' ? 'Reset code' : 'Verification code'}
    autoComplete="one-time-code" defaultValue={params.get('token') || ''} required fullWidth />

  return <main className="account-layout">
    <div className="account-art" aria-hidden="true">
      <div className="account-pattern" />
      <GraphicMotif />
      <div className="account-caption">A workspace for<br /><strong>Indian instrument analysis.</strong></div>
    </div>
    <section className="account-main">
      <Brand />
      <div className="account-box">
        <Typography variant="h1">{title}</Typography>
        <p className="muted">{description}</p>
        {(notice && mode === 'login') && <Alert severity="info">{notice}</Alert>}
        {location.state?.message && <Alert severity="success">{location.state.message}</Alert>}
        {message && <Alert severity="success">{message}</Alert>}
        {error && <Alert severity="error">{error}</Alert>}
        {mode === 'verify' && <form className="account-form" onSubmit={(event) => submit(event, 'send')}>
          {email}
          <Button type="submit" variant="outlined" disabled={busy}>Send verification code</Button>
        </form>}
        {!resetDone && <form className="account-form" onSubmit={submit}>
          {mode === 'register' && <TextField name="full_name" label="Full name" required autoComplete="name" fullWidth
            slotProps={{ htmlInput: { maxLength: 120 } }} />}
          {['login', 'register', 'forgot'].includes(mode) && email}
          {['verify', 'reset'].includes(mode) && token}
          {['login', 'register', 'reset'].includes(mode) && <TextField
            name={mode === 'reset' ? 'new_password' : 'password'}
            label={mode === 'reset' ? 'New password' : 'Password'} type="password" required fullWidth
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            helperText={mode !== 'login' ? 'Use at least 12 characters.' : undefined}
            slotProps={{ htmlInput: { minLength: mode === 'login' ? 1 : 12, maxLength: 128 } }} />}
          {mode === 'login' && <Link className="account-shortcut" to="/forgot-password">Forgot password?</Link>}
          <Button type="submit" variant="contained" size="large" disabled={busy}>
            {{ login: 'Sign in', register: 'Create account', forgot: 'Send reset code', reset: 'Reset password', verify: 'Verify email' }[mode]}
          </Button>
        </form>}
        <div className="account-links">
          {mode === 'login' ? <>New to Raga Studio? <Link to="/register" state={{ from: location.state?.from }}>Create an account</Link></>
            : <Link to={user ? '/profile' : '/login'} state={{ from: location.state?.from }}>
              {user ? 'Back to profile' : 'Back to sign in'}
            </Link>}
          {mode === 'forgot' && <Link to="/reset-password">Already have a code?</Link>}
        </div>
      </div>
    </section>
  </main>
}

export function GraphicMotif() {
  return <div className="signal-motif" aria-hidden="true">
    {Array.from({ length: 49 }, (_, index) => {
      const height = 8 + 94 * Math.abs(Math.sin(index * 0.69)) * Math.sin(Math.PI * index / 48) ** 1.3
      return <span key={index} style={{ height: height + '%' }} />
    })}
  </div>
}

export function Profile() {
  const { user, logout } = useAuth()
  return <>
    <PageHeading title="Profile" description="Manage your account and email verification." />
    <section className="panel profile-panel">
      <div className="profile-avatar" aria-hidden="true">{user.full_name[0].toUpperCase()}</div>
      <h2>{user.full_name}</h2>
      <dl className="profile-fields">
        <div><dt>Email</dt><dd>{user.email}</dd></div>
        <div><dt>Role</dt><dd className="capitalize">{user.role}</dd></div>
        <div><dt>Verification</dt><dd>{user.is_verified ? 'Verified' : 'Unverified'}</dd></div>
        <div><dt>Member since</dt><dd>{dateTime(user.created_at)}</dd></div>
      </dl>
      <div className="button-row">
        {!user.is_verified && <Button component={Link} to="/verify-email" variant="contained">Verify email</Button>}
        <Button variant="outlined" onClick={logout}>Sign out</Button>
      </div>
    </section>
  </>
}
