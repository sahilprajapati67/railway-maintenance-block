import { useQuery } from '@tanstack/react-query'
import { healthService } from '../services/healthService.js'

/**
 * Polls /api/v1/health every 60 seconds.
 * Returns { data, isLoading, isError } from TanStack Query.
 */
export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: healthService.getHealth,
    retry: false,
    staleTime: 60_000,
    refetchInterval: 60_000,
  })
}

/**
 * Checks /api/v1/ready (DB connectivity) on mount.
 * Not polled — call manually when needed.
 */
export function useReady() {
  return useQuery({
    queryKey: ['ready'],
    queryFn: healthService.getReady,
    retry: false,
    staleTime: 30_000,
  })
}
