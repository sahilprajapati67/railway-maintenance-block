import { useQuery } from '@tanstack/react-query'
import { dashboardService } from '../services/dashboardService.js'

export function useDashboardCorridors() {
  return useQuery({
    queryKey: ['dashboard', 'corridors'],
    queryFn: dashboardService.getCorridors,
  })
}

export function useDashboardSummary(corridorId) {
  return useQuery({
    queryKey: ['dashboard', 'summary', corridorId],
    queryFn: () => dashboardService.getSummary(corridorId),
    enabled: Boolean(corridorId),
  })
}

export function useScenarioServiceDate() {
  return useQuery({
    queryKey: ['simulation', 'scenario-service-date'],
    queryFn: async () => {
      const summary = await dashboardService.getSummary()
      return summary.date ?? null
    },
  })
}

export function useDashboardMap(corridorId) {
  return useQuery({
    queryKey: ['dashboard', 'map', corridorId],
    queryFn: () => dashboardService.getMap(corridorId),
    enabled: Boolean(corridorId),
  })
}

export function useDashboardAlerts(corridorId) {
  return useQuery({
    queryKey: ['dashboard', 'alerts', corridorId],
    queryFn: () => dashboardService.getAlerts(corridorId),
    enabled: Boolean(corridorId),
  })
}

export function useDashboardActivity() {
  return useQuery({
    queryKey: ['dashboard', 'activity'],
    queryFn: dashboardService.getActivity,
  })
}

export function useDashboardFallbackTasks(enabled) {
  return useQuery({
    queryKey: ['dashboard', 'fallback-priority-tasks'],
    queryFn: async () => {
      const [tasks, priorities] = await Promise.all([
        dashboardService.getOpenTasks(),
        dashboardService.getPriorityResults(),
      ])
      return { tasks: tasks.items ?? [], priorities: priorities.items ?? [] }
    },
    enabled,
  })
}
