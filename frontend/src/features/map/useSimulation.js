import { useCallback, useEffect, useRef, useState } from 'react'
import { apiFetch } from '../../lib/apiClient.js'
import { getStoredToken, getStoredUser } from '../../lib/authStore.js'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

export default function useSimulation() {
  const [connected, setConnected] = useState(false)
  const [stale, setStale] = useState(false)
  const [snapshots, setSnapshots] = useState([])
  const [simulationState, setSimulationState] = useState(null)
  const [scenarios, setScenarios] = useState([])
  const [scenarioNameError, setScenarioNameError] = useState('')
  const [alertEvents, setAlertEvents] = useState([])
  const [alertCount, setAlertCount] = useState(0)
  const socketRef = useRef(null)
  const reconnectRef = useRef(null)
  const attemptRef = useRef(0)

  const connect = useCallback(() => {
    const token = getStoredToken()
    if (!token) return
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsBase = API_BASE
      ? API_BASE.replace(/^http/, 'ws')
      : `${protocol}//${window.location.host}`
    const socket = new WebSocket(`${wsBase}/api/v1/ws/operations?token=${encodeURIComponent(token)}`)
    socketRef.current = socket

    socket.onopen = () => {
      attemptRef.current = 0
      setConnected(true)
      setStale(false)
    }
    socket.onmessage = (event) => {
      const payload = JSON.parse(event.data)
      if (payload.event === 'alert' && payload.alert) {
        setAlertEvents((current) => [...current, payload.alert])
        return
      }
      if (payload.event && payload.event !== 'snapshot') return
      setSnapshots(payload.trains ?? [])
      setSimulationState((current) => ({
        ...(current ?? {}),
        simulation_time: payload.simulation_time,
        data_status: payload.data_status,
        status: current?.status ?? 'RUNNING',
      }))
    }
    socket.onclose = () => {
      setConnected(false)
      setStale(true)
      const delay = Math.min(1000 * 2 ** attemptRef.current, 30000)
      attemptRef.current += 1
      reconnectRef.current = window.setTimeout(connect, delay)
    }
    socket.onerror = () => socket.close()
  }, [])

  useEffect(() => {
    connect()
    return () => {
      if (reconnectRef.current) window.clearTimeout(reconnectRef.current)
      socketRef.current?.close()
    }
  }, [connect])

  useEffect(() => {
    apiFetch('/api/v1/simulation/state')
      .then(setSimulationState)
      .catch(() => setSimulationState(null))
  }, [])

  useEffect(() => {
    apiFetch('/api/v1/simulation/scenarios')
      .then((response) => setScenarios(response.items ?? []))
      .catch((error) => {
        setScenarios([])
        setScenarioNameError(error.message || 'Scenario names could not be loaded.')
      })
  }, [])

  const refreshState = useCallback(async () => {
    const state = await apiFetch('/api/v1/simulation/state')
    setSimulationState(state)
    return state
  }, [])

  const start = useCallback(async () => {
    const state = await apiFetch('/api/v1/simulation/start', { method: 'POST' })
    setSimulationState(state)
  }, [])
  const pause = useCallback(async () => {
    const state = await apiFetch('/api/v1/simulation/pause', { method: 'POST' })
    setSimulationState(state)
  }, [])
  const reset = useCallback(async () => {
    const state = await apiFetch('/api/v1/simulation/reset', { method: 'POST' })
    setSimulationState(state)
  }, [])
  const setSpeed = useCallback(async (speed_multiplier) => {
    const state = await apiFetch('/api/v1/simulation/speed', {
      method: 'PATCH',
      body: JSON.stringify({ speed_multiplier }),
    })
    setSimulationState(state)
  }, [])
  const seek = useCallback(async (simulation_time) => {
    const state = await apiFetch('/api/v1/simulation/seek', {
      method: 'POST',
      body: JSON.stringify({ simulation_time }),
    })
    setSimulationState(state)
  }, [])

  return {
    connected,
    stale,
    snapshots,
    simulationState,
    userRole: getStoredUser()?.role,
    scenarioNameError,
    scenarioName: scenarios.find(
      (scenario) => String(scenario.id) === String(simulationState?.scenario_id),
    )?.name ?? null,
    alertEvents,
    alertCount,
    setAlertCount,
    refreshState,
    start,
    pause,
    reset,
    setSpeed,
    seek,
  }
}
