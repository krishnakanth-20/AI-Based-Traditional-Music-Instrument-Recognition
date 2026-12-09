import { lazy, Suspense, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Avatar, Button, CssBaseline, Drawer, IconButton, ThemeProvider, createTheme } from '@mui/material'
import AddChartRounded from '@mui/icons-material/AddChartRounded'
import AdminPanelSettingsOutlined from '@mui/icons-material/AdminPanelSettingsOutlined'
import AutoStoriesOutlined from '@mui/icons-material/AutoStoriesOutlined'
import HistoryRounded from '@mui/icons-material/HistoryRounded'
import LibraryMusicOutlined from '@mui/icons-material/LibraryMusicOutlined'
import MenuRounded from '@mui/icons-material/MenuRounded'
import PersonOutlineRounded from '@mui/icons-material/PersonOutlineRounded'
import { BrowserRouter, Link, NavLink, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { AuthProvider, RequireAuth, useAuth } from './auth'
import { Account, Profile } from './Account'
import { Dashboard, HistoryPage } from './Workspace'
import { Brand, PageHeading, Pending } from './ui'
import './styles.css'

const AnalysisPage = lazy(() => import('./Analysis').then(({ AnalysisPage }) => ({ default: AnalysisPage })))
const LearningLayout = lazy(() => import('./Learning').then(({ LearningLayout }) => ({ default: LearningLayout })))
const InstrumentLibrary = lazy(() => import('./Learning').then(({ InstrumentLibrary }) => ({ default: InstrumentLibrary })))
const InstrumentLesson = lazy(() => import('./Learning').then(({ InstrumentLesson }) => ({ default: InstrumentLesson })))
const QuizStart = lazy(() => import('./Learning').then(({ QuizStart }) => ({ default: QuizStart })))
const QuizPage = lazy(() => import('./Learning').then(({ QuizPage }) => ({ default: QuizPage })))
const QuizHistory = lazy(() => import('./Learning').then(({ QuizHistory }) => ({ default: QuizHistory })))
const AdminDashboard = lazy(() => import('./Operations').then(({ AdminDashboard }) => ({ default: AdminDashboard })))
const ContributorDashboard = lazy(() => import('./Dataset').then(({ ContributorDashboard }) => ({ default: ContributorDashboard })))
const theme = createTheme({
  palette: {
    mode: 'dark', background: { default: '#111019', paper: '#1b1928' },
    primary: { main: '#bdabff', contrastText: '#21173f' },
    secondary: { main: '#64dac5', contrastText: '#102d28' },
    text: { primary: '#f1eef8', secondary: '#b1a9c2' },
    error: { main: '#ff9ea9' },
    divider: '#332e43',
  },
  typography: {
    fontFamily: '"Segoe UI", system-ui, sans-serif',
    h1: { fontSize: 'clamp(1.85rem, 5vw, 2.65rem)', fontWeight: 720, letterSpacing: '-.045em' },
    button: { fontWeight: 650, textTransform: 'none' },
  },
  shape: { borderRadius: 10 },
  components: { MuiButton: { defaultProps: { disableElevation: true } } },
})

const primary = [
  ['/', 'Analyze audio', AddChartRounded],
  ['/history', 'Analysis history', HistoryRounded],
]
const secondary = [
  ['/learn', 'Learning', AutoStoriesOutlined],
  ['/profile', 'Profile', PersonOutlineRounded],
]

function SideNav({ close }) {
  const { user } = useAuth()
  const items = (links) => links.map(([to, label, Icon]) => <NavLink
    key={to} end={to === '/'} to={to} onClick={close}>
    <Icon fontSize="small" /><span>{label}</span>
  </NavLink>)
  return <div className="side-content">
    <Brand />
    <nav aria-label="Main navigation" className="side-nav">
      <p>Workspace</p>
      {items(primary)}
      <p>Account</p>
      {items(secondary)}
      {(user.role === 'contributor' || user.role === 'admin') && <>
        <p>Operations</p>
        {items([['/contribute', 'Contributor workspace', LibraryMusicOutlined]])}
        {user.role === 'admin' && items([['/admin', 'Admin dashboard', AdminPanelSettingsOutlined]])}
      </>}
    </nav>
    <Link className="sidebar-user" to="/profile" onClick={close}>
      <Avatar>{user.full_name[0].toUpperCase()}</Avatar>
      <span><strong>{user.full_name}</strong><small className="capitalize">{user.role}</small></span>
    </Link>
  </div>
}

function Layout() {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  const { user } = useAuth()
  const section = pathname.startsWith('/analyses/') ? 'Analysis detail' : pathname.startsWith('/learn') ? 'Learning' : pathname === '/admin' ? 'Admin dashboard' : pathname === '/contribute' ? 'Contributor workspace' :
    [...primary, ...secondary].find(([path]) => path === pathname)?.[1] || 'Admin dashboard'
  useEffect(() => {
    window.scrollTo(0, 0)
    document.getElementById('main-content')?.focus()
  }, [pathname])
  return <div className="app-shell">
    <a className="skip-link" href="#main-content">Skip to content</a>
    <aside className="sidebar"><SideNav /></aside>
    <Drawer className="mobile-drawer" open={open} onClose={() => setOpen(false)}>
      <SideNav close={() => setOpen(false)} />
    </Drawer>
    <div className="shell-body">
      <header className="topbar">
        <div className="topbar-left">
          <IconButton className="mobile-menu" aria-label="Open navigation" onClick={() => setOpen(true)}><MenuRounded /></IconButton>
          <span className="topbar-parent">Workspace</span><span className="topbar-slash" aria-hidden="true">/</span><strong>{section}</strong>
        </div>
        <Link className="topbar-profile" to="/profile" aria-label="Open profile">
          <Avatar>{user.full_name[0].toUpperCase()}</Avatar>
        </Link>
      </header>
      <main id="main-content" tabIndex={-1} className="content">
        <Suspense fallback={<Pending message="Loading workspace..." />}><Outlet /></Suspense>
      </main>
    </div>
  </div>
}

function App() {
  return <Routes>
    {[['login', 'login'], ['register', 'register'], ['forgot-password', 'forgot'],
      ['reset-password', 'reset'], ['verify-email', 'verify']].map(([path, mode]) =>
      <Route key={path} path={path} element={<Account key={mode} mode={mode} />} />)}
    <Route element={<RequireAuth />}>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/analyses/:id" element={<AnalysisPage />} />
        <Route path="/profile" element={<Profile />} />
        <Route path="/learn" element={<LearningLayout />}>
          <Route index element={<InstrumentLibrary />} />
          <Route path="instruments/:slug" element={<InstrumentLesson />} />
          <Route path="quiz" element={<QuizStart />} />
          <Route path="quiz/:id" element={<QuizPage />} />
          <Route path="history" element={<QuizHistory />} />
        </Route>
        <Route element={<RequireAuth roles={['admin', 'contributor']} />}>
          <Route path="/contribute" element={<ContributorDashboard />} />
        </Route>
        <Route element={<RequireAuth role="admin" />}>
          <Route path="/admin" element={<AdminDashboard />} />
        </Route>
      </Route>
    </Route>
    <Route path="*" element={<main className="not-found"><PageHeading title="Page not found"
      action={<Button component={Link} to="/">Return to Raga Studio</Button>} /></main>} />
  </Routes>
}

createRoot(document.getElementById('root')).render(
  <ThemeProvider theme={theme}><CssBaseline />
    <BrowserRouter><AuthProvider><App /></AuthProvider></BrowserRouter>
  </ThemeProvider>,
)

