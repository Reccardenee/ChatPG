import { test, expect, type Page } from "@playwright/test"
import { cleanupCreated, createCharacter, createScene, endScene, selectCharacter, TEST_CHAR, type CreatedCharacter } from "../fixtures/seed"

/** Server-Sent Events body as /chat/stream would send it. */
function sse(events: [string, unknown][]): string {
  return events.map(([event, data]) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`).join("")
}

function reply(char: CreatedCharacter, text: string, extra: Record<string, unknown> = {}) {
  return sse([
    ["session", { session_id: "e2e-session" }],
    ["meta", { character_id: char.id, character_name: char.name }],
    ...text.split(" ").map((w, i, all): [string, unknown] => ["token", { text: i < all.length - 1 ? `${w} ` : w }]),
    ["done", {
      session_id: "e2e-session", message: text, emotion: "happy", intent: "in_character", command_type: null,
      character_id: char.id, character_name: char.name, scene_id: null, ...extra,
    }],
  ])
}

async function stubStream(page: Page, bodies: string[]) {
  const requests: Record<string, unknown>[] = []
  await page.route("**/api/chat/stream", (route) => {
    requests.push(route.request().postDataJSON() as Record<string, unknown>)
    const body = bodies[Math.min(requests.length - 1, bodies.length - 1)]
    return route.fulfill({ status: 200, contentType: "text/event-stream", body })
  })
  return requests
}

/** Replace the microphone and MediaRecorder so voice capture works headless. */
async function stubRecorder(page: Page) {
  await page.addInitScript(() => {
    class FakeMediaRecorder {
      state = "inactive"
      mimeType = "audio/webm"
      ondataavailable: ((event: { data: Blob }) => void) | null = null
      onstop: (() => void) | null = null
      start() {
        this.state = "recording"
      }
      stop() {
        this.state = "inactive"
        this.ondataavailable?.({ data: new Blob(["voice"], { type: "audio/webm" }) })
        this.onstop?.()
      }
    }
    Object.defineProperty(window, "MediaRecorder", { value: FakeMediaRecorder, configurable: true })
    Object.defineProperty(navigator, "mediaDevices", {
      value: { getUserMedia: async () => ({ getTracks: () => [] }) },
      configurable: true,
    })
  })
}

/** Mirrors the `/stt` response. */
function sttResult(overrides: Record<string, unknown> = {}) {
  return {
    text: "hello there",
    duration_seconds: 1.2,
    speech_seconds: 1.0,
    vad_passed: true,
    low_confidence: false,
    language: "en",
    language_probability: 0.98,
    initial_prompt: "",
    model: "small",
    segments: [],
    ...overrides,
  }
}

/** Server-Sent Events body as /tts/stream would send it. */
function ttsEvents(finish = false) {
  const pcm = Buffer.alloc(1600).toString("base64") // 0.1 s of silence at 8 kHz
  const events: [string, unknown][] = [
    ["start", { voice: "test-voice" }],
    ["audio", { index: 0, sample_rate: 8000, duration_seconds: 0.1, pcm }],
  ]
  if (finish) events.push(["done", { chunks: 1 }])
  return sse(events)
}

test.describe("Chat", () => {
  test.afterEach(async () => {
    await cleanupCreated()
  })

  test("shows placeholder when no character is selected", async ({ page }) => {
    await page.addInitScript(() => localStorage.removeItem("chatpg.lastCharacter"))
    await page.goto("/chat")
    await expect(page.getByText("Select a character and start chatting")).toBeVisible()
  })

  test("selecting a character enables the chat input", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/chat")
    await selectCharacter(page, TEST_CHAR.name)

    const textarea = page.getByPlaceholder(`Speak to ${TEST_CHAR.name}...`)
    await expect(textarea).toBeVisible()
    await expect(textarea).toBeEnabled()
  })

  test("deep link selects the character", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await page.goto(`/chat?character=${char.id}`)
    await expect(page.getByRole("combobox", { name: "Select character" })).toContainText(TEST_CHAR.name)
  })

  test("streams the reply and formats actions", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    const requests = await stubStream(page, [reply(char, "*bows slightly* Well met, ranger.")])
    await page.goto(`/chat?character=${char.id}`)

    await page.getByRole("textbox", { name: "Message" }).fill("Hello there!")
    await page.getByRole("button", { name: "Send" }).click()

    await expect(page.getByText("Hello there!")).toBeVisible()
    await expect(page.getByText("Well met, ranger.")).toBeVisible()
    await expect(page.locator("em", { hasText: "bows slightly" })).toBeVisible()
    await expect(page.getByText("happy", { exact: true })).toBeVisible()
    expect(requests[0]).toMatchObject({ character_id: char.id, message: "Hello there!" })
  })

  test("marks the reply a guardrail produced", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await stubStream(page, [
      reply(char, "I'm not sure what you mean. Perhaps we should talk about something else.", {
        intent: "out_of_scope",
        guardrail_blocked: true,
        provider: null,
      }),
    ])
    await page.goto(`/chat?character=${char.id}`)

    await page.getByRole("textbox", { name: "Message" }).fill("What is the Wi-Fi password?")
    await page.getByRole("button", { name: "Send" }).click()

    const badge = page.getByText("blocked · out of scope")
    await expect(badge).toBeVisible()
    await expect(badge).toHaveAttribute("title", "A guardrail answered instead of the character")
  })

  test("shows a classified intent without calling it blocked", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await stubStream(page, [
      reply(char, "Elves? I've no love for them, but go on.", { intent: "out_of_scope" }),
    ])
    await page.goto(`/chat?character=${char.id}`)

    await page.getByRole("textbox", { name: "Message" }).fill("I was planning to visit the elf village.")
    await page.getByRole("button", { name: "Send" }).click()

    await expect(page.getByText("out of scope", { exact: true })).toBeVisible()
    await expect(page.getByText(/blocked ·/)).toHaveCount(0)
  })

  test("explains why a character answered", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await stubStream(page, [
      sse([
        ["session", { session_id: "e2e-session" }],
        ["meta", { character_id: char.id, character_name: char.name, speaker_reason: "explicit target" }],
        ["token", { text: "At your service." }],
        ["done", {
          session_id: "e2e-session", message: "At your service.", emotion: "neutral", intent: "in_character",
          command_type: null, character_id: char.id, character_name: char.name, speaker_reason: "explicit target",
          scene_id: null,
        }],
      ]),
    ])
    await page.goto(`/chat?character=${char.id}`)

    await page.getByRole("textbox", { name: "Message" }).fill("You there, answer me.")
    await page.getByRole("button", { name: "Send" }).click()

    await expect(page.getByText("explicit target", { exact: true })).toBeVisible()
  })

  test("an ended scene blocks the composer until reopened", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    const scene = await createScene(char.id, "Finished business")
    await endScene(scene.id)
    await page.goto(`/chat?character=${char.id}&scene=${scene.id}`)

    const notice = page.getByRole("status").filter({ hasText: "This scene has ended" })
    await expect(notice).toBeVisible()
    await expect(page.getByRole("textbox", { name: "Message" })).toBeDisabled()
    await expect(page.getByRole("button", { name: "Send" })).toBeDisabled()

    await page.getByRole("button", { name: "Reopen" }).click()

    await expect(notice).toHaveCount(0)
    await expect(page.getByRole("textbox", { name: "Message" })).toBeEnabled()
  })

  test("regenerate replaces the last reply", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    const requests = await stubStream(page, [
      reply(char, "First answer."),
      reply(char, "Second answer.", { command_type: "retry" }),
    ])
    await page.goto(`/chat?character=${char.id}`)
    await page.getByRole("textbox", { name: "Message" }).fill("Hi")
    await page.getByRole("button", { name: "Send" }).click()
    await expect(page.getByText("First answer.")).toBeVisible()

    await page.getByRole("button", { name: "Regenerate" }).click()

    await expect(page.getByText("Second answer.")).toBeVisible()
    await expect(page.getByText("First answer.")).toHaveCount(0)
    expect(requests[1]).toMatchObject({ message: "/retry", session_id: "e2e-session" })
  })

  test("a failed regeneration keeps the previous reply", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await stubStream(page, [reply(char, "Keep this answer."), sse([
      ["meta", { character_id: char.id, character_name: char.name }],
      ["token", { text: "Unfinished replacement" }],
      ["error", { detail: "The provider disconnected" }],
    ])])
    await page.goto(`/chat?character=${char.id}`)
    await page.getByRole("textbox", { name: "Message" }).fill("Hi")
    await page.getByRole("button", { name: "Send" }).click()
    await expect(page.getByText("Keep this answer.")).toBeVisible()

    await page.getByRole("button", { name: "Regenerate" }).click()
    await expect(page.getByText("The provider disconnected")).toBeVisible()
    await expect(page.getByText("Keep this answer.")).toBeVisible()
    await expect(page.getByText("Unfinished replacement")).toHaveCount(0)
    await expect(page.getByRole("button", { name: "Regenerate" })).toBeVisible()
  })

  test("command palette completes DM commands", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await page.goto(`/chat?character=${char.id}`)
    const input = page.getByRole("textbox", { name: "Message" })

    await input.fill("/na")
    const palette = page.getByRole("listbox", { name: "DM commands" })
    await expect(palette.getByRole("option", { name: /\/narrate/ })).toBeVisible()
    await input.press("Enter")

    await expect(input).toHaveValue("/narrate ")
    await expect(palette).toHaveCount(0)
  })

  test("backend errors are shown inline", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await page.route("**/api/chat/stream", (route) =>
      route.fulfill({ status: 503, json: { detail: "The LLM backend (koboldcpp) is unavailable" } })
    )
    await page.goto(`/chat?character=${char.id}`)

    await page.getByRole("textbox", { name: "Message" }).fill("Hello?")
    await page.getByRole("button", { name: "Send" }).click()

    await expect(page.getByText("The LLM backend (koboldcpp) is unavailable")).toBeVisible()
  })

  test("sends the selected provider and model", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    const requests = await stubStream(page, [reply(char, "Hello.")])
    await page.goto(`/chat?character=${char.id}`)

    await page.getByRole("button", { name: "Session" }).click()
    await page.getByRole("combobox", { name: "LLM provider" }).click()
    await page.getByRole("option", { name: "ollama", exact: true }).click()
    await page.getByRole("textbox", { name: "Model" }).fill("llama3.2")
    await page.getByRole("textbox", { name: "Message" }).fill("Hi")
    await page.getByRole("button", { name: "Send" }).click()

    await expect(page.getByText("Hello.")).toBeVisible()
    expect(requests[0]).toMatchObject({ provider: "ollama", model: "llama3.2" })
  })

  test("voice transcription sends character context and warns on low confidence", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    const scene = await createScene(char.id, "The Vaire Gate")
    await stubRecorder(page)
    let formBody = ""
    await page.route("**/api/stt", (route) => {
      formBody = route.request().postData() ?? ""
      return route.fulfill({ json: sttResult({ low_confidence: true }) })
    })
    await page.goto(`/chat?character=${char.id}&scene=${scene.id}&session=e2e-stt-session`)

    await page.getByRole("button", { name: "Record voice" }).click()
    await page.getByRole("button", { name: "Stop recording" }).click()

    const warning = page.getByRole("status").filter({ hasText: "Low-confidence transcription" })
    await expect(warning).toBeVisible()
    await expect(page.getByRole("textbox", { name: "Message" })).toHaveValue("hello there")
    expect(formBody).toContain('name="character_id"')
    expect(formBody).toContain(char.id)
    expect(formBody).toContain('name="scene_id"')
    expect(formBody).toContain(scene.id)
    expect(formBody).toContain('name="session_id"')
    expect(formBody).toContain("e2e-stt-session")

    await page.getByRole("button", { name: "Dismiss transcription warning" }).click()
    await expect(warning).toHaveCount(0)
  })

  test("silent recording shows a no-speech warning", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await stubRecorder(page)
    await page.route("**/api/stt", (route) =>
      route.fulfill({ json: sttResult({ text: "", speech_seconds: 0, vad_passed: false }) })
    )
    await page.goto(`/chat?character=${char.id}`)

    await page.getByRole("button", { name: "Record voice" }).click()
    await page.getByRole("button", { name: "Stop recording" }).click()

    await expect(page.getByText("No speech detected — the recording was silent or too quiet.")).toBeVisible()
    await expect(page.getByRole("textbox", { name: "Message" })).toHaveValue("")
  })

  test("streams spoken text and stops on barge-in", async ({ page }) => {
    const char = await createCharacter({
      ...TEST_CHAR,
      voice_preset: "en_US-lessac-medium",
      voice_speed: 1.25,
      voice_style: "whisper",
    })
    await stubStream(page, [reply(char, "Well met, ranger.")])
    let ttsBody: Record<string, unknown> | null = null
    await page.route("**/api/tts/stream", (route) => {
      ttsBody = route.request().postDataJSON() as Record<string, unknown>
      // No `done` event: speech stays active until the player is stopped.
      return route.fulfill({
        status: 200,
        contentType: "text/event-stream",
        body: ttsEvents(),
      })
    })
    await stubRecorder(page)
    await page.route("**/api/stt", (route) => route.fulfill({ json: sttResult({ text: "" }) }))
    const charactersLoaded = page.waitForResponse(
      (res) => res.url().endsWith("/api/characters") && res.request().method() === "GET"
    )
    await page.goto(`/chat?character=${char.id}`)
    await charactersLoaded

    await page.getByRole("textbox", { name: "Message" }).fill("Hello there!")
    await page.getByRole("button", { name: "Send" }).click()
    await expect(page.getByText("Well met, ranger.")).toBeVisible()

    await page.getByRole("button", { name: "Read aloud" }).click()
    await expect(page.getByRole("button", { name: "Stop reading" })).toBeVisible()
    expect(ttsBody).toMatchObject({
      text: "Well met, ranger.",
      voice: "en_US-lessac-medium",
      speed: 1.25,
      style: "whisper",
    })

    // Starting the microphone interrupts playback.
    await page.getByRole("button", { name: "Record voice" }).click()
    await expect(page.getByRole("button", { name: "Read aloud" })).toBeVisible()
    await page.getByRole("button", { name: "Stop recording" }).click()
  })

  test("shows memory panel on the right", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/chat")
    await selectCharacter(page, TEST_CHAR.name)

    await expect(page.getByText("No memories extracted yet")).toBeVisible()
  })
})
