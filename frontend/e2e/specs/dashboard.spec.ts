import { test, expect } from "@playwright/test"
import { cleanupCharacters, createCharacter, TEST_CHAR, TEST_CHAR_2 } from "../fixtures/seed"

const API = "http://localhost:8000"

test.describe("Dashboard", () => {
  test.afterEach(async () => {
    await cleanupCharacters(API)
  })

  test("shows metric cards on load", async ({ page }) => {
    await page.goto("/")
    const main = page.locator("main")
    const grid = main.locator("div.grid.grid-cols-4")
    await expect(grid.getByText("Characters")).toBeVisible()
    await expect(grid.getByText("Scenes")).toBeVisible()
    await expect(grid.getByText("Messages")).toBeVisible()
    await expect(grid.getByText("Memories")).toBeVisible()
  })

  test("character count updates when characters exist", async ({ page }) => {
    await createCharacter(API, TEST_CHAR)
    await createCharacter(API, TEST_CHAR_2)

    await page.goto("/")
    const main = page.locator("main")
    await expect(main.getByText("2")).toBeVisible({ timeout: 10000 })
  })

  test("quick action buttons navigate correctly", async ({ page }) => {
    await page.goto("/")

    await page.getByText("New Character").click()
    await expect(page).toHaveURL("/characters")

    await page.goto("/")
    await page.getByText("New Scene").click()
    await expect(page).toHaveURL("/scenes")

    await page.goto("/")
    await page.getByText("Start Chatting").click()
    await expect(page).toHaveURL("/chat")
  })

  test("characters overview section shows avatars", async ({ page }) => {
    await createCharacter(API, TEST_CHAR)
    await createCharacter(API, TEST_CHAR_2)

    await page.goto("/")
    const main = page.locator("main")
    await expect(main.getByText("Characters Overview")).toBeVisible()
    await expect(main.getByText(TEST_CHAR.name)).toBeVisible({ timeout: 10000 })
    await expect(main.getByText(TEST_CHAR_2.name)).toBeVisible({ timeout: 10000 })
  })
})
