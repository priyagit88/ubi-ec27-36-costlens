import { useEffect } from 'react'
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router'
import { RequireAuth } from './auth/RequireAuth'
import { AppHeader } from './components/AppHeader'
import { AssistantProvider } from './components/assistant/AssistantProvider'
import { AccountPage } from './pages/AccountPage'
import { AnomaliesPage } from './pages/AnomaliesPage'
import { ApprovalsPage } from './pages/ApprovalsPage'
import { AssistantPage } from './pages/AssistantPage'
import { BudgetsPage } from './pages/BudgetsPage'
import { CostsPage } from './pages/CostsPage'
import { DashboardPage } from './pages/DashboardPage'
import { DataHealthPage } from './pages/DataHealthPage'
import { LoginPage } from './pages/LoginPage'
import { OptimisationPage } from './pages/OptimisationPage'

// One header for every logged-in page. It stays mounted while only the page below it changes, so the
// nav pill glides between tabs instead of the whole bar being rebuilt on each click.
function AppShell() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  return (
    <RequireAuth>
      <AppHeader />
      <AssistantProvider>
        <Outlet />
      </AssistantProvider>
    </RequireAuth>
  )
}

// Page routes. Pages under AppShell need a login; new pages are added there as they are built.
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<AppShell />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/costs" element={<CostsPage />} />
        <Route path="/anomalies" element={<AnomaliesPage />} />
        <Route path="/optimisation" element={<OptimisationPage />} />
        <Route path="/approvals" element={<ApprovalsPage />} />
        <Route path="/budgets" element={<BudgetsPage />} />
        <Route path="/data-health" element={<DataHealthPage />} />
        <Route path="/assistant" element={<AssistantPage />} />
        <Route path="/account" element={<AccountPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
