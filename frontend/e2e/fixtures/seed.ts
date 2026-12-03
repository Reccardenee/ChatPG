import { expect, type Page } from "@playwright/test"

export const API = process.env.E2E_API_URL ?? "http://127.0.0.1:8765"

export const TEST_CHAR = {
  name: "Test Elf",
  race: "Elf",
  character_class: "Ranger",
  alignment: "Chaotic Good",
}

export const TEST_CHAR_2 = {
  name: "Test Dwarf",
  race: "Dwarf",
  character_class: "Fighter",
  alignment: "Lawful Good",
}

export interface CreatedCharacter {
  id: string
  name: string
}

export interface CharacterSeed {
  name: string
  race?: string
  character_class?: string
  alignment?: string
  voice_preset?: string
  voice_speed?: number
  voice_style?: string
}

// Only characters created by the tests are cleaned up, never pre-existing data.
const created = new Set<string>()

async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`${method} ${path} failed: ${res.status} ${await res.text()}`)
  return (res.status === 204 ? undefined : await res.json()) as T
}

export async function createCharacter(data: CharacterSeed): Promise<CreatedCharacter> {
  const char = await api<CreatedCharacter>("POST", "/characters", data)
  created.add(char.id)
  return char
}

export function trackCharacter(id: string) {
  created.add(id)
}

export async function createScene(characterId: string, name: string) {
  return api<{ id: string }>("POST", "/scenes", { character_id: characterId, name })
}

export async function endScene(sceneId: string) {
  return api<{ id: string }>("POST", `/scenes/${sceneId}/end`)
}

export async function createMemory(characterId: string, summary: string) {
  return api<{ id: string }>("POST", `/memories/character/${characterId}`, { summary, importance: 0.8 })
}

export async function createDocument(characterId: string, title: string, text: string) {
  return api<{ id: string }>("POST", `/documents/character/${characterId}`, { title, text })
}

export async function cleanupCreated() {
  for (const id of created) {
    await fetch(`${API}/characters/${id}`, { method: "DELETE" })
  }
  created.clear()
}

/** Delete characters created through the UI (unknown ids) by name. */
export async function cleanupByName(...names: string[]) {
  const chars = await api<CreatedCharacter[]>("GET", "/characters")
  for (const c of chars.filter((c) => names.includes(c.name))) {
    await fetch(`${API}/characters/${c.id}`, { method: "DELETE" })
  }
}

export async function selectCharacter(page: Page, name: string, placeholder = "Select character") {
  await page.getByRole("combobox", { name: placeholder }).click()
  await page.getByRole("option", { name, exact: true }).click()
  await expect(page.getByRole("combobox", { name: placeholder })).toContainText(name)
}
