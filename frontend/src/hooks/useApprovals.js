import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { approvalService } from '../services/approvalService.js'

export function useApprovalQueue({ status = 'SUBMITTED', page = 1, pageSize = 20 } = {}) {
  return useQuery({
    queryKey: ['approvals', 'queue', { status, page, pageSize }],
    queryFn: () => approvalService.getQueue({ status, page, pageSize }),
  })
}

export function useApprovalDetail(approvalId) {
  return useQuery({
    queryKey: ['approvals', 'detail', approvalId],
    queryFn: () => approvalService.getApproval(approvalId),
    enabled: Boolean(approvalId),
  })
}

export function useRunApprovalHistory(runId) {
  return useQuery({
    queryKey: ['approvals', 'history', runId],
    queryFn: () => approvalService.getRunApprovals(runId),
    enabled: Boolean(runId),
  })
}

export function useRunAuditLogs(runId, enabled = true) {
  return useQuery({
    queryKey: ['approvals', 'audit', runId],
    queryFn: async () => {
      try {
        const response = await approvalService.getRunAuditLogs(runId)
        return response?.items ?? []
      } catch (err) {
        // If forbidden (e.g. non-admin/planner) or missing, return empty array gracefully
        if (err?.status === 403 || err?.status === 404) {
          return []
        }
        throw err
      }
    },
    enabled: Boolean(runId && enabled),
  })
}

export function useDecideApproval() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: approvalService.decideApproval,
    onSuccess: (data, variables) => {
      queryClient.invalidateQueries({ queryKey: ['approvals'] })
      if (variables?.scheduleRunId) {
        queryClient.invalidateQueries({
          queryKey: ['scheduling', 'run', variables.scheduleRunId],
        })
      }
    },
  })
}
