import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { settingsService } from '../services/settingsService.js'

export function useSettingsProfile() {
  return useQuery({
    queryKey: ['settings', 'profile'],
    queryFn: settingsService.getProfile,
  })
}

export function useSystemSettings() {
  return useQuery({
    queryKey: ['settings', 'system'],
    queryFn: settingsService.getSystem,
  })
}

export function useSettingsDepartments() {
  return useQuery({
    queryKey: ['settings', 'departments'],
    queryFn: settingsService.getDepartments,
  })
}

export function useAdminUsers(enabled) {
  return useQuery({
    queryKey: ['settings', 'admin-users'],
    queryFn: settingsService.getUsers,
    enabled,
  })
}

export function useCreateAdminUser() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: settingsService.createUser,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['settings', 'admin-users'] }),
  })
}

export function useUpdateAdminUserStatus() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: settingsService.updateUserStatus,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['settings', 'admin-users'] }),
  })
}
