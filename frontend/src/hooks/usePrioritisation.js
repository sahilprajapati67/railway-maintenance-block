import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { prioritisationService } from '../services/prioritisationService.js'

export function usePrioritisationResults(filters) {
  return useQuery({
    queryKey: ['prioritisation', 'results', filters],
    queryFn: () => prioritisationService.getResults(filters),
    placeholderData: (previousData) => previousData,
  })
}

export function usePrioritisationTask(taskId) {
  return useQuery({
    queryKey: ['prioritisation', 'task', taskId],
    queryFn: () => prioritisationService.getTaskResult(taskId),
    enabled: Boolean(taskId),
  })
}

export function usePrioritisationModels() {
  return useQuery({
    queryKey: ['prioritisation', 'models'],
    queryFn: prioritisationService.getModels,
  })
}

export function usePrioritisationDepartments() {
  return useQuery({
    queryKey: ['prioritisation', 'departments'],
    queryFn: prioritisationService.getDepartments,
  })
}

export function useRunPrioritisation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: prioritisationService.run,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['prioritisation', 'results'] })
    },
  })
}
