import { test, expect } from "@playwright/test"
import { cleanupCharacters, createCharacter, TEST_CHAR } from "../fixtures/seed"

const API = "http://localhost:8000"

test.describe("Scenes", () => {
  test.afterEach(async () => {
    await cleanupCharacters(API)
  })

  test("shows character selector before scenes", async ({ page }) => {
    await page.goto("/scenes")
    await expect(page.getByText("Select a character to view their scenes")).toBeVisible()
  })

  test("create a scene and see it in active tab", async ({ page }) => {
    await createCharacter(API, TEST_CHAR)
    await page.goto("/scenes")
    await page.waitForTimeout(500)

    await page.locator("button").filter({ hasText: "Select character" }).click()
    await page.waitForTimeout(300)
    await page.getByRole("option", { name: TEST_CHAR.name }).first().click()
    await page.waitForTimeout(300)

    await page.getByText("Create Scene").click()
    await page.waitForTimeout(500)

    await page.getByPlaceholder("Scene Name *").fill("Test Tavern")
    await page.getByRole("button", { name: "Create" }).click()
    await page.waitForTimeout(500)

    await expect(page.getByText("Test Tavern")).toBeVisible()
    await expect(page.getByText("active", { exact: true })).toBeVisible()
  })

  test("end a scene moves it to ended tab", async ({ page }) => {
    await createCharacter(API, TEST_CHAR)
    await page.goto("/scenes")
    await page.waitForTimeout(500)

    await page.locator("button").filter({ hasText: "Select character" }).click()
    await page.waitForTimeout(300)
    await page.getByRole("option", { name: TEST_CHAR.name }).first().click()
    await page.waitForTimeout(300)

    await page.getByText("Create Scene").click()
    await page.waitForTimeout(500)
    await page.getByPlaceholder("Scene Name *").fill("Battle")
    await page.getByRole("button", { name: "Create" }).click()
    await page.waitForTimeout(500)

    await page.getByRole("button", { name: "End" }).click()
    await page.waitForTimeout(500)

    await page.getByText("Ended").click()
    await expect(page.getByText("Battle")).toBeVisible()
  })
})
