import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

for (const width of [1280, 390]) {
  test("Employee support at " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 820 });
    // Redirect all API requests to a rollback-only server. Keep real credentials out of tests.
    await page.route("**/api/**", async (route) => {
      const original = new URL(route.request().url());
      const response = await route.fetch({
        url:
          "http://127.0.0.1:8199" +
          original.pathname.slice(4) +
          original.search,
      });
      await route.fulfill({ response });
    });
    const click = async (name: string) =>
      page.getByRole("button", { name, exact: true }).click();
    const menu = async () => {
      if (width < 851) await click("Open navigation");
    };
    const email = randomUUID() + "@example.com",
      password = randomUUID();
    const fill = async () => {
      await page.locator("[name=email]").fill(email);
      await page.locator("[name=password]").fill(password);
    };
    await page.goto("/");
    await click("Create account");
    await page.locator("[name=name]").fill("Priya");
    await fill();
    await page.locator("form .primary").click();
    await expect(page.getByText("Hello, Priya.")).toBeVisible();
    await click("Wi-Fi issues");
    await click("Send message");
    await expect(page.getByText("Test agent reply")).toBeVisible();
    await page.reload();
    await menu();
    await click("My Wi-Fi keeps disconnecting.");
    await expect(page.getByText("Test agent reply")).toBeVisible();
    const modes = page.getByLabel("Chat mode");
    await modes.selectOption("/langgraph/chat");
    await page.getByLabel("Message", { exact: true }).fill("My VPN is down");
    await click("Send message");
    await expect(
      page.getByText(/Simulation: VPN session expired/),
    ).toBeVisible();
    await modes.selectOption("/chat");
    await page.getByLabel("Message", { exact: true }).fill("Please help");
    await click("Send message");
    await expect(page.getByText("Test direct reply")).toBeVisible();
    for (const decision of ["Decline", "Approve & create"]) {
      await click("New ticket");
      await page.locator("dialog textarea").fill("Wi-Fi outage");
      await click("Review request");
      if (decision === "Approve & create") {
        await click("Close");
        await page.reload();
        await menu();
        await click("My tickets");
        await expect(page.getByText("Pending approvals")).toBeVisible();
        await click("Review ticket");
        await expect(page.locator("dialog")).toContainText("Wi-Fi outage");
      }
      await click(decision);
      await expect(page.locator("dialog")).not.toBeVisible();
      if (decision === "Decline")
        await expect(page.getByText(/Request declined/)).toBeVisible();
    }
    await expect(page.locator("article")).toHaveCount(1);
    await expect(page.getByText("Wi-Fi outage")).toBeVisible();
    await menu();
    await click("My usage");
    await expect(page.getByText("Reported tokens")).toBeVisible();
    await expect(page.getByText(/diagnose_vpn/)).toBeVisible();
    await expect(page.locator("article")).toHaveCount(3);
    await menu();
    await click("Active sessions");
    await expect(page.getByText("This session")).toBeVisible();
    await page.locator("article button").click();
    await expect(page.getByText("Welcome back")).toBeVisible();
    await fill();
    await page.locator("form .primary").click();
    await expect(page.getByText("Hello, Priya.")).toBeVisible();
    await menu();
    await click("My tickets");
    await expect(page.getByText("Wi-Fi outage")).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
  });
}
