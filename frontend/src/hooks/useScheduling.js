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
      const [sections, departments, resources, tasks, priorityResults] = await Promise.all([
        schedulingService.getSections(corridorId),
        schedulingService.getDepartments(),
        schedulingService.getResources(),
        schedulingService.getTasks(),
        schedulingService.getPriorityResults(),
      ])
      return {
        sections: sections.items,
        departments: departments.items,
        resources: resources.items,
        tasks: tasks.items,
        priorityResults: priorityResults.items,
      }
    },
    enabled: Boolean(corridorId),
  })
}

export function useSchedulingHistory(corridorId) {
  return useQuery({
    queryKey: ['scheduling', 'runs', corridorId],
    queryFn: () => schedulingService.getRuns(corridorId),
    enabled: Boolean(corridorId),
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

export function useScheduleConflicts(runId) {
  return useQuery({
    queryKey: ['scheduling', 'conflicts', runId],
    queryFn: () => schedulingService.getConflicts(runId),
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
