import { test, expect } from "@playwright/test"
import {
  cleanupCreated,
  createCharacter,
  createScene,
  selectCharacter,
  TEST_CHAR,
  TEST_CHAR_2,
} from "../fixtures/seed"

test.describe("Scenes", () => {
  test.afterEach(async () => {
    await cleanupCreated()
  })

  test("shows character selector before scenes", async ({ page }) => {
    await page.goto("/scenes")
    await expect(page.getByText("Select a character to view their scenes")).toBeVisible()
    await expect(page.getByRole("button", { name: "Create Scene" })).toBeDisabled()
  })

  test("create a scene and see it in active tab", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/scenes")
    await selectCharacter(page, TEST_CHAR.name)

    await page.getByRole("button", { name: "Create Scene" }).click()
    const dialog = page.getByRole("dialog")
    await dialog.getByPlaceholder("Scene Name *").fill("Test Tavern")
    await dialog.getByRole("button", { name: "Create", exact: true }).click()

    const card = page.getByTestId("scene-card").filter({ hasText: "Test Tavern" })
    await expect(card).toBeVisible()
    await expect(card.getByText("active", { exact: true })).toBeVisible()
  })

  test("end a scene moves it to ended tab", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await createScene(char.id, "Battle")
    await page.goto("/scenes")
    await selectCharacter(page, TEST_CHAR.name)

    const card = page.getByTestId("scene-card").filter({ hasText: "Battle" })
    await card.getByRole("button", { name: "End" }).click()

    await page.getByRole("tab", { name: /Ended/ }).click()
    await expect(page.getByTestId("scene-card").filter({ hasText: "Battle" }).getByText("ended", { exact: true })).toBeVisible()
  })

  test("add a participant to a scene", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await createCharacter(TEST_CHAR_2)
    await createScene(char.id, "Council")
    await page.goto("/scenes")
    await selectCharacter(page, TEST_CHAR.name)

    const card = page.getByTestId("scene-card").filter({ hasText: "Council" })
    await card.getByRole("button", { name: "Add participant" }).click()
    // The picker closes itself once a character is chosen.
    await card.getByRole("combobox", { name: "Add participant" }).click()
    await page.getByRole("option", { name: TEST_CHAR_2.name, exact: true }).click()

    await expect(card.getByText(TEST_CHAR_2.name)).toBeVisible()
  })
})
