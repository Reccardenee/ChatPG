import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { api } from "./client"

export function useMemories(characterId: string | undefined, memoryType?: string) {
  return useQuery({
    queryKey: ["memories", characterId, memoryType],
    queryFn: () => api.listMemories(characterId!, memoryType),
    enabled: !!characterId,
  })
}

export function useUpdateMemory() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<Parameters<typeof api.updateMemory>[1]> }) =>
      api.updateMemory(id, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["memories"] }),
  })
}

export function useDeleteMemory() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.deleteMemory,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["memories"] }),
  })
}
