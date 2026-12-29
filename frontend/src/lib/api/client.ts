import type {
  ActiveScene,
  Character,
  CharacterCreate,
  CharacterGoal,
  CharacterGoalCreate,
  CharacterGoalUpdate,
  CharacterUpdate,
  ChatRequest,
  ChatResponse,
  DocumentCreate,
  DocumentDetail,
  DocumentPreview,
  DocumentSummary,
  HealthStatus,
  MemoryCreate,
  MemoryEntry,
  MemoryUpdate,
  Message,
  ProviderInfo,
  Scene,
  SceneCreate,
  SceneUpdate,
  SessionSummary,
  Stats,
  STTContext,
  STTResult,
  VoicesResponse,
} from "@/types/api"

const API_BASE = (import.meta.env.VITE_API_URL ?? "/api").replace(/\/$/, "")
const DEFAULT_TIMEOUT_MS = 180_000

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.name = "ApiError"
    this.status = status
  }
}

/** Turn FastAPI error bodies ({detail: string | [{msg}] | string[]}) into text. */
function errorMessage(body: string, fallback: string): string {
  try {
    const data = JSON.parse(body) as { detail?: unknown }
    const detail = data.detail
    if (typeof detail === "string") return detail
    if (Array.isArray(detail)) {
      return detail
        .map((d) => (typeof d === "string" ? d : (d as { msg?: string }).msg ?? JSON.stringify(d)))
        .join("; ")
    }
  } catch {
    // not JSON
  }
  return body || fallback
}

interface RequestOptions {
  json?: unknown
  params?: Record<string, string | number | undefined>
  form?: FormData
  signal?: AbortSignal
  responseType?: "json" | "blob"
  timeoutMs?: number
}

async function request<T>(method: string, path: string, options: RequestOptions = {}): Promise<T> {
  const query = new URLSearchParams()
  for (const [k, v] of Object.entries(options.params ?? {})) {
    if (v !== undefined && v !== "") query.set(k, String(v))
  }
  const qs = query.toString()
  const url = `${API_BASE}${path}${qs ? `?${qs}` : ""}`

  const headers: Record<string, string> = {}
  let body: BodyInit | undefined
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json"
    body = JSON.stringify(options.json)
  } else if (options.form) {
    body = options.form
  }

  const timeout = AbortSignal.timeout(options.timeoutMs ?? DEFAULT_TIMEOUT_MS)
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout

  let res: Response
  try {
    res = await fetch(url, { method, headers, body, signal })
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err
    if (err instanceof DOMException && err.name === "TimeoutError") {
      throw new Error("The request timed out. The LLM may still be generating; try again.")
    }
    throw new Error(`Cannot reach the backend (${err instanceof Error ? err.message : "network error"})`)
  }

  if (!res.ok) {
    const text = await res.text().catch(() => "")
    throw new ApiError(res.status, errorMessage(text, res.statusText))
  }
  if (res.status === 204) return undefined as T
  if (options.responseType === "blob") return (await res.blob()) as T
  return (await res.json()) as T
}

export type TTSStreamEvent =
  | { type: "start"; voice: string; style: string }
  | { type: "audio"; index: number; sample_rate: number; duration_seconds: number; pcm: string }
  | { type: "done"; chunks: number }
  | { type: "error"; detail: string }

function toTTSStreamEvent(event: string, data: string): TTSStreamEvent | null {
  let payload: Record<string, unknown>
  try {
    payload = JSON.parse(data) as Record<string, unknown>
  } catch {
    return null
  }
  switch (event) {
    case "start":
      return {
        type: "start",
        voice: String(payload.voice ?? ""),
        style: String(payload.style ?? ""),
      }
    case "audio":
      return {
        type: "audio",
        index: Number(payload.index ?? 0),
        sample_rate: Number(payload.sample_rate ?? 22050),
        duration_seconds: Number(payload.duration_seconds ?? 0),
        pcm: String(payload.pcm ?? ""),
      }
    case "done":
      return { type: "done", chunks: Number(payload.chunks ?? 0) }
    case "error":
      return { type: "error", detail: String(payload.detail ?? "Speech synthesis failed") }
    default:
      return null
  }
}

