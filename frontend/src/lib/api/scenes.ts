import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { api } from "./client"

export function useScenes(characterId: string | undefined) {
  return useQuery({
    queryKey: ["scenes", characterId],
    queryFn: () => api.listScenes(characterId!),
    enabled: !!characterId,
  })
}

export function useScene(id: string | undefined) {
  return useQuery({
    queryKey: ["scenes", id],
    queryFn: () => api.getScene(id!),
    enabled: !!id,
  })
}

export function useSceneCharacters(sceneId: string | undefined) {
  return useQuery({
    queryKey: ["scenes", sceneId, "characters"],
    queryFn: () => api.getSceneCharacters(sceneId!),
    enabled: !!sceneId,
  })
}

export function useCreateScene() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.createScene,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["scenes"] }),
  })
}

export function useStartScene() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.startScene,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["scenes"] }),
  })
}

export function useEndScene() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.endScene,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["scenes"] }),
  })
}

export function useAddSceneCharacter() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ sceneId, characterId }: { sceneId: string; characterId: string }) =>
      api.addSceneCharacter(sceneId, characterId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["scenes"] }),
  })
}
