import { test, expect } from "@playwright/test"
import { cleanupCharacters, createCharacter, TEST_CHAR } from "../fixtures/seed"

const API = "http://localhost:8000"

test.describe("Memories", () => {
  test.afterEach(async () => {
    await cleanupCharacters(API)
  })

  test("shows character selector before memories", async ({ page }) => {
    await page.goto("/memories")
    await expect(page.getByText("Select a character to view their memories")).toBeVisible()
  })

  test("shows empty state for character with no conversations", async ({ page }) => {
    await createCharacter(API, TEST_CHAR)
    await page.goto("/memories")
    await page.waitForTimeout(500)

    await page.locator("button").filter({ hasText: "Select character" }).click()
    await page.waitForTimeout(300)
    await page.getByRole("option", { name: TEST_CHAR.name }).first().click()
    await page.waitForTimeout(500)

    await expect(page.getByText("No memories yet. Have a conversation first!")).toBeVisible()
  })

  test("shows memory type filter and search when character is selected", async ({ page }) => {
    await createCharacter(API, TEST_CHAR)
    await page.goto("/memories")
    await page.waitForTimeout(500)

    await page.locator("button").filter({ hasText: "Select character" }).click()
    await page.waitForTimeout(300)
    await page.getByRole("option", { name: TEST_CHAR.name }).first().click()
    await page.waitForTimeout(500)

    await expect(page.getByText("All Types")).toBeVisible()
    await expect(page.getByPlaceholder("Search memories...")).toBeVisible()
  })
})
