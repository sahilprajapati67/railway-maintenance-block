import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { schedulingService } from '../services/schedulingService.js'

export function useSchedulingCorridors() {
  return useQuery({
    queryKey: ['scheduling', 'corridors'],
    queryFn: schedulingService.getCorridors,
  })
}

export function useSchedulingReferences(corridorId) {
  return useQuery({
    queryKey: ['scheduling', 'references', corridorId],
    queryFn: async () => {
      const [sections, departments, resources, trainRuns, tasks, priorityResults] = await Promise.all([
        schedulingService.getSections(corridorId),
        schedulingService.getDepartments(),
        schedulingService.getResources(),
        schedulingService.getTrainRuns(corridorId),
        schedulingService.getTasks(),
        schedulingService.getPriorityResults(),
      ])
      return {
        sections: sections.items,
        departments: departments.items,
        resources: resources.items,
        trainRuns: trainRuns.items,
        tasks: tasks.items,
        priorityResults: priorityResults.items,
      }
    },
    enabled: Boolean(corridorId),
  })
}

export function useSchedulingHistory(corridorId, includeAll = false) {
  return useQuery({
    queryKey: ['scheduling', 'runs', corridorId],
    queryFn: () => schedulingService.getRuns(corridorId),
    enabled: Boolean(corridorId || includeAll),
  })
}

export function useScheduleRun(runId) {
  return useQuery({
    queryKey: ['scheduling', 'run', runId],
    queryFn: () => schedulingService.getRun(runId),
    enabled: Boolean(runId),
  })
}

export function useScheduleTimeline(runId, enabled) {
  return useQuery({
    queryKey: ['scheduling', 'timeline', runId],
    queryFn: () => schedulingService.getTimeline(runId),
    enabled: Boolean(runId && enabled),
  })
}

export function useScheduleAssignments(runId, enabled) {
  return useQuery({
    queryKey: ['scheduling', 'assignments', runId],
    queryFn: () => schedulingService.getAssignments(runId),
    enabled: Boolean(runId && enabled),
  })
}

export function useScheduleUnassigned(runId) {
  return useQuery({
    queryKey: ['scheduling', 'unassigned', runId],
    queryFn: () => schedulingService.getUnassigned(runId),
    enabled: Boolean(runId),
  })
}

export function useScheduleConflicts(runId, filters = {}) {
  return useQuery({
    queryKey: ['scheduling', 'conflicts', runId, filters],
    queryFn: () => schedulingService.getConflicts(runId, filters),
    enabled: Boolean(runId),
  })
}

export function useCreateScheduleRun() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: schedulingService.createRun,
    onSuccess: (_run, payload) => {
      queryClient.invalidateQueries({ queryKey: ['scheduling', 'runs', payload.corridor_id] })
    },
  })
}

export function useCreateNaiveBaseline() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: schedulingService.createBaseline,
    onSuccess: (_run, payload) => {
      queryClient.invalidateQueries({ queryKey: ['scheduling', 'runs', payload.corridor_id] })
    },
  })
}

export function useCreateScheduleWhatIf() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: schedulingService.createWhatIf,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['scheduling', 'runs'] }),
  })
}

export function useCompareScheduleRuns(baselineRunId, otherRunId) {
  return useQuery({
    queryKey: ['scheduling', 'compare', baselineRunId, otherRunId],
    queryFn: () => schedulingService.compareRuns({ baselineRunId, otherRunId }),
    enabled: Boolean(baselineRunId && otherRunId && baselineRunId !== otherRunId),
  })
}

export function useScheduleMetrics(runId) {
  return useQuery({
    queryKey: ['scheduling', 'metrics', runId],
    queryFn: () => schedulingService.getMetrics(runId),
    enabled: Boolean(runId),
  })
}

export function useUpdateConflictStatus(runId) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: schedulingService.updateConflictStatus,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['scheduling', 'conflicts', runId] })
    },
  })
}

export function useValidateScheduleRun() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: schedulingService.validateRun,
    onSuccess: (_run, runId) => {
      queryClient.invalidateQueries({ queryKey: ['scheduling', 'run', runId] })
      queryClient.invalidateQueries({ queryKey: ['scheduling', 'assignments', runId] })
      queryClient.invalidateQueries({ queryKey: ['scheduling', 'conflicts', runId] })
      queryClient.invalidateQueries({ queryKey: ['scheduling', 'unassigned', runId] })
    },
  })
}

export function useSaveScheduleDraft() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: schedulingService.saveDraft,
    onSuccess: (_run, runId) => {
      queryClient.invalidateQueries({ queryKey: ['scheduling', 'run', runId] })
    },
  })
}

export function useSubmitScheduleRun() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: schedulingService.submitRun,
    onSuccess: (_run, runId) => {
      queryClient.invalidateQueries({ queryKey: ['scheduling', 'run', runId] })
      queryClient.invalidateQueries({ queryKey: ['scheduling', 'runs'] })
      queryClient.invalidateQueries({ queryKey: ['approvals'] })
    },
  })
}
