import { chromium, expect, test, type Locator, type Page } from "@playwright/test";
import { execFileSync, spawn } from "node:child_process";
import { cpSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { createInterface } from "node:readline";

const project = resolve(import.meta.dirname, "../../browser-extension");
const site = "https://episodes.example";
const other = "https://other-episodes.example";
const player = "https://episode-player.example";
const wrapperHost = "https://wrapper.example";
const streamHost = "https://stream.example";
const autoHost = "https://new-wrapper.example";
const autoStream = "https://new-stream.example";
const episode = site + "/watch/8";

function watchPage(heading: string, video: string) {
  return `<!doctype html><title>${heading}</title><main><h1>${heading}</h1>
    <video width="640" height="360" muted src="${video}"></video></main>`;
}

async function playAndPause(page: Page, seconds: number) {
  const video = await page.locator("iframe").count() ? page.frameLocator("iframe").locator("video") : page.locator("video");
  await samplePosition(video, seconds);
}

async function samplePosition(video: Locator, seconds: number) {
  await video.evaluate(async (video: HTMLVideoElement, seconds) => {
    if (!video.readyState) await new Promise(resolve => video.addEventListener("loadedmetadata", resolve, { once: true }));
    await video.play();
    const seeked = new Promise(resolve => video.addEventListener("seeked", resolve, { once: true }));
    video.currentTime = seconds;
    await seeked;
    video.pause();
  }, seconds);
}

test("an opted-in website saves its episode in MediaMark History", async ({ request }, info) => {
  test.setTimeout(90_000); // Browser restart, real-time checkpoints and nested player discovery.
  execFileSync(process.execPath, [resolve(project, "build.mjs")]);
  const extension = info.outputPath("extension");
  cpSync(resolve(project, "dist"), extension, { recursive: true });
  const manifestPath = resolve(extension, "manifest.json");
  const manifest = JSON.parse(readFileSync(manifestPath, "utf8"));
  // Grant only synthetic fixture hosts. The popup still has to opt in via the worker.
  manifest.host_permissions = [site, other, player, wrapperHost, streamHost, autoHost, autoStream, "http://127.0.0.1"].map(origin => origin + "/*");
  manifest.background = { service_worker: "fixture-worker.js", type: "module" };
  writeFileSync(manifestPath, JSON.stringify(manifest));
  const popupPath = resolve(extension, "popup.html");
  writeFileSync(popupPath, readFileSync(popupPath, "utf8").replace('src="site-popup.js"', 'src="fixture-popup.js"'));
  writeFileSync(resolve(extension, "fixture-popup.js"), `
    const query = chrome.tabs.query.bind(chrome.tabs);
    chrome.tabs.query = async () => query({url: (sessionStorage.getItem("second-site") ? "${other}" : "${site}") + "/*"});
    chrome.permissions.request = async ({origins}) => {
      document.documentElement.dataset.requested = origins.join(",");
      if (origins.join(",") === "https://*/*,http://127.0.0.1/*") {
        await chrome.storage.local.set({ fixtureUniversal: true });
        return true;
      }
      return JSON.stringify(origins) === JSON.stringify(["${site}/*", "http://127.0.0.1/*"]) ||
        JSON.stringify(origins) === JSON.stringify(["${other}/*", "http://127.0.0.1/*"]) ||
        ["${player}/*", "${wrapperHost}/*", "${streamHost}/*"].some(origin =>
          JSON.stringify(origins) === JSON.stringify([origin]));
    };
    chrome.permissions.remove = async ({origins}) => {
      document.documentElement.dataset.removed = origins.join(",");
      if (origins[0] === "https://*/*") {
        await chrome.storage.local.set({ fixtureUniversal: false });
        return true;
      }
      return JSON.stringify(origins) === JSON.stringify(["${site}/*"]);
    };
    await import("./site-popup.js");
  `);
  const launch = () => chromium.launchPersistentContext(info.outputPath("profile"), {
    ...(process.env.MEDIAMARK_TEST_BRAVE_EXE
      ? { executablePath: process.env.MEDIAMARK_TEST_BRAVE_EXE } : { channel: "chromium" }),
    args: [`--disable-extensions-except=${extension}`, `--load-extension=${extension}`, "--autoplay-policy=no-user-gesture-required"],
  });
  const python = resolve(project, "../../backend/.venv/Scripts/python.exe");
  const ffmpeg = execFileSync(python, ["-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"], { encoding: "utf8" }).trim();
  const coverPath = info.outputPath("cover.png");
  execFileSync(ffmpeg, ["-v", "error", "-f", "lavfi", "-i", "color=c=purple:size=160x240", "-frames:v", "1", coverPath]);
  const cover = readFileSync(coverPath).toString("base64");
  writeFileSync(resolve(extension, "fixture-worker.js"), `
    import "./pairing-worker.js";
    const contains = chrome.permissions.contains.bind(chrome.permissions);
    chrome.permissions.contains = async access => access.origins?.[0] === "https://*/*"
      ? (await chrome.storage.local.get("fixtureUniversal")).fixtureUniversal === true : contains(access);
    chrome.runtime.sendNativeMessage = async (host, message) => {
      if (host !== "io.mediamark.youtube" || message.kind !== "youtube_grant") throw new Error("invalid discovery");
      const { fixtureGrant } = await chrome.storage.local.get("fixtureGrant");
      return fixtureGrant ? { ready: true, grant: fixtureGrant } : { ready: false };
    };
    const originalFetch = globalThis.fetch.bind(globalThis);
    globalThis.fetch = (input, options) => {
      if (String(input) !== "${site}/cover.png") return originalFetch(input, options);
      if (options.credentials !== "omit" || options.redirect !== "error" || options.referrerPolicy !== "no-referrer") {
        throw new Error("Cover request leaked browsing context");
      }
      const image = Uint8Array.from(atob("${cover}"), byte => byte.charCodeAt(0));
      return Promise.resolve(new Response(image, { headers: { "Content-Type": "image/png" } }));
    };
  `);
  function clip(name: string, duration: number) {
    const path = info.outputPath(name + ".mp4");
    execFileSync(ffmpeg, ["-v", "error", "-f", "lavfi", "-i", "color=size=320x180:rate=1", "-t", String(duration),
      "-c:v", "libx264", "-g", "8", "-pix_fmt", "yuv420p", "-movflags", "+faststart", path]);
    return "data:video/mp4;base64," + readFileSync(path).toString("base64");
  }
  const video = clip("episode", 1440);
  const preview = clip("preview", 45);
  const metadata = `<title>Synthetic Series S02E08</title>
    <meta property="og:image" content="/square.png"><meta property="og:image:width" content="192">
    <meta property="og:image:height" content="192">
    <meta property="og:image" content="/cover.png"><meta property="og:image:width" content="160">
    <meta property="og:image:height" content="240">`;
  let context = await launch();
  const token = "a".repeat(64);
  const backend = spawn(python, ["tests/integration/browser_writer_fixture.py"], {
    cwd: resolve(project, "../../backend"), windowsHide: true,
  });
  const output: unknown[] = [];
  createInterface({ input: backend.stdout }).on("line", line => output.push(JSON.parse(line)));
  const exited = new Promise<number | null>(resolve => backend.once("exit", resolve));
  async function openSite() {
    await context.route(`${site}/**`, route => {
      const url = new URL(route.request().url());
      const frame = url.searchParams.has("embedded") ? player + "/video" : "/video";
      const body = url.pathname === "/watch/8"
        ? url.searchParams.has("embedded")
          ? `<!doctype html>${metadata}<div style="height:150vh"></div><iframe src="${frame}" width="640" height="360"></iframe>`
          : `<!doctype html>${metadata}<iframe width="640" height="360"></iframe>
            <script>
              addEventListener("load", () => setTimeout(() => {
                const playerDoc = document.querySelector("iframe").contentDocument;
                playerDoc.open();
                playerDoc.write(${JSON.stringify(watchPage("Embedded player", video))});
                playerDoc.close();
              }, 100), { once: true });
            </script>`
        : watchPage("Embedded player", url.pathname === "/preview" ? preview : video);
      return route.fulfill({ contentType: "text/html", body });
    });
    await context.route(`${other}/**`, route => route.fulfill({ contentType: "text/html", body:
      new URL(route.request().url()).searchParams.has("nested")
        ? `<!doctype html><title>Player</title><h1>Watch Other Show Episode 8 | Synthetic</h1><iframe src="${wrapperHost}/video.g" width="650" height="370"></iframe>`
        : watchPage("Other Show Episode 8", video) }));
    await context.route(`${wrapperHost}/video.g`, route => route.fulfill({ contentType: "text/html", body:
      `<!doctype html><button onclick="this.remove();document.querySelector('iframe').src='${streamHost}/embed/test'">Play</button>
      <iframe title="Nested playback" width="640" height="360"></iframe>` }));
    await context.route(`${streamHost}/embed/test`, route => route.fulfill({ contentType: "text/html", body:
      watchPage("Nested playback", video) }));
    await context.route(`${autoHost}/wrapper`, route => route.fulfill({ contentType: "text/html", body:
      `<button onclick="document.querySelector('iframe').src='${autoStream}/embed'">Start</button>
       <iframe width="640" height="360"></iframe>` }));
    await context.route(`${autoStream}/embed`, route => route.fulfill({ contentType: "text/html", body:
      watchPage("Automatic player", video) }));
    await context.route(`${player}/video`, route => route.fulfill({
      contentType: "text/html", body: watchPage("Cross-origin player", video),
    }));
    const page = await context.newPage();
    await page.goto(episode);
    return page;
  }
  try {
    let page = await openSite();
    let worker = context.serviceWorkers()[0] ?? await context.waitForEvent("serviceworker");
    const popupUrl = new URL("popup.html", worker.url()).href;
    const extensionOrigin = "chrome-extension://" + new URL(popupUrl).hostname;
    const desktopOrigin = "http://127.0.0.1:1420";
    backend.stdin.write(JSON.stringify({ origin: extensionOrigin, token, episodes: true,
      desktop_origin: desktopOrigin }) + "\n");
    await expect.poll(() => output.length).toBe(1);
    const discovery = output[0] as {
      port: number; grant: { token: string; episode_writer: { token: string } };
    };
    const connection = { base_url: `http://127.0.0.1:${discovery.port}`, token };
    async function provideDiscovery() {
      await worker.evaluate(async fixtureGrant => {
        const chrome = (globalThis as typeof globalThis & {
          chrome: { storage: { local: { set(value: { fixtureGrant: object }): Promise<void> } } };
        }).chrome;
        await chrome.storage.local.set({ fixtureGrant });
      }, discovery.grant);
    }
    await provideDiscovery();
    let popup = await context.newPage();
    await popup.goto(popupUrl);
    const captures = () => worker.evaluate(async () => {
      const api = (globalThis as typeof globalThis & {
        chrome: { storage: { local: { get(key: string): Promise<{ episodeSiteBookmarks?: { position: number }[] }> } } };
      }).chrome;
      return (await api.storage.local.get("episodeSiteBookmarks")).episodeSiteBookmarks ?? [];
    });
    await playAndPause(page, 200);
    expect(await captures()).toEqual([]);

    await popup.getByRole("button", { name: "Track this site", exact: true }).click();
    await expect(popup.getByRole("button", { name: "Stop tracking this site", exact: true })).toBeEnabled();
    await expect(popup.locator("html")).toHaveAttribute("data-requested", site + "/*,http://127.0.0.1/*");
    await page.goto(site + "/preview");
    await playAndPause(page, 30);
    expect(await captures()).toEqual([]);
    await page.goto(episode);
    await playAndPause(page, 754);
    async function secondsSaved() { return (await captures()).map(row => Math.floor(row.position / 1000)); }
    await expect.poll(secondsSaved).toEqual([754]);
    expect(await captures()).toEqual([expect.objectContaining({ host: "episodes.example" })]);
    const unrelated = await context.newPage();
    await unrelated.goto(other + "/watch/8");
    await playAndPause(unrelated, 700);
    expect(await captures()).toHaveLength(1);
    await unrelated.close();
    const historyUrl = connection.base_url + "/api/v1/sessions?history=anime";
    async function desktopPositions() {
      const response = await request.get(historyUrl, { headers: { Authorization: `Bearer ${token}` } });
      expect(response.ok()).toBe(true);
      const page = await response.json() as { items: { title: string; position_ms: number }[] };
      return page.items.map(row => [row.title, Math.floor(row.position_ms / 1000)]);
    }
    await expect.poll(desktopPositions).toEqual([["Synthetic Series S02E08", 754]]);
    const browser = { Origin: extensionOrigin };
    const wrongScope = await request.post(connection.base_url + "/api/v1/episode-observations", {
      headers: { ...browser, Authorization: `Bearer ${discovery.grant.token}` }, data: {},
    });
    expect(wrongScope.status()).toBe(401);
    const unauthorizedRead = await request.get(historyUrl, {
      headers: { ...browser, Authorization: `Bearer ${discovery.grant.episode_writer.token}` },
    });
    expect(unauthorizedRead.status()).toBe(403);
    await popup.reload();
    await expect(popup.getByText("Saved in MediaMark · Synthetic Series S02E08 · 12:34")).toBeVisible();

    const desktop = await context.newPage();
    await desktop.addInitScript(connection => {
      const target = window as unknown as { isTauri: boolean;
        __TAURI_INTERNALS__: { invoke: (command: string, args?: object) => Promise<unknown> } };
      target.isTauri = true;
      target.__TAURI_INTERNALS__ = { invoke: async (command, args) => {
        if (command === "open_episode_bookmark") sessionStorage.setItem("resume", JSON.stringify(args));
        return command === "api_bootstrap" ? connection : { phase: "ready", error_code: null };
      } };
    }, connection);
    await desktop.goto(desktopOrigin);
    await desktop.getByRole("button", { name: "Continue as guest" }).click();
    await desktop.getByRole("button", { name: "History", exact: true }).click();
    await desktop.getByRole("button", { name: "Anime websites", exact: true }).click();
    await desktop.getByRole("button", { name: /^Synthetic Series / }).click();
    await desktop.getByRole("button", { name: /^Season 2 / }).click();
    await expect(desktop.getByRole("heading", { name: "Episode 8" })).toBeVisible();
    await expect(desktop.getByText("12:34", { exact: true })).toBeVisible();
    await expect(desktop.getByText(/^episodes\.example ·/)).toBeVisible();
    const artwork = desktop.locator(".episode-cover img");
    await expect(artwork).toBeVisible();
    await expect.poll(() => artwork.evaluate((image: HTMLImageElement) => image.naturalHeight)).toBe(240);
    const currentHistory = await request.get(historyUrl, { headers: { Authorization: `Bearer ${token}` } });
    const coverId = (await currentHistory.json()).items[0].episode_cover_id;
    const privateCover = await request.get(connection.base_url + "/api/v1/episode-covers/" + coverId);
    expect(privateCover.status()).toBe(401);

    await desktop.getByRole("button", { name: "Resume in Brave" }).click();
    const resume = await desktop.evaluate(() => JSON.parse(sessionStorage.getItem("resume")!));
    expect(resume).toMatchObject({ host: "episodes.example", path: "/watch/8", brave: true });
    expect(Math.floor(resume.positionMs / 1000)).toBe(754);
    const reopenedPage = await context.newPage();
    await reopenedPage.goto(`https://${resume.host}${resume.path}#mediamark=${resume.positionMs}`);
    const resumed = reopenedPage.frameLocator("iframe").locator("video");
    await resumed.evaluate((video: HTMLVideoElement) => {
      video.addEventListener("seeked", () => {
        setTimeout(() => { video.currentTime = 0; }, 250);
      }, { once: true });
      return video.play();
    });
    await expect.poll(() => resumed.evaluate((video: HTMLVideoElement) => video.currentTime)).toBeGreaterThanOrEqual(754);
    await expect(reopenedPage).toHaveURL(episode);
    await expect.poll(() => resumed.evaluate((video: HTMLVideoElement) => video.currentTime)).toBeGreaterThan(755);
    const beforeHide = await resumed.evaluate((video: HTMLVideoElement) => Math.floor(video.currentTime));
    await reopenedPage.close();
    await expect.poll(async () => Number((await desktopPositions())[0][1])).toBeGreaterThanOrEqual(beforeHide);
    const afterHide = await desktopPositions();

    await page.goto(episode + "?embedded=1");
    await playAndPause(page, 700);
    expect(await desktopPositions()).toEqual(afterHide);
    await popup.reload();
    const allowPlayer = popup.getByRole("button", { name: "Allow player on episode-player.example" });
    await expect(popup.getByText(/This site uses an embedded player/)).toBeVisible();
    await allowPlayer.click();
    await expect(allowPlayer).toBeHidden();
    await playAndPause(page, 710);
    await expect.poll(desktopPositions).toEqual([["Synthetic Series S02E08", 710]]);

    await context.close();
    context = await launch();
    page = await openSite();
    await playAndPause(page, 720);
    await expect.poll(desktopPositions).toEqual([["Synthetic Series S02E08", 720]]);
    worker = context.serviceWorkers()[0] ?? await context.waitForEvent("serviceworker");
    await expect.poll(secondsSaved).toEqual([720]);

    // Simulate Chrome dropping the registration while keeping the user's opt-in.
    const registration = "mediamark-episode-episodes.example";
    await worker.evaluate(async id => {
      const chrome = (globalThis as typeof globalThis & {
        chrome: { scripting: { unregisterContentScripts(filter: { ids: string[] }): Promise<void> } };
      }).chrome;
      await chrome.scripting.unregisterContentScripts({ ids: [id] });
    }, registration);
    await page.reload();
    await expect.poll(() => worker.evaluate(async id => {
      const chrome = (globalThis as typeof globalThis & {
        chrome: { scripting: { getRegisteredContentScripts(filter: { ids: string[] }): Promise<unknown[]> } };
      }).chrome;
      return (await chrome.scripting.getRegisteredContentScripts({ ids: [id] })).length;
    }, registration)).toBe(1);
    await playAndPause(page, 690);
    await expect.poll(desktopPositions).toEqual([["Synthetic Series S02E08", 690]]);
    popup = await context.newPage();
    await popup.goto(popupUrl);
    await expect(popup.getByRole("button", { name: "Stop tracking this site", exact: true })).toBeEnabled();
    await popup.getByRole("button", { name: "Stop tracking this site", exact: true }).click();
    await expect(popup.getByRole("button", { name: "Track this site", exact: true })).toBeEnabled();
    await expect(popup.locator("html")).toHaveAttribute("data-removed", site + "/*");
    await page.reload();
    await playAndPause(page, 900);
    expect(await secondsSaved()).toEqual([690]);
    const secondSite = await context.newPage();
    await secondSite.goto(other + "/watch/8?nested=1");
    await popup.evaluate(() => sessionStorage.setItem("second-site", "yes"));
    await popup.reload();
    await popup.getByRole("button", { name: "Track this site", exact: true }).click();
    await expect(popup.getByRole("button", { name: "Stop tracking this site", exact: true })).toBeEnabled();
    await expect(popup.locator("#episode-site-heading")).toHaveText("other-episodes.example");
    await secondSite.evaluate(() => {
      const frame = document.querySelector("iframe")!;
      frame.after(frame.cloneNode());
    });
    await popup.reload();
    await expect(popup.getByRole("button", { name: "Stop tracking this site", exact: true })).toBeEnabled();
    await expect(popup.locator("#episode-player-access")).toBeHidden();
    await secondSite.locator("iframe").last().evaluate(frame => frame.remove());
    await popup.reload();
    await popup.getByRole("button", { name: "Allow player on wrapper.example" }).click();
    await expect(popup.getByRole("button", { name: "Allow player on wrapper.example" })).toBeHidden();
    await secondSite.reload();
    const wrapper = secondSite.frameLocator("iframe");
    const playback = wrapper.frameLocator("iframe").locator("video");
    await wrapper.getByRole("button", { name: "Play", exact: true }).click();
    await expect(playback).toBeVisible();
    await samplePosition(playback, 700);
    expect(await secondsSaved()).toEqual([690]);
    await popup.reload();
    await popup.getByRole("button", { name: "Allow player on stream.example" }).click();
    await expect(popup.getByRole("button", { name: "Allow player on stream.example" })).toBeHidden();
    await secondSite.locator("iframe").evaluate((frame, url) => frame.setAttribute("src", url), player + "/video");
    await popup.reload();
    await popup.getByRole("button", { name: "Allow player on episode-player.example" }).click();
    await expect(popup.locator("#episode-player-access")).toBeHidden();
    await secondSite.reload();
    await wrapper.getByRole("button", { name: "Play", exact: true }).click();
    await samplePosition(playback, 733);
    await expect.poll(secondsSaved).toEqual([733, 690]);
    await expect.poll(desktopPositions).toEqual([["Other Show Episode 8 | Synthetic", 733], ["Synthetic Series S02E08", 690]]);
    await secondSite.goto("about:blank");
    await secondSite.goto(other + "/watch/8?nested=1#mediamark=733000");
    await secondSite.evaluate(() => history.replaceState(null, "", location.pathname + location.search));
    await wrapper.getByRole("button", { name: "Play", exact: true }).click();
    await playback.evaluate((video: HTMLVideoElement) => video.play());
    await expect.poll(() => playback.evaluate((video: HTMLVideoElement) => video.currentTime)).toBeGreaterThanOrEqual(733);
    await expect.poll(() => playback.evaluate((video: HTMLVideoElement) => video.currentTime)).toBeGreaterThan(735);
    // A reused player and stale tab title must follow the top page's route.
    await secondSite.evaluate(() => {
      document.title = "Other Show Episode 1166 English Subbed";
      history.pushState(null, "", "/other-show-episode-1166-english-subbed/");
    });
    await playback.evaluate((video: HTMLVideoElement) => video.pause());
    await samplePosition(playback, 800);
    await expect.poll(desktopPositions).toContainEqual(["Other Show Episode 1166 English Subbed", 800]);
    await secondSite.evaluate(() => history.pushState(null, "", "/other-show-episode-1167-english-subbed/"));
    await popup.reload();
    await expect(popup.locator("#episode-site-status")).toContainText("No save confirmed for this page");
    await popup.close();
    await samplePosition(playback, 37);
    await expect.poll(desktopPositions).toContainEqual(["Other Show Episode 1167 English Subbed", 37]);
    popup = await context.newPage();
    await popup.goto(popupUrl);
    await popup.evaluate(() => sessionStorage.setItem("second-site", "yes"));
    await popup.reload();
    await expect(popup.getByRole("button", { name: "Save current position" })).toHaveCount(0);
    await expect(popup.locator("#episode-site-status")).toContainText("Saved in MediaMark · Other Show Episode 1167 English Subbed · 0:37");
    expect(await desktopPositions()).toContainEqual(["Other Show Episode 1166 English Subbed", 800]);
    await secondSite.goto(other + "/other-show-episode-1167-english-subbed/");
    await secondSite.evaluate(() => {
      document.title = document.querySelector("h1")!.textContent = "Other Show Episode 1167 English Subbed";
    });
    await playAndPause(secondSite, 49);
    await expect.poll(desktopPositions).toContainEqual(["Other Show Episode 1167 English Subbed", 49]);
    await secondSite.evaluate(() => history.pushState(null, "", "/other-show-episode-1166-english-subbed/"));
    await playAndPause(secondSite, 810);
    await expect.poll(desktopPositions).toContainEqual(["Other Show Episode 1166 English Subbed", 810]);
    await secondSite.goto(other + "/sky-harbor-season-2-episode-7-english-subbed/");
    await secondSite.evaluate(() => {
      document.title = document.querySelector("h1")!.textContent = "Sky Harbor Season 2 Episode 7 English Subbed";
    });
    await popup.reload();
    await expect(popup.locator("#episode-site-status")).toContainText("No save confirmed for this page");
    await popup.close();
    await secondSite.locator("video").evaluate((video: HTMLVideoElement) => { video.currentTime = 1141; });
    await expect.poll(desktopPositions).toContainEqual(["Sky Harbor Season 2 Episode 7 English Subbed", 1141]);
    const direct = secondSite.locator("video");
    await direct.evaluate((video: HTMLVideoElement) => video.play());
    await expect.poll(async () => (await desktopPositions()).some(([name, seconds]) =>
      name === "Sky Harbor Season 2 Episode 7 English Subbed" && Number(seconds) > 1141
    ), { timeout: 10000 }).toBe(true);
    const pausedAt = await direct.evaluate((video: HTMLVideoElement) => {
      video.pause();
      return Math.floor(video.currentTime);
    });
    await expect.poll(desktopPositions).toContainEqual(["Sky Harbor Season 2 Episode 7 English Subbed", pausedAt]);
    popup = await context.newPage();
    await popup.goto(popupUrl);
    await popup.evaluate(() => sessionStorage.setItem("second-site", "yes"));
    await popup.reload();
    await expect(popup.getByRole("button", { name: "Save current position" })).toHaveCount(0);
    await expect(popup.locator("#episode-site-status")).toContainText("Saved in MediaMark · Sky Harbor Season 2 Episode 7 English Subbed · 19:");
    await popup.getByRole("button", { name: "Enable automatic player access" }).click();
    await expect(popup.getByRole("button", { name: "Disable automatic player access" })).toBeEnabled();
    await expect(popup.locator("html")).toHaveAttribute("data-requested", "https://*/*,http://127.0.0.1/*");
    await popup.close();
    await page.reload();
    await playAndPause(page, 999);
    expect(await secondsSaved()).not.toContain(999);
    await secondSite.goto(other + "/watch/8?nested=1");
    await secondSite.locator("iframe").evaluate((frame, src) => frame.setAttribute("src", src), autoHost + "/wrapper");
    await wrapper.getByRole("button", { name: "Start" }).click();
    await expect(playback).toBeVisible();
    await playback.evaluate(async (video: HTMLVideoElement) => {
      await video.play();
      video.currentTime = 841;
    });
    await expect.poll(async () => (await secondsSaved())[0], { timeout: 11000 }).toBeGreaterThanOrEqual(841);
    const automaticAt = await playback.evaluate((video: HTMLVideoElement) => {
      video.pause();
      return Math.floor(video.currentTime);
    });
    await expect.poll(desktopPositions).toContainEqual(["Other Show Episode 8 | Synthetic", automaticAt]);
    popup = await context.newPage();
    await popup.goto(popupUrl);
    await popup.evaluate(() => sessionStorage.setItem("second-site", "yes"));
    await popup.reload();
    await expect(popup.locator("#episode-player-access")).toBeHidden();
    await popup.getByRole("button", { name: "Disable automatic player access" }).click();
    await expect(popup.getByRole("button", { name: "Allow player on new-wrapper.example" })).toBeVisible();
    await samplePosition(playback, 888);
    await secondSite.close();
    backend.stdin.end();
    expect(await exited).toBe(0);
    const reopened = output[1] as { positions: number[]; episode_cover_count: number };
    expect(reopened.positions.map(value => Math.floor(value / 1000)).sort((a, b) => a - b)).toEqual([49, 690, 810, automaticAt, pausedAt]);
    expect(reopened.episode_cover_count).toBe(1);
  } finally {
    backend.stdin.end();
    if (backend.exitCode === null) {
      backend.kill();
      await exited;
    }
    await context.close();
  }
});
