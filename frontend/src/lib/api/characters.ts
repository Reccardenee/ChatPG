import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { CharacterUpdate } from "@/types/api"
import { api } from "./client"
import { keys } from "./keys"

export function useCharacters() {
  return useQuery({ queryKey: keys.characters, queryFn: api.listCharacters })
}

export function useCharacter(id: string | undefined) {
  return useQuery({
    queryKey: keys.character(id ?? ""),
    queryFn: () => api.getCharacter(id!),
    enabled: !!id,
  })
}

function useInvalidateCharacters() {
  const qc = useQueryClient()
  return () => {
    qc.invalidateQueries({ queryKey: keys.stats })
    return qc.invalidateQueries({ queryKey: keys.characters })
  }
}

export function useCreateCharacter() {
  const invalidate = useInvalidateCharacters()
  return useMutation({ mutationFn: api.createCharacter, onSuccess: invalidate })
}

export function useImportCharacter() {
  const invalidate = useInvalidateCharacters()
  return useMutation({ mutationFn: api.importCharacter, onSuccess: invalidate })
}

export function useUpdateCharacter() {
  const invalidate = useInvalidateCharacters()
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: CharacterUpdate }) => api.updateCharacter(id, data),
    onSuccess: invalidate,
  })
}

export function useDeleteCharacter() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.deleteCharacter,
    // The backend cascades to scenes, messages and memories.
    onSuccess: () => {
      for (const key of [keys.characters, keys.scenes, keys.memories, keys.stats]) {
        qc.invalidateQueries({ queryKey: key })
      }
    },
  })
}
