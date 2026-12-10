import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import type { ReactElement } from 'react'
import { useAuth } from './auth'
import Layout from './components/Layout'
import AdminPage from './pages/AdminPage'
import CalendarPage from './pages/CalendarPage'
import ChatPage from './pages/ChatPage'
import LoginPage from './pages/LoginPage'
import SchedulePage from './pages/SchedulePage'

function Splash() {
  return (
    <div className="splash">
      <div className="splash-mark">智</div>
      <p>正在打开校小智…</p>
    </div>
  )
}

function Protected({ children }: { children: ReactElement }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <Splash />
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return children
}

function AdminOnly({ children }: { children: ReactElement }) {
  const { user } = useAuth()
  if (user?.role !== 'admin' && user?.role !== 'operator') return <Navigate to="/" replace />
  return children
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <Protected>
            <Layout />
          </Protected>
        }
      >
        <Route index element={<ChatPage />} />
        <Route path="calendar" element={<CalendarPage />} />
        <Route path="schedule" element={<SchedulePage />} />
        <Route
          path="admin"
          element={
            <AdminOnly>
              <AdminPage />
            </AdminOnly>
          }
        />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
