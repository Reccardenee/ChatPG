import { useCallback } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import type { ChatResponse } from "@/types/api"
import { api } from "./client"
import { keys } from "./keys"

export function useMessages(sessionId: string | undefined) {
  return useQuery({
    queryKey: keys.messages(sessionId ?? ""),
    queryFn: () => api.getMessages(sessionId!),
    enabled: !!sessionId,
    staleTime: Infinity,
  })
}

export function useRecentSessions(limit = 6) {
  return useQuery({ queryKey: keys.recentSessions, queryFn: () => api.recentSessions(limit) })
}

/** Memories are extracted in the background after the reply is sent. */
const MEMORY_REFRESH_DELAYS_MS = [4_000, 15_000]

/** Refresh whatever a chat reply may have changed on the server. */
export function useAfterChat() {
  const qc = useQueryClient()
  return useCallback(
    (res: ChatResponse) => {
      qc.invalidateQueries({ queryKey: keys.stats })
      qc.invalidateQueries({ queryKey: keys.recentSessions })
      qc.invalidateQueries({ queryKey: keys.latestActiveScene })
      qc.invalidateQueries({ queryKey: keys.messages(res.session_id), refetchType: "none" })
      if (res.command_type === "scene") qc.invalidateQueries({ queryKey: keys.scenes })
      if (res.command_type === "character" || res.command_type === "strictness") {
        qc.invalidateQueries({ queryKey: keys.characters })
      }
      qc.invalidateQueries({ queryKey: keys.memories })
      for (const delay of MEMORY_REFRESH_DELAYS_MS) {
        setTimeout(() => qc.invalidateQueries({ queryKey: keys.memories }), delay)
      }
    },
    [qc]
  )
}
