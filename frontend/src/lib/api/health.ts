import { useQuery } from "@tanstack/react-query"
import { api } from "./client"

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: api.health,
    refetchInterval: 30_000,
  })
}

export function useHealthLlm() {
  return useQuery({
    queryKey: ["health", "llm"],
    queryFn: api.healthLlm,
    refetchInterval: 30_000,
  })
}
