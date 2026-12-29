import { test, expect } from "@playwright/test"
import { API, cleanupByName, cleanupCreated, createCharacter, TEST_CHAR, TEST_CHAR_2 } from "../fixtures/seed"

test.describe("Characters", () => {
  test.afterEach(async () => {
    await cleanupCreated()
    await cleanupByName(TEST_CHAR.name, "Updated Elf", "Imported Gnome", "Styled Elf")
  })

  test("create a character via the dialog", async ({ page }) => {
    await page.goto("/characters")

    await page.getByRole("button", { name: "Create Character" }).click()
    const dialog = page.getByRole("dialog", { name: "Create Character" })
    await dialog.getByRole("button", { name: "Customize" }).click()
    await dialog.getByPlaceholder("Name *").fill(TEST_CHAR.name)
    await dialog.getByPlaceholder("Race").fill(TEST_CHAR.race)
    await dialog.getByPlaceholder("Class").fill(TEST_CHAR.character_class)
    await dialog.getByPlaceholder("Alignment").fill(TEST_CHAR.alignment)
    await dialog.getByRole("button", { name: "Create", exact: true }).click()

    await expect(dialog).toBeHidden()
    await expect(page.getByTestId("character-card").filter({ hasText: TEST_CHAR.name })).toBeVisible()
  })

  test("clicking outside the create dialog keeps the draft", async ({ page }) => {
    await page.goto("/characters")

    await page.getByRole("button", { name: "Create Character" }).click()
    const dialog = page.getByRole("dialog", { name: "Create Character" })
    const nameInput = dialog.getByPlaceholder("Name *")
    await nameInput.fill("Draft Elf")

    // The backdrop is a pointer target; it must not discard the form.
    await page.mouse.click(20, 20)

    await expect(dialog).toBeVisible()
    await expect(nameInput).toHaveValue("Draft Elf")
  })

  test("multi-character list shows all created characters", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await createCharacter(TEST_CHAR_2)

    await page.goto("/characters")
    await expect(page.getByTestId("character-card").filter({ hasText: TEST_CHAR.name })).toBeVisible()
    await expect(page.getByTestId("character-card").filter({ hasText: TEST_CHAR_2.name })).toBeVisible()
  })

  test("delete a character removes it from the list", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/characters")
    const card = page.getByTestId("character-card").filter({ hasText: TEST_CHAR.name })
    await expect(card).toBeVisible()

    await card.getByRole("button", { name: `Delete ${TEST_CHAR.name}` }).click()
    const confirm = page.getByRole("alertdialog")
    await expect(confirm).toContainText(`Delete ${TEST_CHAR.name}?`)
    await confirm.getByRole("button", { name: "Delete" }).click()

    await expect(card).toHaveCount(0)
  })

  test("edit a character updates its name", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/characters")

    await page.getByRole("button", { name: `Edit ${TEST_CHAR.name}` }).click()
    const nameInput = page.getByPlaceholder("Name *")
    await nameInput.fill("Updated Elf")
    await page.getByRole("button", { name: "Save Changes" }).click()

    await expect(page.getByTestId("character-card").filter({ hasText: "Updated Elf" })).toBeVisible()
  })

  test("cancelling the delete confirmation keeps the character", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/characters")
    const card = page.getByTestId("character-card").filter({ hasText: TEST_CHAR.name })
    await card.getByRole("button", { name: `Delete ${TEST_CHAR.name}` }).click()
    await page.getByRole("alertdialog").getByRole("button", { name: "Cancel" }).click()
    await expect(card).toBeVisible()
  })

  test("saves a voice style on the character", async ({ page }) => {
    await page.goto("/characters")

    await page.getByRole("button", { name: "Create Character" }).click()
    const dialog = page.getByRole("dialog", { name: "Create Character" })
    await dialog.getByPlaceholder("Name *").fill("Styled Elf")
    await dialog.getByRole("button", { name: "Customize" }).click()
    await dialog.getByRole("tab", { name: "Voice" }).click()
    await dialog.getByRole("combobox", { name: "Voice style" }).click()
    await page.getByRole("option", { name: "Whisper", exact: true }).click()
    await dialog.getByRole("button", { name: "Create", exact: true }).click()
    await expect(dialog).toBeHidden()

    await page.getByRole("button", { name: "Edit Styled Elf" }).click()
    const edit = page.getByRole("dialog", { name: "Edit Styled Elf" })
    await edit.getByRole("tab", { name: "Voice" }).click()
    await expect(edit.getByRole("combobox", { name: "Voice style" })).toContainText("Whisper")
  })

  test("adds a private goal and marks it done", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await page.goto("/characters")
    await page.getByRole("button", { name: `Edit ${TEST_CHAR.name}` }).click()
    const dialog = page.getByRole("dialog", { name: `Edit ${TEST_CHAR.name}` })
    await dialog.getByRole("tab", { name: "Goals" }).click()

    await dialog.getByRole("textbox", { name: "Goal" }).fill("Find the stolen ledger")
    await dialog.getByRole("combobox", { name: "Goal priority" }).click()
    await page.getByRole("option", { name: "High", exact: true }).click()
    await expect(dialog.getByRole("switch", { name: "Private goal" })).toBeChecked()
    await dialog.getByRole("button", { name: "Add goal" }).click()

    await expect(dialog.getByText("Find the stolen ledger")).toBeVisible()
    await expect(dialog.getByText("private", { exact: true })).toBeVisible()

    const goals = await (await fetch(`${API}/characters/${char.id}/goals`)).json()
    expect(goals).toHaveLength(1)
    expect(goals[0]).toMatchObject({
      text: "Find the stolen ledger",
      priority: "high",
      secret: true,
      status: "active",
      scene_id: null,
    })

    await dialog.getByRole("button", { name: "Done" }).click()
    // The button flips once the mutation lands; without this the fetch below can
    // race the PATCH and read the old status.
    await expect(dialog.getByRole("button", { name: "Reopen" })).toBeVisible()
    const all = await (
      await fetch(`${API}/characters/${char.id}/goals?include_inactive=true`)
    ).json()
    expect(all[0].status).toBe("achieved")
  })

  test("import a character sheet", async ({ page }) => {
    await page.goto("/characters")
    await page.getByTestId("import-file").setInputFiles({
      name: "gnome.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify({ name: "Imported Gnome", race: "Gnome", class: "Wizard" })),
    })
    await expect(page.getByTestId("character-card").filter({ hasText: "Imported Gnome" })).toBeVisible()
  })
})
