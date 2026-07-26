import { useQuery, useMutation } from "@tanstack/react-query"
import { api } from "./client"
import type { ChatRequest } from "@/types/api"

export function useMessages(sessionId: string | undefined) {
  return useQuery({
    queryKey: ["messages", sessionId],
    queryFn: () => api.getMessages(sessionId!),
    enabled: !!sessionId,
  })
}

export function useChat() {
  return useMutation({
    mutationFn: (req: ChatRequest) => api.chat(req),
  })
}
