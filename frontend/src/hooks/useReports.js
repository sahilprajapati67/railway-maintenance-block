import { useQuery } from '@tanstack/react-query'
import { reportsService } from '../services/reportsService.js'

export function useReportSummary() {
  return useQuery({
    queryKey: ['reports', 'summary'],
    queryFn: reportsService.getSummary,
  })
}

export function useReportRuns() {
  return useQuery({
    queryKey: ['reports', 'runs'],
    queryFn: reportsService.getRuns,
  })
}

export function useReportRunMetrics(runId) {
  return useQuery({
    queryKey: ['reports', 'run-metrics', runId],
    queryFn: () => reportsService.getRunMetrics(runId),
    enabled: Boolean(runId),
  })
}