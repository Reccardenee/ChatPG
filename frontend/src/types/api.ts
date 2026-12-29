// Mirrors the Pydantic schemas in backend/app/schemas.

export interface GuardrailsConfig {
  enabled: boolean
  ooc_allowed: boolean
  block_out_of_scope: boolean
  block_meta_gaming: boolean
  convincing_enabled: boolean
  convincing_difficulty: "easy" | "medium" | "hard"
  /** 1 = lenient … 5 = strict */
  strictness: number
  dm_override: boolean
  log_violations: boolean
  custom_scope_rules: string[]
}

export const DEFAULT_GUARDRAILS: GuardrailsConfig = {
  enabled: true,
  ooc_allowed: true,
  // Match the backend defaults: both intents are still classified and shown,
  // but the character answers instead of being replaced by a canned line.
  block_out_of_scope: false,
  block_meta_gaming: false,
  convincing_enabled: true,
  convincing_difficulty: "medium",
  strictness: 3,
  dm_override: true,
  log_violations: true,
  custom_scope_rules: [],
}

export interface Character {
  id: string
  name: string
  race: string
  character_class: string
  alignment: string
  personality: Record<string, unknown>
  scope: Record<string, unknown>
  /** Empty object when the character uses the default guardrails. */
  guardrails_config: Partial<GuardrailsConfig>
  voice_preset: string
  voice_speed: number
  voice_style: string
  created_at: string
}

export interface CharacterCreate {
  name: string
  race?: string
  character_class?: string
  alignment?: string
  personality?: Record<string, unknown>
  scope?: Record<string, unknown>
  guardrails_config?: Partial<GuardrailsConfig>
  voice_preset?: string
  voice_speed?: number
  voice_style?: string
}

export type CharacterUpdate = Partial<CharacterCreate>

export type GoalPriority = "low" | "normal" | "high"
export type GoalStatus = "active" | "achieved" | "abandoned"

export interface CharacterGoal {
  id: string
  character_id: string
  scene_id: string | null
  text: string
  priority: GoalPriority
  secret: boolean
  status: GoalStatus
  created_at: string
  updated_at: string
}

export interface CharacterGoalCreate {
  text: string
  scene_id?: string | null
  priority?: GoalPriority
  secret?: boolean
}

export interface CharacterGoalUpdate {
  text?: string
  priority?: GoalPriority
  status?: GoalStatus
  secret?: boolean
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

export interface ActiveScene extends Scene {
  session_id: string | null
  last_message: string | null
}

export interface SceneCreate {
  character_id: string
  name: string
  description?: string
}

export interface SceneUpdate {
  name?: string
  description?: string
}

export type MessageRole = "user" | "assistant" | "narrator" | "dm" | "system"

export interface Message {
  id: string
  session_id: string
  scene_id: string | null
  character_id: string | null
  role: MessageRole
  content: string
  created_at: string
}

export interface ChatRequest {
  client_turn_id?: string
  character_id: string
  message: string
  session_id?: string
  scene_id?: string
  provider?: string
  model?: string
  target_npc?: string
}

export interface UsageInfo {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  calls: number
  source: "provider" | "estimated" | "mixed"
}

export interface ChatResponse {
  session_id: string
  message: string
  emotion: string
  intent: string
  command_type: string | null
  character_id: string | null
  character_name: string | null
  speaker_reason: string | null
  scene_id: string | null
  provider: string | null
  model: string | null
  guardrail_blocked: boolean
  fallback_used: boolean
  usage: UsageInfo | null
}

export type MemoryType = "episodic" | "semantic" | "procedural"

export interface MemoryEntry {
  id: string
  character_id: string
  scene_id: string | null
  memory_type: MemoryType
  importance: number
  summary: string
  content: string
  timestamp: string
  secret: boolean
}

export interface MemoryCreate {
  summary: string
  content?: string
  memory_type?: MemoryType
  importance?: number
  secret?: boolean
}

export type MemoryUpdate = Partial<MemoryCreate>

export interface DocumentSource {
  id: string
  kind: string
  name: string
  mime_type: string
  byte_size: number
  sha256: string
  page_count: number | null
  created_at: string
}

export interface DocumentChunk {
  id: string
  chunk_index: number
  locator: string
  text: string
  created_at: string
}

export interface DocumentSummary {
  id: string
  character_id: string
  title: string
  status: string
  source_kind: string
  source_name: string
  source_mime: string
  page_count: number | null
  chunk_count: number
  content_chars: number
  secret: boolean
  created_at: string
}

export interface DocumentDetail extends DocumentSummary {
  chunks: DocumentChunk[]
  sources: DocumentSource[]
}

export interface DocumentPreviewChunk {
  index: number
  locator: string
  text: string
  tokens: number
}

export interface DocumentPreview {
  title: string
  content_chars: number
  chunk_count: number
  chunks: DocumentPreviewChunk[]
}

export interface DocumentCreate {
  title?: string
  text: string
  secret?: boolean
}

export interface HealthStatus {
  status: "ok" | "error"
  provider?: string
  message?: string
}

export interface ProviderInfo {
  name: string
  default: boolean
}

export interface VoicesResponse {
  voices: string[]
  installed: string[]
}

export interface Stats {
  characters: number
  scenes: number
  active_scenes: number
  memories: number
  messages: number
}

export interface SessionSummary {
  session_id: string
  character_id: string
  character_name: string
  scene_id: string | null
  scene_name: string | null
  last_role: MessageRole
  last_message: string
  message_count: number
  updated_at: string
}

export interface STTSegment {
  start: number
  end: number
  text: string
  avg_logprob: number
  no_speech_prob: number
  compression_ratio: number
}

/** Mirrors `/stt`: the transcript plus the metadata needed to flag a bad take. */
export interface STTResult {
  text: string
  duration_seconds: number
  speech_seconds: number
  vad_passed: boolean
  low_confidence: boolean
  language: string
  language_probability: number
  initial_prompt: string
  model: string
  segments: STTSegment[]
}

/** Optional context that lets STT prime Whisper with character/scene names. */
export interface STTContext {
  characterId?: string
  sceneId?: string
  sessionId?: string
}