/** POST /tts/stream and yield PCM16 sentence chunks as Piper produces them. */
async function* ttsStream(
  data: { text: string; voice: string; speed: number; style: string },
  signal?: AbortSignal
): AsyncGenerator<TTSStreamEvent> {
  let res: Response
  try {
    res = await fetch(`${API_BASE}/tts/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
      signal,
    })
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err
    throw new Error(`Cannot reach the backend (${err instanceof Error ? err.message : "network error"})`)
  }
  if (!res.ok) {
    const text = await res.text().catch(() => "")
    throw new ApiError(res.status, errorMessage(text, res.statusText))
  }

  for await (const message of readSSE(res)) {
    const parsed = toTTSStreamEvent(message.event, message.data)
    if (parsed) yield parsed
  }
}

export type ChatStreamEvent =
  | { type: "session"; session_id: string }
  | { type: "meta"; character_id: string; character_name: string; speaker_reason?: string }
  | { type: "token"; text: string }
  | { type: "replace"; text: string }
  | { type: "done"; response: ChatResponse }
  | { type: "error"; detail: string }

interface SSEMessage {
  event: string
  data: string
}

/** Yield parsed Server-Sent Event blocks from a streaming fetch response. */
async function* readSSE(res: Response): AsyncGenerator<SSEMessage> {
  if (!res.body) return
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ""
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += value.replace(/\r\n/g, "\n")
      let boundary: number
      while ((boundary = buffer.indexOf("\n\n")) !== -1) {
        const block = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        let event = "message"
        const dataLines: string[] = []
        for (const line of block.split("\n")) {
          if (line.startsWith("event:")) event = line.slice(6).trim()
          else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart())
        }
        yield { event, data: dataLines.join("\n") }
      }
    }
  } finally {
    reader.releaseLock()
  }
}

function toStreamEvent(event: string, data: string): ChatStreamEvent | null {
  let payload: Record<string, unknown>
  try {
    payload = JSON.parse(data) as Record<string, unknown>
  } catch {
    return null
  }
  switch (event) {
    case "session":
      return { type: "session", session_id: String(payload.session_id) }
    case "meta":
      return {
        type: "meta",
        character_id: String(payload.character_id),
        character_name: String(payload.character_name),
        speaker_reason: payload.speaker_reason ? String(payload.speaker_reason) : undefined,
      }
    case "token":
    case "replace":
      return { type: event, text: String(payload.text ?? "") }
    case "done":
      return { type: "done", response: payload as unknown as ChatResponse }
    case "error":
      return { type: "error", detail: String(payload.detail ?? "Unknown error") }
    default:
      return null
  }
}

/**
 * POST /chat/stream and yield its Server-Sent Events as they arrive.
 * (EventSource cannot POST, so the stream is parsed from fetch's body.)
 */
async function* chatStream(data: ChatRequest, signal?: AbortSignal): AsyncGenerator<ChatStreamEvent> {
  let res: Response
  try {
    res = await fetch(`${API_BASE}/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
      signal,
    })
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err
    throw new Error(`Cannot reach the backend (${err instanceof Error ? err.message : "network error"})`)
  }
  if (!res.ok) {
    const text = await res.text().catch(() => "")
    throw new ApiError(res.status, errorMessage(text, res.statusText))
  }

  for await (const message of readSSE(res)) {
    const parsed = toStreamEvent(message.event, message.data)
    if (parsed) yield parsed
  }
}

const enc = encodeURIComponent

