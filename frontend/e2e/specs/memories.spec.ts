import { test, expect } from "@playwright/test"
import { API, cleanupCreated, createCharacter, createMemory, selectCharacter, TEST_CHAR } from "../fixtures/seed"

test.describe("Memories", () => {
  test.afterEach(async () => {
    await cleanupCreated()
  })

  test("shows character selector before memories", async ({ page }) => {
    await page.goto("/memories")
    await expect(page.getByText("Select a character to view their memories")).toBeVisible()
  })

  test("shows empty state for character with no conversations", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/memories")
    await selectCharacter(page, TEST_CHAR.name)

    await expect(page.getByText("No memories yet. Have a conversation first!")).toBeVisible()
  })

  test("shows memory type filter and search when character is selected", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/memories")
    await selectCharacter(page, TEST_CHAR.name)

    await expect(page.getByRole("combobox", { name: "Memory type" })).toBeVisible()
    await expect(page.getByPlaceholder("Search memories...")).toBeVisible()
  })

  test("search filters memories on the server", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await createMemory(char.id, "The blacksmith owes us money")
    await createMemory(char.id, "A dragon lives in the north")
    await page.goto("/memories")
    await selectCharacter(page, TEST_CHAR.name)
    await expect(page.getByTestId("memory-card")).toHaveCount(2)

    await page.getByPlaceholder("Search memories...").fill("dragon")
    await expect(page.getByTestId("memory-card")).toHaveCount(1)
    await expect(page.getByText("A dragon lives in the north")).toBeVisible()
  })

  test("add a memory manually", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/memories")
    await selectCharacter(page, TEST_CHAR.name)

    await page.getByRole("button", { name: "Add Memory" }).click()
    const dialog = page.getByRole("dialog")
    await dialog.getByPlaceholder("Summary *").fill("The ranger distrusts nobles")
    await dialog.getByRole("button", { name: "Save" }).click()

    await expect(page.getByTestId("memory-card").filter({ hasText: "The ranger distrusts nobles" })).toBeVisible()
  })

  test("marks a memory as private", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await page.goto("/memories")
    await selectCharacter(page, TEST_CHAR.name)

    await page.getByRole("button", { name: "Add Memory" }).click()
    const dialog = page.getByRole("dialog")
    await dialog.getByPlaceholder("Summary *").fill("The heir is hidden in the abbey")
    await dialog.getByRole("switch", { name: "Private memory" }).click()
    await dialog.getByRole("button", { name: "Save" }).click()

    const card = page.getByTestId("memory-card").filter({ hasText: "The heir is hidden" })
    await expect(card.getByText("private", { exact: true })).toBeVisible()

    const memories = await (await fetch(`${API}/memories/character/${char.id}`)).json()
    expect(memories[0].secret).toBe(true)
  })
})
