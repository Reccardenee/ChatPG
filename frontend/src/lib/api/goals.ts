import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { CharacterGoalCreate, CharacterGoalUpdate } from "@/types/api"
import { api } from "./client"
import { keys } from "./keys"

export function useGoals(characterId: string | undefined) {
  return useQuery({
    queryKey: keys.goalsByCharacter(characterId ?? ""),
    queryFn: () => api.listGoals(characterId!, { includeInactive: true }),
    enabled: !!characterId,
  })
}

function useInvalidateGoals(characterId: string) {
  const qc = useQueryClient()
  return () => qc.invalidateQueries({ queryKey: keys.goalsByCharacter(characterId) })
}

export function useCreateGoal(characterId: string) {
  const invalidate = useInvalidateGoals(characterId)
  return useMutation({
    mutationFn: (data: CharacterGoalCreate) => api.createGoal(characterId, data),
    onSuccess: invalidate,
  })
}

export function useUpdateGoal(characterId: string) {
  const invalidate = useInvalidateGoals(characterId)
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: CharacterGoalUpdate }) =>
      api.updateGoal(id, data),
    onSuccess: invalidate,
  })
}

export function useDeleteGoal(characterId: string) {
  const invalidate = useInvalidateGoals(characterId)
  return useMutation({
    mutationFn: (id: string) => api.deleteGoal(id),
    onSuccess: invalidate,
  })
}
