import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { api } from "./client"

export function useCharacters() {
  return useQuery({
    queryKey: ["characters"],
    queryFn: api.listCharacters,
  })
}

export function useCharacter(id: string | undefined) {
  return useQuery({
    queryKey: ["characters", id],
    queryFn: () => api.getCharacter(id!),
    enabled: !!id,
  })
}

export function useCreateCharacter() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.createCharacter,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["characters"] }),
  })
}

export function useUpdateCharacter() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<Parameters<typeof api.updateCharacter>[1]> }) =>
      api.updateCharacter(id, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["characters"] }),
  })
}

export function useDeleteCharacter() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.deleteCharacter,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["characters"] }),
  })
}
