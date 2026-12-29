import { test, expect } from "@playwright/test"
import { API, cleanupCreated, createCharacter, TEST_CHAR, TEST_CHAR_2 } from "../fixtures/seed"

test.describe("Dashboard", () => {
  test.afterEach(async () => {
    await cleanupCreated()
  })

  test("shows metric cards on load", async ({ page }) => {
    await page.goto("/")
    for (const label of ["characters", "scenes", "messages", "memories"]) {
      await expect(page.getByTestId(`metric-${label}`)).toBeVisible()
    }
  })

  test("character count reflects the backend", async ({ page }) => {
    const before = (await (await fetch(`${API}/stats`)).json()) as { characters: number }
    await createCharacter(TEST_CHAR)
    await createCharacter(TEST_CHAR_2)

    await page.goto("/")
    await expect(page.getByTestId("metric-characters")).toHaveText(String(before.characters + 2))
  })

  test("quick action buttons navigate correctly", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/")

    await page.getByText("New Character", { exact: true }).click()
    await expect(page.getByRole("dialog", { name: "Create Character" })).toBeVisible()

    await page.goto("/")
    await page.getByText("New Scene", { exact: true }).click()
    await expect(page.getByRole("dialog", { name: "Create Scene" })).toBeVisible()

    await page.goto("/")
    await page.getByText("Start Chatting", { exact: true }).last().click()
    await expect(page).toHaveURL(/\/chat/)
  })

  test("recent conversations link back into the chat", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    const res = await fetch(`${API}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ character_id: char.id, message: "/narrate The forest falls silent." }),
    })
    const { session_id } = (await res.json()) as { session_id: string }

    await page.goto("/")
    await page.getByRole("link", { name: /The forest falls silent/ }).click()

    await expect(page).toHaveURL(new RegExp(`session=${session_id}`))
    await expect(page.getByText("The forest falls silent.")).toBeVisible()
  })

  test("characters overview section shows avatars", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await createCharacter(TEST_CHAR_2)

    await page.goto("/")
    const main = page.locator("main")
    await expect(main.getByText("Characters Overview")).toBeVisible()
    await expect(main.getByText(TEST_CHAR.name)).toBeVisible()
    await expect(main.getByText(TEST_CHAR_2.name)).toBeVisible()
  })
})
