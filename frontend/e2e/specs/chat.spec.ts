import { test, expect } from "@playwright/test"
import { cleanupCharacters, createCharacter, TEST_CHAR } from "../fixtures/seed"

const API = "http://localhost:8000"

test.describe("Chat", () => {
  test.afterEach(async () => {
    await cleanupCharacters(API)
  })

  test("shows placeholder when no character is selected", async ({ page }) => {
    await page.goto("/chat")
    await expect(page.getByText("Select a character and start chatting")).toBeVisible()
  })

  test("selecting a character enables the chat input", async ({ page }) => {
    await createCharacter(API, TEST_CHAR)
    await page.goto("/chat")
    await page.waitForTimeout(500)

    await page.locator("button").filter({ hasText: "Select character" }).click()
    await page.waitForTimeout(300)

    await page.getByRole("option", { name: TEST_CHAR.name }).click()
    await page.waitForTimeout(300)

    const textarea = page.getByPlaceholder(`Speak to ${TEST_CHAR.name}...`)
    await expect(textarea).toBeVisible()
    await expect(textarea).toBeEnabled()
  })

  test("sending a message shows it in the chat", async ({ page }) => {
    await createCharacter(API, TEST_CHAR)
    await page.goto("/chat")
    await page.waitForTimeout(500)

    await page.locator("button").filter({ hasText: "Select character" }).click()
    await page.waitForTimeout(300)
    await page.getByRole("option", { name: TEST_CHAR.name }).click()
    await page.waitForTimeout(300)

    const textarea = page.getByPlaceholder(`Speak to ${TEST_CHAR.name}...`)
    await textarea.fill("Hello there!")
    await page.getByRole("button").filter({ has: page.locator("svg.lucide-send") }).click()

    await expect(page.getByText("Hello there!")).toBeVisible()
  })

  test("shows memory panel on the right", async ({ page }) => {
    await createCharacter(API, TEST_CHAR)
    await page.goto("/chat")
    await page.waitForTimeout(500)

    await page.locator("button").filter({ hasText: "Select character" }).click()
    await page.waitForTimeout(300)
    await page.getByRole("option", { name: TEST_CHAR.name }).click()
    await page.waitForTimeout(300)

    await expect(page.getByText("No memories extracted yet")).toBeVisible()
  })
})