export const api = {
  health: () => request<{ status: string }>("GET", "/health", { timeoutMs: 5_000 }),
  healthLlm: (provider?: string) =>
    request<HealthStatus>("GET", "/health/llm", { params: { provider }, timeoutMs: 10_000 }),
  listProviders: () => request<ProviderInfo[]>("GET", "/providers"),
  stats: () => request<Stats>("GET", "/stats"),

  listCharacters: () => request<Character[]>("GET", "/characters"),
  createCharacter: (data: CharacterCreate) => request<Character>("POST", "/characters", { json: data }),
  getCharacter: (id: string) => request<Character>("GET", `/characters/${enc(id)}`),
  updateCharacter: (id: string, data: CharacterUpdate) =>
    request<Character>("PUT", `/characters/${enc(id)}`, { json: data }),
  deleteCharacter: (id: string) => request<void>("DELETE", `/characters/${enc(id)}`),
  importCharacter: (file: File) => {
    const form = new FormData()
    form.append("file", file)
    return request<Character>("POST", "/characters/import", { form })
  },

  listGoals: (
    characterId: string,
    filters: { sceneId?: string; includeInactive?: boolean } = {}
  ) =>
    request<CharacterGoal[]>("GET", `/characters/${enc(characterId)}/goals`, {
      params: {
        scene_id: filters.sceneId,
        include_inactive: filters.includeInactive ? "true" : undefined,
      },
    }),
  createGoal: (characterId: string, data: CharacterGoalCreate) =>
    request<CharacterGoal>("POST", `/characters/${enc(characterId)}/goals`, { json: data }),
  updateGoal: (id: string, data: CharacterGoalUpdate) =>
    request<CharacterGoal>("PATCH", `/goals/${enc(id)}`, { json: data }),
  deleteGoal: (id: string) => request<void>("DELETE", `/goals/${enc(id)}`),

  chat: (data: ChatRequest, signal?: AbortSignal) =>
    request<ChatResponse>("POST", "/chat", { json: data, signal }),
  chatStream,
  getMessages: (sessionId: string) => request<Message[]>("GET", `/messages/${enc(sessionId)}`),
  recentSessions: (limit = 8) => request<SessionSummary[]>("GET", "/sessions/recent", { params: { limit } }),

  listScenes: (characterId: string) => request<Scene[]>("GET", `/scenes/character/${enc(characterId)}`),
  latestActiveScene: () => request<ActiveScene | null>("GET", "/scenes/active"),
  createScene: (data: SceneCreate) => request<Scene>("POST", "/scenes", { json: data }),
  getScene: (id: string) => request<Scene>("GET", `/scenes/${enc(id)}`),
  updateScene: (id: string, data: SceneUpdate) => request<Scene>("PUT", `/scenes/${enc(id)}`, { json: data }),
  deleteScene: (id: string) => request<void>("DELETE", `/scenes/${enc(id)}`),
  startScene: (id: string) => request<Scene>("POST", `/scenes/${enc(id)}/start`),
  endScene: (id: string) => request<Scene>("POST", `/scenes/${enc(id)}/end`),
  getSceneCharacters: (id: string) => request<Character[]>("GET", `/scenes/${enc(id)}/characters`),
  addSceneCharacter: (sceneId: string, characterId: string) =>
    request<Scene>("POST", `/scenes/${enc(sceneId)}/characters`, { params: { character_id: characterId } }),
  removeSceneCharacter: (sceneId: string, characterId: string) =>
    request<Scene>("DELETE", `/scenes/${enc(sceneId)}/characters/${enc(characterId)}`),

  listMemories: (characterId: string, filters: { memoryType?: string; q?: string; limit?: number } = {}) =>
    request<MemoryEntry[]>("GET", `/memories/character/${enc(characterId)}`, {
      params: { memory_type: filters.memoryType, q: filters.q, limit: filters.limit },
    }),
  createMemory: (characterId: string, data: MemoryCreate) =>
    request<MemoryEntry>("POST", `/memories/character/${enc(characterId)}`, { json: data }),
  getMemory: (id: string) => request<MemoryEntry>("GET", `/memories/${enc(id)}`),
  updateMemory: (id: string, data: MemoryUpdate) =>
    request<MemoryEntry>("PUT", `/memories/${enc(id)}`, { json: data }),
  deleteMemory: (id: string) => request<void>("DELETE", `/memories/${enc(id)}`),

  listDocuments: (characterId: string) =>
    request<DocumentSummary[]>("GET", `/documents/character/${enc(characterId)}`),
  getDocument: (id: string) => request<DocumentDetail>("GET", `/documents/${enc(id)}`),
  previewDocument: (data: { title?: string; text: string }) =>
    request<DocumentPreview>("POST", "/documents/preview", { json: data }),
  previewDocumentUpload: (file: File) => {
    const form = new FormData()
    form.append("file", file)
    return request<DocumentPreview>("POST", "/documents/preview/upload", { form })
  },
  createDocument: (characterId: string, data: DocumentCreate) =>
    request<DocumentDetail>("POST", `/documents/character/${enc(characterId)}`, { json: data }),
  uploadDocument: (characterId: string, file: File, title = "", secret = false) => {
    const form = new FormData()
    form.append("file", file)
    if (title) form.append("title", title)
    if (secret) form.append("secret", "true")
    return request<DocumentDetail>("POST", `/documents/character/${enc(characterId)}/upload`, { form })
  },
  deleteDocument: (id: string) => request<void>("DELETE", `/documents/${enc(id)}`),

  listVoices: (all = false) => request<VoicesResponse>("GET", "/voices", { params: { all: all ? "true" : undefined } }),
  tts: (text: string, voice?: string, speed?: number, style?: string, signal?: AbortSignal) =>
    request<Blob>("POST", "/tts", {
      json: { text, voice: voice || "", speed: speed ?? 1, style: style || "" },
      responseType: "blob",
      signal,
    }),
  ttsStream: (text: string, voice?: string, speed?: number, style?: string, signal?: AbortSignal) =>
    ttsStream({ text, voice: voice || "", speed: speed ?? 1, style: style || "" }, signal),
  stt: (audio: Blob, context: STTContext = {}) => {
    const form = new FormData()
    const ext = audio.type.includes("ogg") ? "ogg" : audio.type.includes("mp4") ? "m4a" : "webm"
    form.append("file", audio, `recording.${ext}`)
    if (context.characterId) form.append("character_id", context.characterId)
    if (context.sceneId) form.append("scene_id", context.sceneId)
    if (context.sessionId) form.append("session_id", context.sessionId)
    return request<STTResult>("POST", "/stt", { form })
  },
}
