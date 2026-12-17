import { chromium, expect, test } from "@playwright/test";
import { execFileSync, spawn } from "node:child_process";
import { randomBytes, randomUUID } from "node:crypto";
import { cpSync, readFileSync, writeFileSync } from "node:fs";
import { createInterface } from "node:readline";
import { resolve } from "node:path";

const probe = resolve(import.meta.dirname, "../../browser-extension");
const firstId = "Fixture0001";
const nextId = "Fixture0002";
const prefix = "[MediaMark YouTube probe] ";

function silentWav() {
  const samples = 8000 * 2;
  const wav = Buffer.alloc(44 + 2 * samples);
  wav.write("RIFF", 0);
  wav.writeUInt32LE(wav.length - 8, 4);
  wav.write("WAVEfmt ", 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(8000, 24);
  wav.writeUInt32LE(16000, 28);
  wav.writeUInt16LE(2, 32);
  wav.writeUInt16LE(16, 34);
  wav.write("data", 36);
  wav.writeUInt32LE(2 * samples, 40);
  return wav;
}

test("YouTube probe follows the selected player and rotates on same-tab navigation", async ({}, testInfo) => {
  execFileSync(process.execPath, [resolve(probe, "build.mjs")]);
  const extension = testInfo.outputPath("extension");
  cpSync(resolve(probe, "dist"), extension, { recursive: true });
  const manifestPath = resolve(extension, "manifest.json");
  const manifest = JSON.parse(readFileSync(manifestPath, "utf8"));
  expect(manifest.permissions).toEqual(["activeTab", "scripting", "storage", "nativeMessaging"]);
  expect(manifest.host_permissions).toBeUndefined();
  expect(manifest.optional_host_permissions).toEqual(["http://127.0.0.1/*", "https://www.youtube.com/*", "https://*/*"]);
  expect(manifest.content_scripts).toBeUndefined();
  // Give only the generated test copy a way to simulate extension-toolbar activation.
  manifest.content_scripts = [{
    matches: ["https://www.youtube.com/watch*"],
    js: ["observer.js", "fixture.js"],
    run_at: "document_end",
  }];
  writeFileSync(manifestPath, JSON.stringify(manifest));
  writeFileSync(resolve(extension, "fixture.js"), `
    document.addEventListener("fixture-start-probe", () => globalThis.mediaMarkYouTubeProbe(true));
    document.addEventListener("fixture-stop-probe", () => globalThis.mediaMarkYouTubeProbe(false));
    document.addEventListener("fixture-invalidate", () => {
      chrome.runtime.sendMessage = () => {
        document.documentElement.dataset.attemptedInvalidSend = "true";
        throw new Error("Extension context invalidated.");
      };
      globalThis.mediaMarkYouTubeProbe(true, "native");
    });
  `);
  const context = await chromium.launchPersistentContext(testInfo.outputPath("profile"), {
    channel: "chromium",
    args: [`--disable-extensions-except=${extension}`, `--load-extension=${extension}`],
  });
  try {
    await context.route("**/*", async route => {
      if (/^https:\/\/www\.youtube\.com\/media-probe-(fixture|second|ad)\.wav$/.test(route.request().url())) {
        await route.fulfill({ contentType: "audio/wav", body: silentWav() });
        return;
      }
      if (route.request().url() !== `https://www.youtube.com/watch?v=${firstId}`) {
        await route.abort();
        return;
      }
      await route.fulfill({ contentType: "text/html", body: `
        <!doctype html><title>Fixture title that must not be logged</title>
        <video id="unrelated"></video>
        <ytd-watch-flexy video-id="${firstId}">
          <div id="movie_player"><video class="html5-main-video" preload="metadata" src="/media-probe-fixture.wav"></video></div>
        </ytd-watch-flexy>
      ` });
    });
    const page = context.pages()[0];
    const summaries: { event: string; epoch: number; hasDuration: boolean }[] = [];
    const raw: string[] = [];
    page.on("console", message => {
      if (message.text().startsWith(prefix)) {
        raw.push(message.text());
        summaries.push(JSON.parse(message.text().slice(prefix.length)));
      }
    });
    await page.goto(`https://www.youtube.com/watch?v=${firstId}`);
    const video = page.locator("video.html5-main-video");
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).duration)).toBe(2);
    await video.dispatchEvent("playing");
    expect(summaries).toEqual([]);
    await page.evaluate(() => document.dispatchEvent(new Event("fixture-start-probe")));
    await page.locator("#unrelated").dispatchEvent("pause");
    for (const event of ["playing", "waiting", "seeked", "pause"]) await video.dispatchEvent(event);
    await expect.poll(() => summaries.map(summary => summary.event)).toEqual(
      ["epoch_started", "playing", "waiting", "seeked", "pause"],
    );
    expect(summaries[2]).toMatchObject({ epoch: 1, hasDuration: true });

    await page.locator("#movie_player").evaluate(player => player.classList.add("ad-showing"));
    await video.dispatchEvent("playing");
    await expect.poll(() => summaries.at(-1)?.event).toBe("epoch_closed");
    await video.evaluate(element => { (element as HTMLVideoElement).src = "/media-probe-ad.wav"; });
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).duration)).toBe(2);
    expect(summaries.filter(summary => summary.event === "playing")).toHaveLength(1);
    await page.locator("#movie_player").evaluate(player => player.classList.remove("ad-showing"));
    await video.dispatchEvent("playing");
    expect(summaries.at(-1)?.event).toBe("epoch_closed");
    await video.evaluate(element => { (element as HTMLVideoElement).src = "/media-probe-fixture.wav"; });
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).duration)).toBe(2);
    await video.dispatchEvent("playing");
    await expect.poll(() => summaries.at(-1)).toMatchObject({ event: "playing", epoch: 2 });

    await page.evaluate(id => {
      history.pushState({}, "", "/watch?v=" + id);
      document.querySelector("ytd-watch-flexy")!.setAttribute("video-id", id);
      document.dispatchEvent(new Event("yt-navigate-finish"));
    }, nextId);
    await video.dispatchEvent("pause");
    await expect.poll(() => summaries.at(-1)).toMatchObject({ event: "epoch_closed", epoch: 2 });
    await video.evaluate(element => {
      element.removeAttribute("src");
      (element as HTMLVideoElement).load();
    });
    await expect.poll(() => video.evaluate(element => Number.isNaN((element as HTMLVideoElement).duration))).toBe(true);
    await video.dispatchEvent("loadedmetadata");
    await video.dispatchEvent("seeked");
    await expect.poll(() => summaries.at(-1)).toMatchObject({ event: "seeked", epoch: 3, hasDuration: false });

    await page.evaluate(() => {
      history.pushState({}, "", "/watch?v=Fixture0003");
      document.querySelector<HTMLVideoElement>("video.html5-main-video")!.src = "/media-probe-second.wav";
    });
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).duration)).toBe(2);
    await expect.poll(() => summaries.at(-1)).toMatchObject({ event: "epoch_closed", epoch: 3 });
    await page.locator("ytd-watch-flexy").evaluate(el => el.setAttribute("video-id", "Fixture0003"));
    await video.dispatchEvent("seeked");
    await expect.poll(() => summaries.at(-1)).toMatchObject({ event: "seeked", epoch: 4, hasDuration: true });

    await page.evaluate(() => document.dispatchEvent(new Event("fixture-stop-probe")));
    await expect.poll(() => summaries.at(-1)?.event).toBe("epoch_closed");
    await video.dispatchEvent("playing");
    expect(summaries.filter(summary => summary.event === "playing")).toHaveLength(2);
    expect(raw.join(" ")).not.toMatch(/Fixture|youtube\.com|currentTime/);
    expect(context.serviceWorkers().some(worker => worker.url().endsWith("/pairing-worker.js"))).toBe(true);
    await page.evaluate(() => document.dispatchEvent(new Event("fixture-invalidate")));
    await video.dispatchEvent("pause");
    await expect(page.locator("html")).toHaveAttribute("data-attempted-invalid-send", "true");
    const observations = summaries.length;
    await video.dispatchEvent("seeked");
    expect(summaries).toHaveLength(observations);
  } finally {
    await context.close();
  }
});

