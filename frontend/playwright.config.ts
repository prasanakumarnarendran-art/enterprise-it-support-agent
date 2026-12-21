import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests",
  workers: 1,
  timeout: 45000,
  use: { channel: process.platform === "win32" ? "msedge" : undefined, baseURL: "http://127.0.0.1:5173" },
  webServer: [
    {
      command: process.platform === "win32" ? "..\\.venv\\Scripts\\python.exe -m tests.browser_server" : "python -m tests.browser_server",
      cwd: "../backend",
      url: "http://127.0.0.1:8199/health",
    },
    {
      command: "npm run dev",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: true,
    },
  ],
});
