export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(
  method: string,
  path: string,
  options?: { json?: unknown; params?: Record<string, string>; files?: FormData }
): Promise<T> {
  const base = "http://localhost:8000"
  const url = new URL(`${base}${path}`)
  if (options?.params) {
    for (const [k, v] of Object.entries(options.params)) {
      if (v) url.searchParams.set(k, v)
    }
  }
  const headers: Record<string, string> = {}
  let body: BodyInit | undefined
  if (options?.json) {
    headers["Content-Type"] = "application/json"
    body = JSON.stringify(options.json)
  } else if (options?.files) {
    body = options.files
  }
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 120_000)
  try {
    const res = await fetch(url.toString(), { method, headers, body, signal: controller.signal })
    clearTimeout(timeout)
    if (!res.ok) {
      const text = await res.text().catch(() => "")
      throw new ApiError(res.status, text || res.statusText)
    }
    if (res.status === 204) return undefined as T
    return res.json()
  } catch (err) {
    clearTimeout(timeout)
    if (err instanceof ApiError) throw err
    throw new Error(`Network error: ${err instanceof Error ? err.message : "unknown"}`)
  }
}

export const api = {
  health: () => request<{ message: string }>("GET", "/"),
  healthLlm: () => request<{ status: string; provider?: string; message?: string }>("GET", "/health/llm"),
  listCharacters: () => request<CharacterType[]>("GET", "/characters"),
  createCharacter: (data: CharacterCreateType) => request<CharacterType>("POST", "/characters", { json: data }),
  getCharacter: (id: string) => request<CharacterType>("GET", `/characters/${id}`),
  updateCharacter: (id: string, data: Partial<CharacterCreateType>) =>
    request<CharacterType>("PUT", `/characters/${id}`, { json: data }),
  deleteCharacter: (id: string) => request<void>("DELETE", `/characters/${id}`),
  importCharacter: (file: File) => {
    const fd = new FormData()
    fd.append("file", file)
    return request<CharacterType>("POST", "/characters/import", { files: fd })
  },
  chat: (data: ChatRequestType) => request<ChatResponseType>("POST", "/chat", { json: data }),
  getMessages: (sessionId: string) => request<MessageType[]>("GET", `/messages/${sessionId}`),
  listScenes: (characterId: string) => request<SceneType[]>("GET", `/scenes/character/${characterId}`),
  createScene: (data: SceneCreateType) => request<SceneType>("POST", "/scenes", { json: data }),
  getScene: (id: string) => request<SceneType>("GET", `/scenes/${id}`),
  updateScene: (id: string, data: Partial<SceneCreateType>) =>
    request<SceneType>("PUT", `/scenes/${id}`, { json: data }),
  startScene: (id: string) => request<SceneType>("POST", `/scenes/${id}/start`),
  endScene: (id: string) => request<SceneType>("POST", `/scenes/${id}/end`),
  getSceneCharacters: (id: string) => request<CharacterType[]>("GET", `/scenes/${id}/characters`),
  addSceneCharacter: (sceneId: string, characterId: string) =>
    request<SceneType>("POST", `/scenes/${sceneId}/characters?character_id=${characterId}`),
  listMemories: (characterId: string, memoryType?: string) =>
    request<MemoryEntryType[]>("GET", `/memories/character/${characterId}`, {
      params: memoryType ? { memory_type: memoryType } : undefined,
    }),
  getMemory: (id: string) => request<MemoryEntryType>("GET", `/memories/${id}`),
  updateMemory: (id: string, data: Partial<MemoryEntryType>) =>
    request<MemoryEntryType>("PUT", `/memories/${id}`, { json: data }),
  deleteMemory: (id: string) => request<void>("DELETE", `/memories/${id}`),
  listVoices: () => request<{ voices: string[] }>("GET", "/voices"),
  tts: (text: string, voice?: string) =>
    request<ArrayBuffer>("POST", "/tts", { json: { text, voice: voice || "" } }),
  stt: (audio: Blob) => {
    const fd = new FormData()
    fd.append("file", audio, "audio.wav")
    return request<{ text: string }>("POST", "/stt", { files: fd })
  },
}

import type { Character as CharacterType, CharacterCreate as CharacterCreateType } from "@/types/api"
import type { Scene as SceneType, SceneCreate as SceneCreateType } from "@/types/api"
import type { Message as MessageType, ChatRequest as ChatRequestType, ChatResponse as ChatResponseType } from "@/types/api"
import type { MemoryEntry as MemoryEntryType } from "@/types/api"
