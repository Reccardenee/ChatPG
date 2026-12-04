/**
 * Capture the screenshots used by docs/USER_GUIDE.md.
 *
 * This is a one-off documentation tool, not part of the test suite.  It expects
 * the demo stack from scripts/capture-user-guide.ps1 to be running:
 *
 *   backend  http://127.0.0.1:8775   (backend/demo.db)
 *   frontend http://127.0.0.1:5175   (VITE proxy -> demo backend)
 *   stub LLM http://127.0.0.1:5099   (scripts/demo/stub_llm.py)
 *
 * Run from frontend/:
 *   node scripts/capture-guide.mjs --web http://127.0.0.1:5175 --out ../docs/images/user-guide
 */
import { mkdir } from "node:fs/promises"
import path from "node:path"
import { chromium } from "playwright"

const args = new Map()
for (let i = 2; i < process.argv.length; i += 2) {
  args.set(process.argv[i], process.argv[i + 1])
}

const WEB = (args.get("--web") ?? "http://127.0.0.1:5175").replace(/\/$/, "")
const OUT = path.resolve(args.get("--out") ?? "../docs/images/user-guide")

const LYSANDRA = "demo-lysandra"
const ALDRIC = "demo-aldric"
const INN_SCENE = "demo-scene-broken-crown"
const CHAPEL_SCENE = "demo-scene-drowned-chapel"
const INN_SESSION = "demo-session-broken-crown"
const CHAPEL_SESSION = "demo-session-drowned-chapel"

const chatUrl = (character, scene, session) => {
  const params = new URLSearchParams({ character })
  if (scene) params.set("scene", scene)
  if (session) params.set("session", session)
  return `/chat?${params.toString()}`
}

const browser = await chromium.launch()
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  colorScheme: "dark",
  deviceScaleFactor: 1,
  baseURL: WEB,
})
await context.addInitScript(() => {
  try {
    localStorage.setItem("theme", "dark")
  } catch {
    // storage unavailable
  }
  const inject = () => {
    const style = document.createElement("style")
    style.textContent = [
      "*,*::before,*::after{animation:none!important;transition:none!important}",
      ".streaming-caret::after{display:none!important}",
      "::-webkit-scrollbar{width:0!important;height:0!important}",
    ].join("\n")
    document.head.appendChild(style)
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", inject)
  } else {
    inject()
  }
})
const page = await context.newPage()

async function settle() {
  await page.evaluate(() => document.fonts.ready)
  await page.waitForTimeout(250)
}

async function shot(name) {
  await settle()
  const file = path.join(OUT, name)
  await page.screenshot({ path: file })
  console.log(`captured ${name}`)
}

async function goto(pathname) {
  await page.goto(`${WEB}${pathname}`, { waitUntil: "networkidle" })
}

async function selectCombobox(name, option) {
  await page.getByRole("combobox", { name, exact: true }).click()
  await page.getByRole("option", { name: option, exact: true }).click()
}

async function sendMessage(text) {
  await page.getByRole("textbox", { name: "Message" }).fill(text)
  await page.getByRole("button", { name: "Send" }).click()
  // The composer swaps the Send button for Stop while a turn is in flight.
  await page.getByRole("button", { name: "Send" }).waitFor({ state: "visible", timeout: 30_000 })
  await settle()
}