test("Chrome automatic observer writes scoped events and rediscovers a replaced grant", async ({}, testInfo) => {
  execFileSync(process.execPath, [resolve(probe, "build.mjs")]);
  const extension = testInfo.outputPath("MediaMark Desktop", "youtube-extension");
  cpSync(resolve(probe, "dist"), extension, { recursive: true });
  const manifestPath = resolve(extension, "manifest.json");
  const manifest = JSON.parse(readFileSync(manifestPath, "utf8"));
  // These network privileges belong exclusively to this disposable test build.
  manifest.background = { service_worker: "fixture-worker.js", type: "module" };
  manifest.host_permissions = ["http://127.0.0.1/*", "https://www.youtube.com/*"];
  writeFileSync(manifestPath, JSON.stringify(manifest));
  writeFileSync(resolve(extension, "fixture-worker.js"), `
    import "./pairing-worker.js";
    import { sendPlaybackEvent } from "./loopback-writer.js";
    globalThis.sendPlaybackEvent = sendPlaybackEvent;
    chrome.runtime.sendNativeMessage = async (host, message) => {
      if (host !== "io.mediamark.youtube" || message.kind !== "youtube_grant") throw new Error("invalid discovery");
      const { fixtureGrant } = await chrome.storage.session.get("fixtureGrant");
      return fixtureGrant ? { ready: true, grant: fixtureGrant } : { ready: false };
    };
  `);
  const launch = () => chromium.launchPersistentContext(testInfo.outputPath("profile"), {
    channel: "chromium",
    args: [`--disable-extensions-except=${extension}`, `--load-extension=${extension}`],
  });
  let context = await launch();
  const repo = resolve(probe, "../..");
  const python = resolve(repo, "backend/.venv/Scripts/python.exe");
  const child = spawn(python,
    ["tests/integration/browser_writer_fixture.py"], { cwd: resolve(repo, "backend"), windowsHide: true });
  const output: unknown[] = [];
  const reader = createInterface({ input: child.stdout });
  reader.on("line", line => output.push(JSON.parse(line)));
  const exited = new Promise<number | null>(resolve => child.once("exit", resolve));
  try {
    let worker = context.serviceWorkers()[0] ?? await context.waitForEvent("serviceworker");
    const extensionId = new URL(worker.url()).hostname;
    const expectedId = execFileSync(python, ["-c", [
      "from pathlib import Path",
      "from sys import argv",
      "from mediamark.core.browser_bridge import windows_unpacked_extension_id",
      "print(windows_unpacked_extension_id(Path(argv[1])))",
    ].join("\n"), extension], { encoding: "utf8" }).trim();
    expect(extensionId).toBe(expectedId);
    const origin = "chrome-extension://" + extensionId;
    let popup = await context.newPage();
    await popup.goto(origin + "/popup.html");
    await expect(popup.getByText("Tracking off", { exact: true })).toBeVisible();
    await expect(popup.getByLabel("Extension ID")).toBeHidden();
    await popup.evaluate(async () => {
      const api = (globalThis as typeof globalThis & {
        chrome: { action: { openPopup(): Promise<void> } };
      }).chrome;
      await api.action.openPopup();
    });
    await expect.poll(() => popup.evaluate(() => {
      const api = (globalThis as typeof globalThis & {
        chrome: { extension: { getViews(options: { type: "popup" }): Window[] } };
      }).chrome;
      const view = api.extension.getViews({ type: "popup" })[0];
      return view?.innerWidth === 320 && view.innerHeight <= 270;
    })).toBe(true);
    await popup.evaluate(() => {
      const api = (globalThis as typeof globalThis & {
        chrome: { extension: { getViews(options: { type: "popup" }): Window[] } };
      }).chrome;
      api.extension.getViews({ type: "popup" })[0]?.close();
    });
    await popup.evaluate(() => {
      const api = (globalThis as typeof globalThis & {
        chrome: { permissions: { request: () => Promise<boolean> } };
      }).chrome;
      api.permissions.request = async () => {
        document.documentElement.dataset.reprompted = "true";
        return false;
      };
    });
    await popup.getByRole("button", { name: "Enable automatic tracking" }).click();
    await expect(popup.getByText("Waiting for MediaMark", { exact: true })).toBeVisible();
    expect(await popup.locator("html").getAttribute("data-reprompted")).toBeNull();
    await context.close();
    context = await launch();
    worker = context.serviceWorkers()[0] ?? await context.waitForEvent("serviceworker");
    expect(new URL(worker.url()).hostname).toBe(extensionId);
    popup = await context.newPage();
    await popup.goto(origin + "/popup.html");
    await expect(popup.getByRole("button", { name: "Pause automatic tracking" })).toBeVisible();
    await expect(popup.getByText("Waiting for MediaMark", { exact: true })).toBeVisible();
    const desktopToken = randomBytes(32).toString("hex");
    child.stdin.write(JSON.stringify({ origin, token: desktopToken }) + "\n");
    await expect.poll(() => output.length, { timeout: 10000 }).toBe(1);
    const { port } = output[0] as { port: number };
    const base = `http://127.0.0.1:${port}`;
    const desktopHeaders = { Authorization: `Bearer ${desktopToken}`, Origin: "http://tauri.localhost" };
    const approve = () => fetch(base + "/api/v1/connectors/youtube/approve", {
      method: "POST", headers: { ...desktopHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({ extension_id: new URL(worker.url()).hostname }),
    });
    const approved = await approve();
    expect(approved.status).toBe(200);
    const grant = await approved.json() as { token: string; device_id: string; connector_instance_id: string };
    const token = grant.token;
    expect(token !== desktopToken).toBe(true);
    const event = {
      schema_version: 1, event_id: randomUUID(), session_id: randomUUID(),
      device_id: grant.device_id, connector_instance_id: grant.connector_instance_id,
      source: "youtube", source_item_key: "Fixture0001", sequence: 0,
      event_type: "snapshot", observed_state: "paused", reason: "startup",
      observed_monotonic_ms: 0, occurred_at: new Date().toISOString(),
      position_ms: 1000, duration_ms: 60000, playback_rate: 1,
    };
    const seek = {
      ...event, event_id: randomUUID(), event_type: "seek", sequence: 1,
      reason: "observed", observed_monotonic_ms: 1000, position_ms: 42000,
    };
    const unapprovedPage = await fetch(`http://127.0.0.1:${port}/api/v1/playback-events`, {
      method: "POST",
      headers: { Origin: "https://www.youtube.com", Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(event),
    });
    expect(unapprovedPage.status).toBe(403);
    const results = await worker.evaluate(async ({ port, token, event, seek }) => {
      const send = (globalThis as typeof globalThis & { sendPlaybackEvent:
        (port: number, token: string, body: string, labels?: { title: string }) => Promise<number> }).sendPlaybackEvent;
      const body = JSON.stringify(event);
      const rejectedDestination = await send(0, token, body).then(() => false, () => true);
      const accepted = await send(port, token, body);
      const duplicated = await send(port, token, body);
      const wrongCredential = await send(port, "0".repeat(64), body);
      const wrongSource = await send(port, token, JSON.stringify({ ...seek, source: "vlc" }));
      const acceptedSeek = await send(port, token, JSON.stringify(seek), { title: "Previously saved clip" });
      const duplicateWithOtherTitle = await send(port, token, JSON.stringify(seek), { title: "Wrong retry title" });
      const progressRead = await fetch(`http://127.0.0.1:${port}/api/v1/progress`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      return { rejectedDestination, accepted, duplicated, wrongCredential,
        wrongSource, acceptedSeek, duplicateWithOtherTitle, readStatus: progressRead.status };
    }, { port, token, event, seek });
    expect(results).toEqual({ rejectedDestination: true, accepted: 201, duplicated: 200,
      wrongCredential: 401, wrongSource: 403, acceptedSeek: 201, duplicateWithOtherTitle: 200, readStatus: 401 });
    await worker.evaluate(async grant => {
      const ext = globalThis as typeof globalThis & { chrome: {
        storage: { session: { set(data: object): Promise<void> } };
      } };
      await ext.chrome.storage.session.set({ fixtureGrant: grant });
    }, grant);
    await popup.reload();
    await expect(popup.getByText("Connected to MediaMark", { exact: true })).toBeVisible();
    await popup.setViewportSize({ width: 320, height: 280 });
    await popup.locator("main").screenshot({ path: testInfo.outputPath("popup.png") });
    await context.route("https://www.youtube.com/media-probe-fixture.wav", route =>
      route.fulfill({ contentType: "audio/wav", body: silentWav() }));
    await context.route(`https://www.youtube.com/watch?v=${nextId}`, route => route.fulfill({
      contentType: "text/html; charset=utf-8",
      body: `<title>Playback café &amp; 猫 - YouTube</title>
        <meta property="og:url" content="https://www.youtube.com/watch?v=${nextId}&amp;feature=share">
        <ytd-watch-flexy video-id="${nextId}"><div id="movie_player">
        <video class="html5-main-video" src="/media-probe-fixture.wav"></video></div>
        <ytd-watch-metadata><h1>Playback café &amp; 猫</h1>
          <ytd-video-owner-renderer id="owner"></ytd-video-owner-renderer>
        </ytd-watch-metadata></ytd-watch-flexy>
        <script>
          window.ytInitialPlayerResponse = {
            videoDetails: { videoId: "${firstId}" },
            microformat: { playerMicroformatRenderer: { category: "Unrelated category" } }
          };
          document.querySelector("#movie_player").getPlayerResponse = () => ({
            videoDetails: { videoId: "${nextId}", shortDescription: "A documentary about a forgotten archaeological site." },
            microformat: { playerMicroformatRenderer: { category: "Science & Technology" } }
          });
        </script>`,
    }));
    const page = context.pages()[0];
    const pageSession = await context.newCDPSession(page);
    const invalidated: string[] = [];
    pageSession.on("Runtime.exceptionThrown", ({ exceptionDetails }) => {
      const message = exceptionDetails.exception?.description ?? exceptionDetails.text;
      if (message.includes("Extension context invalidated")) invalidated.push(message);
    });
    await pageSession.send("Runtime.enable");
    await worker.evaluate(async () => {
      const chrome = (globalThis as typeof globalThis & {
        chrome: { scripting: { unregisterContentScripts(filter: { ids: string[] }): Promise<void> } };
      }).chrome;
      await chrome.scripting.unregisterContentScripts({ ids: ["mediamark-youtube-observer"] });
    });
    await page.goto(`https://www.youtube.com/watch?v=${nextId}`);
    const watchDocument = await page.evaluate(() => performance.timeOrigin);
    const video = page.locator("video");
    await expect.poll(() => video.evaluate(el => (el as HTMLVideoElement).duration)).toBe(2);
    // The automatic scripts must activate on their own in a newly opened tab.
    await expect.poll(async () => {
      const response = await fetch(base + "/api/v1/progress", { headers: desktopHeaders });
      return (await response.json()).items.length;
    }).toBe(1);
    const pausedPosition = await video.evaluate(async el => {
      const media = el as HTMLVideoElement;
      media.muted = true;
      await media.play();
      const deadline = performance.now() + 1500;
      while (media.currentTime < .15 && performance.now() < deadline) {
        await new Promise(resolve => setTimeout(resolve, 20));
      }
      media.pause();
      return Math.round(media.currentTime * 1000);
    });
    expect(pausedPosition).toBeGreaterThanOrEqual(150);
    await expect.poll(async () => {
      const response = await fetch(base + "/api/v1/progress", { headers: desktopHeaders });
      return (await response.json()).items.find((row: { youtube_video_id: string }) =>
        row.youtube_video_id === nextId)?.position_ms;
    }).toBe(pausedPosition);
    await page.locator("ytd-video-owner-renderer").evaluate(owner => {
      const name = document.createElement("div");
      name.id = "channel-name";
      const link = document.createElement("a");
      link.href = "https://www.youtube.com/channel/UCFixtureChannelHandle";
      link.textContent = "Fixture channel";
      name.append(link);
      owner.append(name);
    });
    await expect.poll(async () => {
      const response = await fetch(base + "/api/v1/progress", { headers: desktopHeaders });
      const body = await response.json() as { items: { position_ms: number; title: string; source: string }[] };
      return body.items.sort((a, b) => a.position_ms - b.position_ms);
    }).toMatchObject([
      { position_ms: pausedPosition, title: "Playback café & 猫", source: "youtube", youtube_video_id: nextId,
        youtube_channel: "Fixture channel", youtube_category: "Science & Technology" },
      { position_ms: 42000, title: "Previously saved clip", source: "youtube", youtube_video_id: firstId },
    ]);
    const metadataHistory = await fetch(base + "/api/v1/sessions?history=youtube", { headers: desktopHeaders });
    expect((await metadataHistory.json()).items).toEqual(expect.arrayContaining([expect.objectContaining({
      youtube_video_id: nextId, youtube_description: "A documentary about a forgotten archaeological site.",
    })]));
    const extensions = await context.newPage();
    await extensions.goto("chrome://extensions/");
    await extensions.locator("extensions-toolbar #devMode").click();
    await extensions.locator("extensions-item").getByRole("button", { name: "Reload", exact: true }).click();
    await expect.poll(async () => {
      const active = context.serviceWorkers().find(candidate => candidate.url().startsWith(origin));
      if (!active) return false;
      const reloaded = await active.evaluate(async () => {
        const api = (globalThis as typeof globalThis & {
          chrome: { storage: { session: { get(key: string): Promise<{ fixtureGrant?: unknown }> } } };
        }).chrome;
        return (await api.storage.session.get("fixtureGrant")).fixtureGrant === undefined;
      }).catch(() => false);
      if (reloaded) worker = active;
      return reloaded;
    }).toBe(true);
    await worker.evaluate(async fixtureGrant => {
      const api = (globalThis as typeof globalThis & {
        chrome: { storage: { session: { set(data: object): Promise<void> } } };
      }).chrome;
      await api.storage.session.set({ fixtureGrant });
    }, grant);
    await expect.poll(() => worker.evaluate(async () => {
      const api = (globalThis as typeof globalThis & {
        chrome: { storage: { session: { get(key: string): Promise<{ observerTabsBound?: boolean }> } } };
      }).chrome;
      return (await api.storage.session.get("observerTabsBound")).observerTabsBound;
    })).toBe(true);
    const reloadedPosition = await video.evaluate(async element => {
      const media = element as HTMLVideoElement;
      const target = media.currentTime + .2;
      await media.play();
      const deadline = performance.now() + 1500;
      while (media.currentTime < target && performance.now() < deadline) {
        await new Promise(resolve => setTimeout(resolve, 20));
      }
      media.pause();
      return Math.round(media.currentTime * 1000);
    });
    expect(reloadedPosition).toBeGreaterThan(pausedPosition);
    await expect.poll(async () => {
      const progress = await fetch(base + "/api/v1/progress", { headers: desktopHeaders });
      return (await progress.json()).items.find((item: { youtube_video_id: string }) =>
        item.youtube_video_id === nextId)?.position_ms;
    }).toBe(reloadedPosition);
    expect(await page.evaluate(() => performance.timeOrigin)).toBe(watchDocument);
    expect(invalidated).toEqual([]);
    popup = await context.newPage();
    await popup.goto(origin + "/popup.html");
    const disconnect = await fetch(base + "/api/v1/connectors/youtube/disconnect", {
      method: "POST", headers: desktopHeaders,
    });
    expect(disconnect.status).toBe(200);
    const revokedStatus = await worker.evaluate(async ({ port, token, event }) => {
      const send = (globalThis as typeof globalThis & { sendPlaybackEvent:
        (port: number, token: string, body: string) => Promise<number> }).sendPlaybackEvent;
      return send(port, token, JSON.stringify(event));
    }, { port, token, event });
    expect(revokedStatus).toBe(403);
    const renewed = await approve();
    expect(renewed.status).toBe(200);
    const replacement = await renewed.json();
    expect(replacement.token).not.toBe(token);
    await worker.evaluate(async fixtureGrant => {
      const ext = globalThis as typeof globalThis & { chrome: {
        storage: { session: { set(data: object): Promise<void> } };
      } };
      await ext.chrome.storage.session.set({ fixtureGrant });
    }, replacement);
    const resumedPosition = await video.evaluate(async element => {
      const media = element as HTMLVideoElement;
      const target = media.currentTime + .2;
      await media.play();
      const deadline = performance.now() + 1500;
      while (media.currentTime < target && performance.now() < deadline) {
        await new Promise(resolve => setTimeout(resolve, 20));
      }
      media.pause();
      return Math.round(media.currentTime * 1000);
    });
    expect(resumedPosition).toBeGreaterThan(pausedPosition);
    await expect.poll(async () => {
      const progress = await fetch(base + "/api/v1/progress", { headers: desktopHeaders });
      return (await progress.json()).items.find((item: { youtube_video_id: string }) =>
        item.youtube_video_id === nextId)?.position_ms;
    }).toBe(resumedPosition);
    const leavingPosition = await video.evaluate(async element => {
      const media = element as HTMLVideoElement;
      await media.play();
      const target = media.currentTime + .2;
      const deadline = performance.now() + 1500;
      while (media.currentTime < target && performance.now() < deadline) {
        await new Promise(resolve => setTimeout(resolve, 20));
      }
      window.dispatchEvent(new PageTransitionEvent("pagehide"));
      return Math.round(media.currentTime * 1000);
    });
    expect(leavingPosition).toBeGreaterThan(resumedPosition);
    await expect.poll(async () => {
      const sessions = await fetch(base + "/api/v1/sessions", { headers: desktopHeaders });
      return (await sessions.json()).items[0];
    }).toMatchObject({ youtube_video_id: nextId, position_ms: leavingPosition, state: "disconnected" });
    await popup.getByRole("button", { name: "Pause automatic tracking" }).click();
    await expect(popup.getByText("Tracking off", { exact: true })).toBeVisible();
    child.stdin.end();
    await expect.poll(() => output.length, { timeout: 10000 }).toBe(2);
    const final = output[1] as { positions: number[]; posts_from_extension: number };
    expect(final.positions.sort((a, b) => a - b)).toEqual([leavingPosition, 42000]);
    expect(final.posts_from_extension).toBeGreaterThanOrEqual(9);
    expect(await exited).toBe(0);
  } finally {
    await context.close();
    if (child.exitCode === null && child.signalCode === null) child.kill();
    reader.close();
  }
});
