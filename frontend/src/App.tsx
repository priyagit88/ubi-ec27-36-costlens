import type { ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router'
import { RequireAuth } from './auth/RequireAuth'
import { AccountPage } from './pages/AccountPage'
import { AnomaliesPage } from './pages/AnomaliesPage'
import { AssistantPage } from './pages/AssistantPage'
import { BudgetsPage } from './pages/BudgetsPage'
import { CostsPage } from './pages/CostsPage'
import { DashboardPage } from './pages/DashboardPage'
import { DataHealthPage } from './pages/DataHealthPage'
import { LoginPage } from './pages/LoginPage'

const protect = (page: ReactNode) => <RequireAuth>{page}</RequireAuth>

// Page routes. Pages wrapped in protect() need a login; new pages are added here as they are built.
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={protect(<DashboardPage />)} />
      <Route path="/costs" element={protect(<CostsPage />)} />
      <Route path="/anomalies" element={protect(<AnomaliesPage />)} />
      <Route path="/budgets" element={protect(<BudgetsPage />)} />
      <Route path="/data-health" element={protect(<DataHealthPage />)} />
      <Route path="/assistant" element={protect(<AssistantPage />)} />
      <Route path="/account" element={protect(<AccountPage />)} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
