import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { DocumentCreate } from "@/types/api"
import { api } from "./client"
import { keys } from "./keys"

export function useDocuments(characterId: string | undefined) {
  return useQuery({
    queryKey: keys.documentsByCharacter(characterId ?? ""),
    queryFn: () => api.listDocuments(characterId!),
    enabled: !!characterId,
  })
}

export function useDocument(id: string | undefined) {
  return useQuery({
    queryKey: keys.document(id ?? ""),
    queryFn: () => api.getDocument(id!),
    enabled: !!id,
  })
}

function useInvalidateDocuments() {
  const qc = useQueryClient()
  return () => {
    qc.invalidateQueries({ queryKey: keys.documents })
  }
}

export function usePreviewDocument() {
  return useMutation({
    mutationFn: (data: { title?: string; text: string }) => api.previewDocument(data),
  })
}

export function usePreviewDocumentUpload() {
  return useMutation({ mutationFn: (file: File) => api.previewDocumentUpload(file) })
}

export function useCreateDocument() {
  const invalidate = useInvalidateDocuments()
  return useMutation({
    mutationFn: ({ characterId, data }: { characterId: string; data: DocumentCreate }) =>
      api.createDocument(characterId, data),
    onSuccess: invalidate,
  })
}

export function useUploadDocument() {
  const invalidate = useInvalidateDocuments()
  return useMutation({
    mutationFn: ({ characterId, file, title, secret }: { characterId: string; file: File; title?: string; secret?: boolean }) =>
      api.uploadDocument(characterId, file, title, secret),
    onSuccess: invalidate,
  })
}

export function useDeleteDocument() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.deleteDocument,
    onSuccess: (_data, id) => {
      qc.removeQueries({ queryKey: keys.document(id) })
      qc.invalidateQueries({ queryKey: keys.documents })
    },
  })
}
