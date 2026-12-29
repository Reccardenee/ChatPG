import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { SceneUpdate } from "@/types/api"
import { api } from "./client"
import { keys } from "./keys"

export function useLatestActiveScene() {
  return useQuery({ queryKey: keys.latestActiveScene, queryFn: api.latestActiveScene })
}

export function useScenes(characterId: string | undefined) {
  return useQuery({
    queryKey: keys.scenesByCharacter(characterId ?? ""),
    queryFn: () => api.listScenes(characterId!),
    enabled: !!characterId,
  })
}

export function useScene(id: string | undefined) {
  return useQuery({
    queryKey: keys.scene(id ?? ""),
    queryFn: () => api.getScene(id!),
    enabled: !!id,
  })
}

export function useSceneCharacters(sceneId: string | undefined) {
  return useQuery({
    queryKey: keys.sceneCharacters(sceneId ?? ""),
    queryFn: () => api.getSceneCharacters(sceneId!),
    enabled: !!sceneId,
  })
}

function useInvalidateScenes() {
  const qc = useQueryClient()
  return () => {
    qc.invalidateQueries({ queryKey: keys.scenes })
    qc.invalidateQueries({ queryKey: keys.stats })
  }
}

export function useCreateScene() {
  const invalidate = useInvalidateScenes()
  return useMutation({ mutationFn: api.createScene, onSuccess: invalidate })
}

export function useUpdateScene() {
  const invalidate = useInvalidateScenes()
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: SceneUpdate }) => api.updateScene(id, data),
    onSuccess: invalidate,
  })
}

export function useDeleteScene() {
  const invalidate = useInvalidateScenes()
  return useMutation({ mutationFn: api.deleteScene, onSuccess: invalidate })
}

export function useStartScene() {
  const invalidate = useInvalidateScenes()
  return useMutation({ mutationFn: api.startScene, onSuccess: invalidate })
}

export function useEndScene() {
  const invalidate = useInvalidateScenes()
  return useMutation({ mutationFn: api.endScene, onSuccess: invalidate })
}

export function useAddSceneCharacter() {
  const invalidate = useInvalidateScenes()
  return useMutation({
    mutationFn: ({ sceneId, characterId }: { sceneId: string; characterId: string }) =>
      api.addSceneCharacter(sceneId, characterId),
    onSuccess: invalidate,
  })
}

export function useRemoveSceneCharacter() {
  const invalidate = useInvalidateScenes()
  return useMutation({
    mutationFn: ({ sceneId, characterId }: { sceneId: string; characterId: string }) =>
      api.removeSceneCharacter(sceneId, characterId),
    onSuccess: invalidate,
  })
}
