import { createBrowserRouter } from 'react-router-dom'

import Shell from '../components/layout/Shell.jsx'
import DashboardPage from '../features/dashboard/DashboardPage.jsx'
import LiveOperationsPage from '../features/map/LiveOperationsPage.jsx'
import MaintenancePage from '../features/maintenance/MaintenancePage.jsx'
import PrioritisationPage from '../features/prioritisation/PrioritisationPage.jsx'
import SchedulingPage from '../features/scheduling/SchedulingPage.jsx'
import ConflictsPage from '../features/conflicts/ConflictsPage.jsx'
import ApprovalsPage from '../features/approvals/ApprovalsPage.jsx'
import ReportsPage from '../features/reports/ReportsPage.jsx'
import DataSimulationPage from '../features/data-simulation/DataSimulationPage.jsx'
import SettingsPage from '../features/settings/SettingsPage.jsx'
import LoginPage from '../features/auth/LoginPage.jsx'
import ProtectedRoute from '../features/auth/ProtectedRoute.jsx'

export const router = createBrowserRouter([
  {
    path: '/login',
    element: <LoginPage />,
  },
  {
    path: '/',
    element: <ProtectedRoute><Shell /></ProtectedRoute>,
    children: [
      { index: true,                element: <DashboardPage /> },
      { path: 'operations',         element: <LiveOperationsPage /> },
      { path: 'maintenance',        element: <MaintenancePage /> },
      { path: 'prioritisation',     element: <PrioritisationPage /> },
      { path: 'scheduling',         element: <SchedulingPage /> },
      { path: 'conflicts',          element: <ConflictsPage /> },
      { path: 'approvals',          element: <ApprovalsPage /> },
      { path: 'reports',            element: <ReportsPage /> },
      { path: 'data-simulation',    element: <DataSimulationPage /> },
      { path: 'settings',           element: <SettingsPage /> },
    ],
  },
])
