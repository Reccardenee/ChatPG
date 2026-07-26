import { test, expect } from "@playwright/test"
import { cleanupCharacters, createCharacter, TEST_CHAR, TEST_CHAR_2 } from "../fixtures/seed"

const API = "http://localhost:8000"

test.describe("Characters", () => {
  test.afterEach(async () => {
    await cleanupCharacters(API)
  })

  test("create a character via the dialog", async ({ page }) => {
    await page.goto("/characters")

    await page.getByText("Create Character").click()
    await page.waitForTimeout(300)

    await page.getByPlaceholder("Name *").fill(TEST_CHAR.name)
    await page.getByPlaceholder("Race").fill(TEST_CHAR.race)
    await page.getByPlaceholder("Class").fill(TEST_CHAR.character_class)
    await page.getByPlaceholder("Alignment").fill(TEST_CHAR.alignment)

    await page.getByText("Create", { exact: true }).click()
    await page.waitForTimeout(500)

    await expect(page.getByText(TEST_CHAR.name).first()).toBeVisible()
  })

  test("multi-character list shows all created characters", async ({ page }) => {
    await createCharacter(API, TEST_CHAR)
    await createCharacter(API, TEST_CHAR_2)

    await page.goto("/characters")
    await page.waitForTimeout(500)

    await expect(page.getByText(TEST_CHAR.name)).toBeVisible()
    await expect(page.getByText(TEST_CHAR_2.name)).toBeVisible()
  })

  test("delete a character removes it from the list", async ({ page }) => {
    await createCharacter(API, TEST_CHAR)
    await page.goto("/characters")
    await page.waitForTimeout(500)

    await expect(page.getByText(TEST_CHAR.name)).toBeVisible()

    await page.getByRole("button", { name: "Delete" }).click()
    await page.waitForTimeout(500)

    await expect(page.getByText(TEST_CHAR.name)).not.toBeVisible()
  })

  test("edit a character updates its name", async ({ page }) => {
    await createCharacter(API, TEST_CHAR)
    await page.goto("/characters")
    await page.waitForTimeout(500)

    await page.getByRole("button", { name: "Edit" }).click()
    await page.waitForTimeout(300)

    const nameInput = page.getByPlaceholder("Name *")
    await nameInput.clear()
    await nameInput.fill("Updated Elf")

    await page.getByText("Save Changes").click()
    await page.waitForTimeout(500)

    await expect(page.getByText("Updated Elf")).toBeVisible()
  })
})
