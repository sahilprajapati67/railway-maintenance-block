import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { maintenanceService } from '../services/maintenanceService.js'

export function useMaintenanceTasks(filters) {
  return useQuery({
    queryKey: ['maintenance', 'tasks', filters],
    queryFn: () => maintenanceService.getTasks(filters),
    placeholderData: (previousData) => previousData,
  })
}

export function useMaintenanceReferenceData() {
  return useQuery({
    queryKey: ['maintenance', 'references'],
    queryFn: async () => {
      const [departments, sections, assets] = await Promise.all([
        maintenanceService.getDepartments(),
        maintenanceService.getSections(),
        maintenanceService.getAssets(),
      ])
      return { departments: departments.items, sections: sections.items, assets: assets.items }
    },
  })
}

export function useMaintenanceAssets(sectionId) {
  return useQuery({
    queryKey: ['maintenance', 'assets', sectionId],
    queryFn: () => maintenanceService.getAssets(sectionId),
    enabled: Boolean(sectionId),
  })
}

export function useMaintenanceTask(taskId) {
  return useQuery({
    queryKey: ['maintenance', 'task', taskId],
    queryFn: () => maintenanceService.getTask(taskId),
    enabled: Boolean(taskId),
  })
}

export function useMaintenanceTaskHistory(taskId) {
  return useQuery({
    queryKey: ['maintenance', 'task-history', taskId],
    queryFn: () => maintenanceService.getTaskHistory(taskId),
    enabled: Boolean(taskId),
  })
}

export function useCurrentUser() {
  return useQuery({
    queryKey: ['current-user'],
    queryFn: maintenanceService.getCurrentUser,
    staleTime: 60_000,
  })
}

export function useCreateMaintenanceTask() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: maintenanceService.createTask,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['maintenance', 'tasks'] }),
  })
}

export function useUpdateMaintenanceTask() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: maintenanceService.updateTask,
    onSuccess: (task) => {
      queryClient.invalidateQueries({ queryKey: ['maintenance', 'tasks'] })
      queryClient.invalidateQueries({ queryKey: ['maintenance', 'task', task.id] })
      queryClient.invalidateQueries({ queryKey: ['maintenance', 'task-history', task.id] })
    },
  })
}

export function useChangeMaintenanceTaskStatus() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: maintenanceService.changeTaskStatus,
    onSuccess: (task) => {
      queryClient.invalidateQueries({ queryKey: ['maintenance', 'tasks'] })
      queryClient.invalidateQueries({ queryKey: ['maintenance', 'task', task.id] })
      queryClient.invalidateQueries({ queryKey: ['maintenance', 'task-history', task.id] })
    },
  })
}

export function useImportSmms() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: maintenanceService.importSmms,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['maintenance', 'tasks'] }),
  })
}
