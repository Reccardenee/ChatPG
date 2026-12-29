// Centralized React Query keys: lists and details never share a key shape.
export const keys = {
  health: ["health"] as const,
  healthLlm: (provider?: string) => ["health", "llm", provider ?? "default"] as const,
  providers: ["providers"] as const,
  stats: ["stats"] as const,
  characters: ["characters"] as const,
  character: (id: string) => ["characters", "detail", id] as const,
  goalsByCharacter: (characterId: string) => ["goals", "byCharacter", characterId] as const,
  scenes: ["scenes"] as const,
  latestActiveScene: ["scenes", "latestActive"] as const,
  scenesByCharacter: (characterId: string) => ["scenes", "byCharacter", characterId] as const,
  scene: (id: string) => ["scenes", "detail", id] as const,
  sceneCharacters: (id: string) => ["scenes", "participants", id] as const,
  memories: ["memories"] as const,
  memoriesByCharacter: (characterId: string, filters: object = {}) =>
    ["memories", "byCharacter", characterId, filters] as const,
  documents: ["documents"] as const,
  documentsByCharacter: (characterId: string) => ["documents", "byCharacter", characterId] as const,
  document: (id: string) => ["documents", "detail", id] as const,
  messages: (sessionId: string) => ["messages", sessionId] as const,
  recentSessions: ["sessions", "recent"] as const,
  voices: (all: boolean) => ["voices", all] as const,
}