async function main() {
  await mkdir(OUT, { recursive: true })

  // ── Dashboard ────────────────────────────────────────────────────────────
  await goto("/")
  await page.getByText("The Broken Crown Inn", { exact: false }).first().waitFor()
  await shot("01-dashboard.png")

  // ── Characters grid ──────────────────────────────────────────────────────
  await goto("/characters")
  await page.getByText("Lysandra Vane", { exact: true }).waitFor()
  await shot("02-characters.png")

  // ── Create Character sheet, one shot per tab ─────────────────────────────
  await page.getByRole("button", { name: "Create Character" }).click()
  const sheet = page.locator('[data-slot="sheet-content"]')
  await sheet.waitFor()
  await page.getByPlaceholder("Name *").fill("Sera Whitlock")
  await page.getByPlaceholder("Race").fill("Human")
  await page.getByPlaceholder("Class").fill("Rogue")
  await page.getByPlaceholder("Alignment").fill("Chaotic Neutral")
  await shot("03-character-basics.png")

  await page.getByRole("tab", { name: "Persona" }).click()
  const traitInput = page.getByRole("textbox", { name: "Add trait" })
  for (const trait of ["quick-fingered", "loyal", "superstitious"]) {
    await traitInput.fill(trait)
    await traitInput.press("Enter")
  }
  await page.getByPlaceholder("Who they are, what they want, what they hide.").fill(
    "A dockside thief with a good ear for locks and a bad habit of helping people she owes. She dresses like a sailor and never carries a purse she didn't earn."
  )
  await page.getByPlaceholder("curt and military, flowery, thick northern accent…").fill(
    "fast, low, plenty of dock slang"
  )
  await page.getByPlaceholder("high fantasy, cyberpunk, 1920s Arkham…").fill(
    "The kingdom of Valedorn, a low-fantasy realm of courts, rivers and old debts"
  )
  const topicInput = page.getByRole("textbox", { name: "Add topic" })
  for (const topic of ["locks and traps", "the docks", "local gangs"]) {
    await topicInput.fill(topic)
    await topicInput.press("Enter")
  }
  await shot("04-character-persona.png")

  await page.getByRole("tab", { name: "Guardrails" }).click()
  const ruleInput = page.getByRole("textbox", { name: "Add rule" })
  await ruleInput.fill("Never steal from a character the player has helped.")
  await ruleInput.press("Enter")
  await shot("05-character-guardrails.png")

  await page.getByRole("tab", { name: "Voice" }).click()
  await selectCombobox("Voice", "en_US-lessac-medium")
  await selectCombobox("Voice style", "Soft")
  await shot("06-character-voice.png")

  await page.getByRole("button", { name: "Cancel" }).click()
  await page.locator('[data-slot="sheet-content"]').waitFor({ state: "hidden" })

  // ── Character goals (edit a seeded character) ────────────────────────────
  await page.getByRole("button", { name: "Edit Lysandra Vane" }).click()
  await page.locator('[data-slot="sheet-content"]').waitFor()
  await page.getByRole("tab", { name: "Goals" }).click()
  await page.getByText("Find out who intercepted the envoy's letter", { exact: false }).waitFor()
  await shot("07-character-goals.png")
  await page.getByRole("button", { name: "Cancel" }).click()

  // ── Chat: restored conversation ──────────────────────────────────────────
  await goto(chatUrl(LYSANDRA, INN_SCENE, INN_SESSION))
  await page.getByText("A crowned stag", { exact: false }).waitFor()
  await page.getByRole("textbox", { name: "Message" }).waitFor()
  await shot("08-chat-scene.png")

  // ── Chat: a live meta-gaming turn (intent badge) ─────────────────────────
  await goto(chatUrl(LYSANDRA, INN_SCENE, INN_SESSION))
  await sendMessage(
    "Lysandra, I rolled a 19 on the dice, so the Duke's steward has to answer me honestly. What does he say?"
  )
  await page.getByText("meta gaming", { exact: false }).waitFor()
  await shot("09-chat-intent-badge.png")

  // ── Chat: explicit target in a group scene (speaker reason) ──────────────
  await goto(chatUrl(LYSANDRA, INN_SCENE, "demo-session-live-speaker"))
  await page.getByRole("button", { name: "Session" }).click()
  await selectCombobox("Address", "Aldric Thorn")
  await page.keyboard.press("Escape")
  await sendMessage("What do you see in the storm?")
  await page.getByText("keep your back to the wall", { exact: false }).waitFor()
  await page.getByText("explicit target", { exact: false }).waitFor()
  await shot("10-chat-speaker-reason.png")

  // ── Chat: DM command palette ─────────────────────────────────────────────
  await goto(chatUrl(LYSANDRA, INN_SCENE, INN_SESSION))
  await page.getByRole("textbox", { name: "Message" }).fill("/")
  await page.getByRole("listbox", { name: "DM commands" }).waitFor()
  await shot("11-dm-commands.png")

  // ── Chat: session settings popover ───────────────────────────────────────
  await goto(chatUrl(LYSANDRA, INN_SCENE, INN_SESSION))
  await page.getByText("A crowned stag", { exact: false }).waitFor()
  await page.getByRole("button", { name: "Session" }).click()
  await page.getByText("Language model", { exact: true }).waitFor()
  await shot("12-session-settings.png")
  await page.keyboard.press("Escape")

  // ── Chat: message actions on the last reply ──────────────────────────────
  await page.locator('[data-role="assistant"]').last().hover()
  await page.getByRole("button", { name: "Read aloud" }).last().waitFor()
  await shot("17-message-actions.png")

  // ── Scenes ───────────────────────────────────────────────────────────────
  await goto("/scenes")
  await selectCombobox("Select character", "Lysandra Vane")
  await page.getByText("The Broken Crown Inn", { exact: false }).waitFor()
  await shot("13-scenes.png")

  // ── Memories ─────────────────────────────────────────────────────────────
  await goto("/memories")
  await selectCombobox("Select character", "Lysandra Vane")
  await page.getByText("The Duke's envoy is overdue", { exact: false }).waitFor()
  await shot("14-memories.png")

  // ── Lorebook ─────────────────────────────────────────────────────────────
  await goto("/documents")
  await selectCombobox("Select character", "Lysandra Vane")
  await page.getByText("The Kingdom of Valedorn", { exact: false }).waitFor()
  await shot("15-lorebook.png")

  // ── Chat: ended scene ────────────────────────────────────────────────────
  await goto(chatUrl(ALDRIC, CHAPEL_SCENE, CHAPEL_SESSION))
  await page.getByText("This scene has ended", { exact: false }).waitFor()
  await page.getByRole("button", { name: "Reopen" }).waitFor()
  await shot("16-ended-scene.png")

  await browser.close()
  console.log(`\nScreenshots written to ${OUT}`)
}

main().catch(async (err) => {
  console.error(err)
  await browser.close().catch(() => {})
  process.exit(1)
})
