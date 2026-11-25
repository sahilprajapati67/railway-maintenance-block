import { Suspense } from 'react'
import { createBrowserRouter, Navigate } from 'react-router-dom'
import RouteLoadingFallback from '../components/ui/RouteLoadingFallback.jsx'
import {
  ApprovalsPage,
  ConflictsPage,
  DashboardPage,
  DataSimulationPage,
  DemoPage,
  LandingPage,
  LiveOperationsPage,
  LoginPage,
  MaintenancePage,
  PrioritisationPage,
  ProtectedRoute,
  ReportsPage,
  SchedulingPage,
  SettingsPage,
  Shell,
} from './lazyPages.js'

function load(element) {
  return <Suspense fallback={<RouteLoadingFallback />}>{element}</Suspense>
}

export const router = createBrowserRouter([
  {
    path: '/',
    element: load(<LandingPage />),
  },
  {
    path: '/login',
    element: load(<LoginPage />),
  },
  {
    path: '/demo',
    element: load(<DemoPage />),
  },
  {
    element: load(<ProtectedRoute>{load(<Shell />)}</ProtectedRoute>),
    children: [
      { path: 'dashboard',          element: load(<DashboardPage />) },
      { path: 'operations',         element: load(<LiveOperationsPage />) },
      { path: 'maintenance',        element: load(<MaintenancePage />) },
      { path: 'prioritisation',     element: load(<PrioritisationPage />) },
      { path: 'scheduling',         element: load(<SchedulingPage />) },
      { path: 'conflicts',          element: load(<ConflictsPage />) },
      { path: 'approvals',          element: load(<ApprovalsPage />) },
      { path: 'reports',            element: load(<ReportsPage />) },
      { path: 'data-simulation',    element: load(<DataSimulationPage />) },
      { path: 'settings',           element: load(<SettingsPage />) },
      { path: '*',                  element: <Navigate to="/dashboard" replace /> },
    ],
  },
], {
  future: {
    v7_startTransition: true,
    v7_relativeSplatPath: true,
  },
})
