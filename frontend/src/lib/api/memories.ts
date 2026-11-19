import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { MemoryCreate, MemoryUpdate } from "@/types/api"
import { api } from "./client"
import { keys } from "./keys"

export interface MemoryFilters {
  memoryType?: string
  q?: string
  limit?: number
}

export function useMemories(characterId: string | undefined, filters: MemoryFilters = {}) {
  return useQuery({
    queryKey: keys.memoriesByCharacter(characterId ?? "", filters),
    queryFn: () => api.listMemories(characterId!, filters),
    enabled: !!characterId,
    placeholderData: keepPreviousData,
  })
}

function useInvalidateMemories() {
  const qc = useQueryClient()
  return () => {
    qc.invalidateQueries({ queryKey: keys.memories })
    qc.invalidateQueries({ queryKey: keys.stats })
  }
}

export function useCreateMemory() {
  const invalidate = useInvalidateMemories()
  return useMutation({
    mutationFn: ({ characterId, data }: { characterId: string; data: MemoryCreate }) =>
      api.createMemory(characterId, data),
    onSuccess: invalidate,
  })
}

export function useUpdateMemory() {
  const invalidate = useInvalidateMemories()
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: MemoryUpdate }) => api.updateMemory(id, data),
    onSuccess: invalidate,
  })
}

export function useDeleteMemory() {
  const invalidate = useInvalidateMemories()
  return useMutation({ mutationFn: api.deleteMemory, onSuccess: invalidate })
}
