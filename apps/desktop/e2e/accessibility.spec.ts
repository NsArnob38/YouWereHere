import { expect, test, type Locator, type Page } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { contrastAudit } from "./contrast";

const evidence = resolve(import.meta.dirname, "../../../runtime/evidence");
const title = "Synthetic show with a very long title " + "Unbroken".repeat(14);

async function fixtures(page: Page) {
  const connection = { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) };
  await page.addInitScript(connection => {
    const target = window as unknown as { isTauri: boolean; __TAURI_INTERNALS__: { invoke: (command: string) => Promise<unknown> } };
    target.isTauri = true; target.__TAURI_INTERNALS__ = { invoke: async command => command === "api_bootstrap" ? structuredClone(connection) : { phase: "ready", error_code: null } };
  }, connection);
  await page.route(`${connection.base_url}/**`, async route => {
    const path = new URL(route.request().url()).pathname;
    const item = { playable_id: "synthetic-playable", device_id: "synthetic-device", title: "Synthetic movie", identity_status: "confirmed", position_ms: 12000, duration_ms: 60000, completed: false };
    const body = path.endsWith("/ready") ? { status: "ready", components: { api: "ready", storage: "ready" } }
      : path.endsWith("/connectors") ? { vlc: { enabled: false, state: "disabled", error_code: null, last_observed_at: null, last_playback_state: null, port: 8080, automatic_enabled: false, credential_saved: false } }
      : path.endsWith("/sessions") ? { items: [{ ...item, id: "synthetic-session", source: "simulation", state: "paused", active_time_ms: 1000 }], next_cursor: null }
      : path.endsWith("/progress") ? { items: [item], next_cursor: null }
      : path.endsWith("/local-library") ? { items: [{ id: "synthetic-show", title, kind: "series", playable_count: 1 }], next_cursor: null }
      : path.endsWith("/local-library/synthetic-show") ? { items: [{ id: "synthetic-episode", playable_id: "p", title: "Synthetic E01", kind: "episode", season_number: 1, episode_number: 1, position_ms: 0, last_session_id: null }], seasons: [1], next_cursor: null }
      : { items: [], next_cursor: null };
    await route.fulfill({ status: route.request().method() === "OPTIONS" ? 204 : 200, headers: {
      "Access-Control-Allow-Origin": "http://127.0.0.1:1420", "Access-Control-Allow-Headers": "authorization,content-type", "Access-Control-Allow-Methods": "GET,POST",
    }, contentType: "application/json", body: route.request().method() === "OPTIONS" ? "" : JSON.stringify(body) });
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Synthetic movie", level: 2 })).toBeVisible();
}

async function tabTo(page: Page, target: Locator) {
  for (let count = 0; count < 65; count++) {
    if (await target.evaluate(element => element === document.activeElement)) return;
    await page.keyboard.press("Tab");
  }
  throw new Error("Keyboard target was not reachable within one bounded tab cycle");
}

test("grouped history opens by keyboard and wraps long local folder paths", async ({ page }, testInfo) => {
  await fixtures(page);
  const path = "D:\\Archive\\" + "LongFolder".repeat(12) + "\\Example\\Season 2\\Example.S02E01.mkv";
  const pastSession = "11111111-2222-4333-8444-555555555555";
  await page.route("**/api/v1/sessions?**", route => {
    const query = new URL(route.request().url()).searchParams;
    const local = {
      id: pastSession, playable_id: "local", device_id: "synthetic-device", title: "Example · Episode 1",
      identity_status: "confirmed", position_ms: 8000, completed: false, state: "paused",
      active_time_ms: 1000, source: "vlc", file_path: path, started_at: "2026-12-08T12:00:00.000Z",
      history_key: "file:synthetic-device:example",
    };
    const youtube = { ...local, id: "youtube", playable_id: "youtube", source: "youtube",
      title: "YouTube fixture", history_key: "youtube:Fixture0001", file_path: null, started_at: "2026-12-07T12:00:00.000Z" };
    const items = query.get("history") === "local" ? [local] : [local, youtube];
    return route.fulfill({
      status: route.request().method() === "OPTIONS" ? 204 : 200,
      headers: { "Access-Control-Allow-Origin": "http://127.0.0.1:1420", "Access-Control-Allow-Headers": "authorization" },
      contentType: "application/json",
      body: route.request().method() === "OPTIONS" ? "" : JSON.stringify({ items, next_cursor: null }),
    });
  });
  await page.getByRole("button", { name: "History", exact: true }).click();
  const local = page.getByRole("button", { name: "Local files", exact: true });
  await tabTo(page, local);
  await page.keyboard.press("Enter");
  const season = page.getByRole("button", { name: /^Season 2/ });
  await expect(season).toHaveAttribute("aria-expanded", "false");
  await tabTo(page, season);
  await page.keyboard.press("Enter");
  await expect(season).toBeFocused();
  await expect(page.getByRole("heading", { name: "Example · Episode 1" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("history-desktop.png") });
  await page.setViewportSize({ width: 320, height: 900 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.setViewportSize({ width: 1100, height: 900 });
  await page.evaluate(() => {
    const target = window as unknown as { __TAURI_INTERNALS__: { invoke: (command: string, args?: unknown) => Promise<unknown> } };
    const invoke = target.__TAURI_INTERNALS__.invoke;
    target.__TAURI_INTERNALS__.invoke = async (command, args) => {
      if (command === "native_player_available") return true;
      if (command === "native_player") return null;
      return invoke(command, args);
    };
  });
  await page.route(`**/api/v1/local-playback/from-history/${pastSession}`, async route => {
    const preflight = route.request().method() === "OPTIONS";
    if (!preflight) expect(route.request().method()).toBe("POST");
    await route.fulfill({
      status: preflight ? 204 : 200,
      headers: {
        "Access-Control-Allow-Origin": "http://127.0.0.1:1420",
        "Access-Control-Allow-Headers": "authorization",
        "Access-Control-Allow-Methods": "POST",
      },
      contentType: "application/json",
      body: preflight ? "" : JSON.stringify({
        id: "native-local-asset", playable_id: "local", kind: "video", title: "Example · Episode 1",
        position_ms: 8000, last_session_id: "rewatch", season_number: null, episode_number: null,
      }),
    });
  });
  await page.getByRole("button", { name: "Play Example · Episode 1 in MediaMark" }).click();
  const player = page.getByRole("region", { name: "Player: Example · Episode 1" });
  await expect(player.getByText("Ready. Press Play to resume.")).toBeVisible();
  await expect(player.getByText("0:08", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Play Example · Episode 1 in MediaMark" })).toBeDisabled();
});

test("keyboard navigation, skip link, show details and search keep a logical focus destination", async ({ page }) => {
  await fixtures(page);
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
  await tabTo(page, page.getByRole("button", { name: "Library", exact: true }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Your library." })).toBeFocused();
  const card = page.getByRole("button", { name: `Open ${title}`, exact: true });
  await expect(card).toBeVisible(); await tabTo(page, card); await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: title, exact: true })).toBeFocused();
  await page.keyboard.press("Tab"); await expect(page.getByRole("combobox", { name: "Season", exact: true })).toBeFocused();
  await tabTo(page, page.getByRole("button", { name: "All shows & movies" })); await page.keyboard.press("Enter");
  await expect(page.getByRole("searchbox")).toBeFocused();
  await tabTo(page, card); await page.keyboard.press("Enter");
  await tabTo(page, page.getByRole("button", { name: "Search library", exact: true })); await page.keyboard.press("Enter");
  await expect(page.getByRole("searchbox")).toBeFocused();
  await tabTo(page, page.getByRole("button", { name: "Connections", exact: true })); await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Connections." })).toBeFocused();
  await tabTo(page, page.getByLabel("VLC HTTP password", { exact: true }));
  await page.keyboard.type("jkmfl"); await expect(page.getByLabel("VLC HTTP password")).toHaveValue("jkmfl");
  await page.keyboard.press("Shift+Tab"); await expect(page.getByLabel("VLC HTTP port", { exact: true })).toBeFocused();
});

test("long titles and controls reflow at 320px and at 200 percent CSS zoom", async ({ page }) => {
  await fixtures(page);
  mkdirSync(evidence, { recursive: true });
  for (const [width, zoom] of [[320, 1], [640, 2]] as const) {
    await page.setViewportSize({ width, height: 900 });
    await page.evaluate(zoom => { document.body.style.zoom = String(zoom); }, zoom);
    for (const name of ["Home", "Library", "Connections"]) {
      await page.getByRole("button", { name, exact: true }).click();
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      if (name === "Library") {
        await page.getByRole("button", { name: `Open ${title}`, exact: true }).click();
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      }
    }
    await page.screenshot({ path: resolve(evidence, `a11y-reflow-${width}.png`), fullPage: true });
  }
});

test("a prior search request cannot steal focus after service reconnection", async ({ page }) => {
  await fixtures(page);
  await page.getByRole("button", { name: "Search library", exact: true }).click();
  await expect(page.getByRole("searchbox")).toBeFocused();
  let ready = false;
  await page.route("**/api/v1/ready", route => route.fulfill({ status: ready ? 200 : 503,
    headers: { "Access-Control-Allow-Origin": "http://127.0.0.1:1420", "Access-Control-Allow-Headers": "authorization" },
    contentType: "application/json", body: JSON.stringify(ready ? { status: "ready", components: { api: "ready", storage: "ready" } } : { error: { code: "storage_unavailable" } }) }));
  const navigation = page.getByRole("button", { name: "Connections", exact: true });
  await navigation.focus();
  await expect(page.getByRole("button", { name: "Restart local service" })).toBeVisible();
  ready = true;
  await expect(page.getByRole("searchbox")).toBeVisible();
  await expect(navigation).toBeFocused();
});


test("enabled text and control boundaries meet scoped contrast checks, with visible keyboard focus", async ({ page }) => {
  await fixtures(page); await page.setViewportSize({ width: 1440, height: 1000 });
  const audits = [];
  mkdirSync(evidence, { recursive: true });
  for (const name of ["Home", "Library", "Connections"]) {
    await page.getByRole("button", { name, exact: true }).click();
    if (name === "Library") await expect(page.getByRole("searchbox")).toBeVisible();
    if (name === "Connections") await expect(page.getByLabel("VLC HTTP password")).toBeVisible();
    const audit = await contrastAudit(page); audits.push({ page: name, ...audit });
    expect(audit.failures).toEqual([]); expect(audit.textChecked).toBeGreaterThan(5);
    await tabTo(page, name === "Connections" ? page.getByLabel("VLC HTTP password") : page.getByRole("button", { name: "Search library", exact: true }));
    const focus = await page.evaluate(() => {
      const element = document.activeElement!, style = getComputedStyle(element), rect = element.getBoundingClientRect();
      return { visible: element.matches(":focus-visible"), width: style.outlineWidth, style: style.outlineStyle, color: style.outlineColor, inside: rect.left >= 0 && rect.right <= innerWidth && rect.top >= 0 && rect.bottom <= innerHeight };
    });
    expect(focus).toMatchObject({ visible: true, width: "2px", style: "solid", inside: true });
    await page.screenshot({ path: resolve(evidence, `a11y-focus-${name.toLowerCase()}.png`), fullPage: true });
  }
  writeFileSync(resolve(evidence, "a11y-contrast.json"), JSON.stringify(audits, null, 2));
});
