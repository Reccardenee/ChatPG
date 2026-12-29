import { devices, expect, test } from "@playwright/test"
import {
  API, cleanupByName, cleanupCreated, createCharacter, createScene, TEST_CHAR, TEST_CHAR_2,
} from "../fixtures/seed"
import type { ChatRequest } from "../../src/types/api"

const firstNpc = "Nessa the Innkeeper"
const importedNpc = "Mira the Cartographer"

function sse(events: [string, unknown][]) {
  return events.map(([type, data]) => "event: " + type + "\ndata: " + JSON.stringify(data) + "\n\n").join("")
}

for (const viewport of ["desktop", "phone"] as const) {
  test.describe(viewport, () => {
    const phone = devices["iPhone 13"]
    test.use(viewport === "phone" ? {
      viewport: phone.viewport, deviceScaleFactor: phone.deviceScaleFactor,
      isMobile: phone.isMobile, hasTouch: phone.hasTouch, userAgent: phone.userAgent,
    } : { viewport: { width: 1440, height: 900 } })

    test.afterEach(async () => {
      await cleanupCreated()
      await cleanupByName(firstNpc, importedNpc)
    })

    test("first play opens the short form, shows model recovery and starts chat", async ({ page }) => {
      let online = false
      await page.route("**/api/health/llm", (route) => route.fulfill({
        json: { status: online ? "ok" : "error", provider: "koboldcpp" },
      }))
      await page.goto("/")
      await expect(page.getByText("Language model is offline")).toBeVisible()
      await page.getByRole("button", { name: "Create & chat" }).click()
      const editor = page.getByRole("dialog", { name: "Create Character" })
      if (viewport === "phone") {
        await expect.poll(async () => (await editor.boundingBox())?.width ?? 0).toBeGreaterThanOrEqual(phone.viewport.width - 1)
      }
      await expect(editor.getByRole("tab", { name: "Guardrails" })).toHaveCount(0)
      await editor.getByRole("textbox", { name: "Name", exact: true }).fill(firstNpc)
      await editor.getByRole("textbox", { name: "Short persona (optional)" }).fill("Keeps a room for the watch.")
      online = true
      await editor.getByRole("button", { name: "Check again" }).click()
      await expect(editor.getByText("Language model is offline")).toHaveCount(0)
      await editor.getByRole("button", { name: "Create & chat" }).click()
      await expect(page.getByRole("combobox", { name: "Select character" })).toContainText(firstNpc)
      const characters = await (await fetch(API + "/characters")).json()
      expect(characters.find((character: { name: string }) => character.name === firstNpc)?.personality.description)
        .toBe("Keeps a room for the watch.")
    })

    test("import goes from the dashboard to chat with the imported character", async ({ page }) => {
      await page.goto("/")
      await page.getByRole("button", { name: "Import a sheet" }).click()
      const importer = page.getByRole("dialog", { name: "Import a sheet" })
      await expect(importer).toBeVisible()
      const chooser = page.waitForEvent("filechooser")
      await importer.getByRole("button", { name: "Choose sheet" }).click()
      await (await chooser).setFiles({
        name: "mira.json", mimeType: "application/json",
        buffer: Buffer.from(JSON.stringify({ name: importedNpc })),
      })
      await expect(page.getByRole("combobox", { name: "Select character" })).toContainText(importedNpc)
    })

    test("new scene opens its form and the dashboard leads back to the saved scene", async ({ page }) => {
      const host = await createCharacter(TEST_CHAR)
      await createCharacter(TEST_CHAR_2)
      await page.goto("/")
      await page.getByText("New Scene", { exact: true }).click()
      const form = page.getByRole("dialog", { name: "Create Scene" })
      await form.getByRole("combobox", { name: "Select character" }).click()
      await page.getByRole("option", { name: host.name, exact: true }).click()
      await form.getByRole("textbox", { name: "Scene name" }).fill("The Harbor Watch")
      await form.getByRole("button", { name: "Create", exact: true }).click()
      await expect(page.getByTestId("scene-card").filter({ hasText: "The Harbor Watch" })).toBeVisible()
      const scenes = await (await fetch(API + "/scenes/character/" + host.id)).json()
      const sceneId = scenes[0].id
      const saved = await fetch(API + "/chat", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ character_id: host.id, scene_id: sceneId, message: "/narrate The harbor bells ring." }),
      })
      expect(saved.ok).toBeTruthy()
      await page.goto("/")
      const resume = page.getByText("Resume scene", { exact: true })
      await expect(resume).toBeInViewport()
      await expect(page.getByText("The harbor bells ring.", { exact: true })).toBeVisible()
      await resume.click()
      await expect(page.getByRole("region", { name: "Conversation transcript" })).toContainText("The harbor bells ring.")
    })

    test("group chat fits, addresses an NPC, preserves scroll and recovers a failed turn", async ({ page }) => {
      const host = await createCharacter(TEST_CHAR)
      const guest = await createCharacter(TEST_CHAR_2)
      const scene = await createScene(host.id, "The Lost Harbor")
      const added = await fetch(API + "/scenes/" + scene.id + "/characters?character_id=" + guest.id, { method: "POST" })
      expect(added.ok).toBeTruthy()
      const sessionId = "responsive-history"
      const messages = Array.from({ length: 28 }, (_, index) => ({
        id: "history-" + index, session_id: sessionId, content: "Earlier scene turn " + index,
        role: "user", character_id: host.id, scene_id: scene.id, created_at: new Date().toISOString(),
      }))
      await page.route("**/api/messages/" + sessionId, (route) => route.fulfill({ json: messages }))
      const requests: ChatRequest[] = []
      let finishFirstRequest!: () => void
      const finish = new Promise<void>((resolve) => { finishFirstRequest = resolve })
      await page.route("**/api/chat/stream", async (route) => {
        requests.push(route.request().postDataJSON() as ChatRequest)
        if (requests.length === 1) await finish
        const frames: [string, unknown][] = [
          ["session", { session_id: sessionId }],
          ["meta", { character_id: guest.id, character_name: guest.name }],
        ]
        if (requests.length === 1) frames.push(["token", { text: "Partial response" }], ["error", { detail: "Connection lost" }])
        else frames.push(["token", { text: "I'm here." }], ["done", {
          session_id: sessionId, message: "I'm here.", character_id: guest.id, character_name: guest.name,
        }])
        await route.fulfill({ contentType: "text/event-stream", body: sse(frames) })
      })

      await page.goto("/chat?character=" + host.id + "&scene=" + scene.id + "&session=" + sessionId)
      const address = page.getByRole("combobox", { name: "Address" })
      await expect(address).toContainText("Auto")
      const header = await page.getByRole("group", { name: "Chat controls" }).boundingBox()
      expect(header?.height).toBeLessThan(110)
      await page.getByRole("button", { name: "View cast" }).click()
      await expect(page.getByText(guest.name, { exact: true }).last()).toBeVisible()
      await page.keyboard.press("Escape")
      await address.click()
      await page.getByRole("option", { name: guest.name }).click()
      const input = page.getByRole("textbox", { name: "Message" })
      await expect(input).toHaveAttribute("placeholder", new RegExp(guest.name))
      await input.fill("Are you there?")
      await page.getByRole("button", { name: "Send", exact: true }).click()
      await expect.poll(() => requests.length).toBe(1)
      const transcript = page.getByRole("region", { name: "Conversation transcript" })
      await transcript.evaluate((element) => { element.scrollTop = 0 })
      const jump = page.getByRole("button", { name: "Jump to latest" })
      await expect(jump).toBeVisible()
      finishFirstRequest()
      await expect(transcript.getByText("Connection lost")).toHaveCount(1)
      expect(await transcript.evaluate((element) => element.scrollTop)).toBeLessThan(48)
      await jump.click()
      await expect(transcript.getByText("Connection lost")).toBeInViewport()
      await expect(transcript.getByText("Partial response")).toHaveCount(0)
      await transcript.getByRole("button", { name: "Edit message" }).click()
      await expect(input).toHaveValue("Are you there?")
      await transcript.getByRole("button", { name: "Retry", exact: true }).click()
      await expect(transcript.getByText("I'm here.")).toBeVisible()
      await expect(transcript.getByText("Are you there?", { exact: true })).toHaveCount(1)
      expect(requests[1]).toMatchObject({
        client_turn_id: requests[0].client_turn_id, target_npc: guest.id, session_id: sessionId,
      })
    })
  })
}
