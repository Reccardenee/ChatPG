import { test, expect } from "@playwright/test"

test.describe("Navigation", () => {
  test("sidebar shows all nav links and health indicators", async ({ page }) => {
    await page.goto("/")

    const sidebar = page.locator("aside")
    await expect(sidebar).toBeVisible()

    await expect(sidebar.getByText("ARE")).toBeVisible()
    await expect(sidebar.getByText("AI Roleplay Engine")).toBeVisible()

    const links = ["Dashboard", "Characters", "Chat", "Scenes", "Memories", "Lorebook"]
    for (const link of links) {
      await expect(sidebar.getByRole("link", { name: link })).toBeVisible()
    }

    await expect(sidebar.getByText("Backend:")).toBeVisible()
    await expect(sidebar.getByText("LLM:")).toBeVisible()
  })

  test("clicking sidebar links navigates to correct pages", async ({ page }) => {
    await page.goto("/")

    const navigations = [
      { label: "Characters", url: "/characters" },
      { label: "Chat", url: "/chat" },
      { label: "Scenes", url: "/scenes" },
      { label: "Memories", url: "/memories" },
      { label: "Lorebook", url: "/documents" },
    ]

    for (const { label, url } of navigations) {
      await page.getByRole("link", { name: label }).click()
      await expect(page).toHaveURL(url)
    }
  })
})
