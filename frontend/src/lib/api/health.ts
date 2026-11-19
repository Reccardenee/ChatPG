import { useQuery } from "@tanstack/react-query"
import { api } from "./client"
import { keys } from "./keys"

export function useHealth() {
  return useQuery({
    queryKey: keys.health,
    queryFn: api.health,
    refetchInterval: 15_000,
    retry: false,
  })
}

export function useHealthLlm(provider?: string) {
  return useQuery({
    queryKey: keys.healthLlm(provider),
    queryFn: () => api.healthLlm(provider),
    refetchInterval: 30_000,
    retry: false,
  })
}

export function useProviders() {
  return useQuery({ queryKey: keys.providers, queryFn: api.listProviders, staleTime: Infinity })
}

export function useStats() {
  return useQuery({ queryKey: keys.stats, queryFn: api.stats })
}

export function useVoices(all = false) {
  return useQuery({
    queryKey: keys.voices(all),
    queryFn: () => api.listVoices(all),
    staleTime: 5 * 60_000,
  })
}
