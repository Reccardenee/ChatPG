export interface Character {
  id: string
  name: string
  race: string
  character_class: string
  alignment: string
  personality: Record<string, unknown>
  scope: Record<string, unknown>
  guardrails_config: GuardrailsConfig
  voice_preset: string
  voice_speed: string
  created_at: string
}

export interface GuardrailsConfig {
  allow_ooc?: boolean
  block_derail?: boolean
  allow_meta_gaming?: boolean
  strictness?: number
  enabled?: boolean
}

export interface CharacterCreate {
  name: string
  race?: string
  character_class?: string
  alignment?: string
  personality?: Record<string, unknown>
  scope?: Record<string, unknown>
  guardrails_config?: GuardrailsConfig
}

export interface Scene {
  id: string
  character_id: string
  character_ids: string[]
  name: string
  description: string
  status: "active" | "ended"
  created_at: string
  ended_at: string | null
}

export interface SceneCreate {
  character_id: string
  name: string
  description?: string
}

export interface Message {
  id: string
  session_id: string
  scene_id: string | null
  character_id: string
  role: "user" | "assistant" | "dm" | "narrate"
  content: string
  created_at: string
}

export interface ChatRequest {
  character_id: string
  message: string
  session_id?: string
  scene_id?: string
  provider?: string
  target_npc?: string
}

export interface ChatResponse {
  session_id: string
  message: string
  emotion: string
  intent: string
  command_type: string | null
}

export interface MemoryEntry {
  id: string
  character_id: string
  scene_id: string | null
  memory_type: "episodic" | "semantic" | "procedural"
  importance: number
  summary: string
  content: string
  timestamp: string
}

export interface HealthStatus {
  status: "ok" | "error"
  provider?: string
  message?: string
}

export interface Voice {
  name: string
}
