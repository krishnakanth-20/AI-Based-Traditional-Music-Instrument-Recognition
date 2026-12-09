import { createContext, useContext, useEffect, useState } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { api, onSessionEnd, signIn, signOut } from './api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [notice, setNotice] = useState('')
  useEffect(() => onSessionEnd((message) => {
    setUser(null)
    setNotice(message || '')
  }), [])

  async function login(credentials) {
    setNotice('')
    setUser(await signIn(credentials))
  }

  async function logout() {
    try {
      await signOut()
    } catch {
      setNotice('Signed out on this device. The server could not confirm revocation.')
    }
  }

  async function reloadProfile() {
    if (user) setUser((await api.get('/api/auth/me')).data)
  }

  return <AuthContext.Provider value={{ user, notice, login, logout, reloadProfile }}>
    {children}
  </AuthContext.Provider>
}

export function useAuth() {
  return useContext(AuthContext)
}

export function RequireAuth({ roles, role }) {
  const { user } = useAuth()
  const location = useLocation()
  const allowed = roles || (role ? [role] : null)
  if (!user) return <Navigate replace to="/login" state={{ from: location.pathname }} />
  if (allowed && !allowed.includes(user.role)) return <Navigate replace to="/" />
  return <Outlet />
}
