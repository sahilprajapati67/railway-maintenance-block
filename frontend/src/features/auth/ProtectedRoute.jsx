import { Navigate } from 'react-router-dom'
import { getStoredToken } from '../../lib/authStore.js'

export default function ProtectedRoute({ children }) {
  return getStoredToken() ? children : <Navigate to="/login" replace />
}
