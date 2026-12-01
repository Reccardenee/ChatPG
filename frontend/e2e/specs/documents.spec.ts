import { test, expect } from "@playwright/test"
import { API, cleanupCreated, createCharacter, createDocument, selectCharacter, TEST_CHAR } from "../fixtures/seed"

const LORE =
  "The Sunstone is kept in the north tower of the keep. " +
  "Only the warden may enter the tower without an escort.\n\n" +
  "The river gate closes at dusk; the ferryman waits until the last bell."

test.describe("Lorebook", () => {
  // The first ingest in a fresh E2E backend may load the embedding model.
  test.describe.configure({ timeout: 180_000 })

  test.afterEach(async () => {
    await cleanupCreated()
  })

  test("shows character selector before documents", async ({ page }) => {
    await page.goto("/documents")
    await expect(page.getByText("Select a character to view their lorebook")).toBeVisible()
  })

  test("shows empty state for a character with no documents", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/documents")
    await selectCharacter(page, TEST_CHAR.name)

    await expect(page.getByText("No documents yet.")).toBeVisible()
  })

  test("previews chunks and adds a pasted document", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/documents")
    await selectCharacter(page, TEST_CHAR.name)

    await page.getByRole("button", { name: "Add Document" }).click()
    const dialog = page.getByRole("dialog")
    await dialog.getByLabel("Document text").fill(LORE)
    await dialog.getByLabel("Document title").fill("Sunstone notes")
    await dialog.getByRole("button", { name: "Preview chunks" }).click()

    await expect(dialog.getByText(/#1 · chars/)).toBeVisible()
    await expect(dialog.getByText(/1 chunk ·/)).toBeVisible()

    await dialog.getByRole("button", { name: "Save document" }).click()

    const card = page.getByTestId("document-card").filter({ hasText: "Sunstone notes" })
    await expect(card).toBeVisible({ timeout: 120_000 })
    await expect(card).toContainText("1 chunk")
  })

  test("views and deletes a document", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await createDocument(char.id, "Sunstone notes", LORE)
    await page.goto("/documents")
    await selectCharacter(page, TEST_CHAR.name)

    const card = page.getByTestId("document-card").filter({ hasText: "Sunstone notes" })
    await card.getByRole("button", { name: "View document" }).click()
    const dialog = page.getByRole("dialog")
    await expect(dialog.getByText(/north tower of the keep/)).toBeVisible()
    await dialog.getByRole("button", { name: "Done" }).click()

    await card.getByRole("button", { name: "Delete document" }).click()
    const confirm = page.getByRole("alertdialog")
    await confirm.getByRole("button", { name: "Delete" }).click()

    await expect(page.getByText("No documents yet.")).toBeVisible()
  })

  test("uploads a markdown file", async ({ page }) => {
    await createCharacter(TEST_CHAR)
    await page.goto("/documents")
    await selectCharacter(page, TEST_CHAR.name)

    await page.getByRole("button", { name: "Add Document" }).click()
    const dialog = page.getByRole("dialog")
    await dialog.getByRole("tab", { name: "Upload file" }).click()
    await dialog.getByLabel("Document file").setInputFiles({
      name: "notes.md",
      mimeType: "text/markdown",
      buffer: Buffer.from(LORE, "utf-8"),
    })
    await dialog.getByLabel("Document title").fill("Markdown lore")
    await dialog.getByRole("button", { name: "Preview chunks" }).click()
    await expect(dialog.getByText(/#1 · chars/)).toBeVisible()

    await dialog.getByRole("button", { name: "Save document" }).click()

    const card = page.getByTestId("document-card").filter({ hasText: "Markdown lore" })
    await expect(card).toBeVisible()
    await expect(card).toContainText("notes.md")
  })

  test("marks a document as private", async ({ page }) => {
    const char = await createCharacter(TEST_CHAR)
    await page.goto("/documents")
    await selectCharacter(page, TEST_CHAR.name)

    await page.getByRole("button", { name: "Add Document" }).click()
    const dialog = page.getByRole("dialog")
    await dialog.getByLabel("Document text").fill(LORE)
    await dialog.getByLabel("Document title").fill("Hidden Sunstone notes")
    await dialog.getByRole("switch", { name: "Private document" }).click()
    await dialog.getByRole("button", { name: "Save document" }).click()

    const card = page.getByTestId("document-card").filter({ hasText: "Hidden Sunstone notes" })
    await expect(card).toBeVisible({ timeout: 120_000 })
    await expect(card.getByText("private", { exact: true })).toBeVisible()

    const documents = await (await fetch(`${API}/documents/character/${char.id}`)).json()
    expect(documents[0].secret).toBe(true)
  })
})
