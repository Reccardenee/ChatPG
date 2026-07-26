import { test as base } from "@playwright/test"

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

export async function createCharacter(apiBase: string, data: typeof TEST_CHAR) {
  const res = await fetch(`${apiBase}/characters`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  })
  return res.json()
}

export async function deleteCharacter(apiBase: string, id: string) {
  await fetch(`${apiBase}/characters/${id}`, { method: "DELETE" })
}

export async function cleanupCharacters(apiBase: string) {
  const res = await fetch(`${apiBase}/characters`)
  const chars = await res.json()
  for (const c of chars) {
    await deleteCharacter(apiBase, c.id)
  }
}
