import { expect, test } from "@playwright/test";
import { spawn, execFileSync, type ChildProcessWithoutNullStreams } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync, existsSync, openSync, readSync, closeSync, fstatSync } from "node:fs";
import { tmpdir } from "node:os";
import { resolve, sep } from "node:path";
import { createInterface } from "node:readline";
import { once } from "node:events";
import { createServer, type AddressInfo } from "node:net";
import { contrastAudit } from "./contrast";

const repo = resolve(import.meta.dirname, "../../..");
const python = resolve(repo, "backend/.venv/Scripts/python.exe");

test("H264 and EAC3 imports prepare AAC audio and decode with the original bookmark identity", async ({ page }) => {
  test.skip(!existsSync("C:/Program Files (x86)/VideoLAN/VLC/vlc.exe") && !existsSync("C:/Program Files/VideoLAN/VLC/vlc.exe"), "Installed VLC required for codec regression");
  const root = mkdtempSync(resolve(tmpdir(), "mediamark-codec-"));
  let backend: Awaited<ReturnType<typeof startBackend>> | undefined;
  try {
    execFileSync(python, ["-c", "import sys,runpy;from pathlib import Path;runpy.run_path(sys.argv[1])['synthetic_source'](Path(sys.argv[2]))", resolve(repo, "backend/tests/integration/test_audio_converter_vlc.py"), root], { cwd: resolve(repo, "backend"), windowsHide: true });
    const file = resolve(root, "Generated S01E01.mkv");
    backend = await startBackend(resolve(root, "data"));
    await stop(backend.child); backend = undefined;
    // Exact marker produced by previous Windows releases, in this isolated root.
    writeFileSync(resolve(root, "data/audio-cache-v1/.mediamark-cache"), "MediaMark generated audio compatibility cache v1\r\n");
    backend = await startBackend(resolve(root, "data"));
    const connection = backend.connection;
    const headers = { Authorization: `Bearer ${connection.token}` };
    const imported = await (await fetch(`${connection.base_url}/api/v1/local-media/import`, { method: "POST", headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify({ kind: "movie", files: [{ path: file, title: "Synthetic EAC3" }] }) })).json();
    const asset = imported.items[0].id;
    await page.addInitScript(({ connection, asset }) => {
      const target = window as unknown as { isTauri: boolean; __TAURI_INTERNALS__: { invoke: (command: string) => Promise<unknown>; convertFileSrc: () => string } };
      target.isTauri = true; target.__TAURI_INTERNALS__ = {
        invoke: async command => command === "api_bootstrap" ? connection : command === "prepare_media_file" ? asset : { phase: "ready", error_code: null },
        convertFileSrc: () => "http://127.0.0.1:1420/__compatible.mp4",
      };
    }, { connection, asset });
    await page.route("**/__compatible.mp4", async route => {
      const value = await (await fetch(`${connection.base_url}/api/v1/local-media/${asset}/file`, { headers })).json();
      expect(value.file_path).not.toBe(file);
      const fd = openSync(value.file_path, "r");
      try {
        const size = fstatSync(fd).size, match = /bytes=(\d+)-(\d*)/.exec(route.request().headers().range ?? "");
        const start = match ? Number(match[1]) : 0, end = Math.min(match?.[2] ? Number(match[2]) : size - 1, size - 1);
        const body = Buffer.alloc(end - start + 1); readSync(fd, body, 0, body.length, start);
        await route.fulfill({ status: match ? 206 : 200, contentType: "video/mp4", headers: { "Accept-Ranges": "bytes", ...(match ? { "Content-Range": `bytes ${start}-${end}/${size}` } : {}) }, body });
      } finally { closeSync(fd); }
    });
    await page.goto("/");
    await page.getByRole("button", { name: "Continue as guest" }).click();
    await page.getByRole("button", { name: "Library", exact: true }).click();
    await page.getByRole("button", { name: "Open Synthetic EAC3", exact: true }).click();
    await page.getByRole("button", { name: "Play here", exact: true }).click();
    await expect(page.getByText("Playing a local compatibility copy", { exact: false })).toBeVisible();
    const video = page.locator("video");
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).readyState)).toBeGreaterThanOrEqual(1);
    await video.evaluate(async element => {
      const media = element as HTMLVideoElement, context = new AudioContext(); await context.resume();
      const analyser = context.createAnalyser(); context.createMediaElementSource(media).connect(analyser); analyser.connect(context.destination);
      (window as unknown as { codecAnalyser: AnalyserNode }).codecAnalyser = analyser;
      media.volume = .2; await media.play();
    });
    await expect.poll(() => page.evaluate(() => {
      const analyser = (window as unknown as { codecAnalyser: AnalyserNode }).codecAnalyser;
      const data = new Float32Array(analyser.fftSize); analyser.getFloatTimeDomainData(data);
      return Math.max(...data.map(Math.abs));
    })).toBeGreaterThan(.005);
    await expect(page.getByRole("slider", { name: "Player volume" })).toHaveCount(0);
    await page.screenshot({ path: resolve(repo, "runtime/evidence/audio-compatibility.png"), fullPage: true });
    await video.evaluate(element => (element as HTMLVideoElement).pause());
    await page.getByRole("button", { name: "Save & close player", exact: true }).click();
    await expect(video).toHaveCount(0);
    const progress = await (await fetch(`${connection.base_url}/api/v1/progress`, { headers })).json();
    expect(progress.items).toHaveLength(1);
    expect(progress.items[0].file_path).toBe(file);
    expect(progress.items[0].position_ms).toBeGreaterThan(0);
  } finally {
    if (backend) await stop(backend.child);
    if (!resolve(root).startsWith(resolve(tmpdir()) + sep) || !root.includes("mediamark-codec-")) throw new Error("Unsafe test cleanup");
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  }
});

test("on-demand compatibility opens, seeks and restores a long file without full-file preparation", async ({ page }) => {
  const root = mkdtempSync(resolve(tmpdir(), "mediamark-fast-playback-"));
  let backend: Awaited<ReturnType<typeof startBackend>> | undefined;
  try {
    execFileSync(python, ["-c", "import sys,runpy;from pathlib import Path;runpy.run_path(sys.argv[1])['synthetic_source'](Path(sys.argv[2]),300)", resolve(repo, "backend/tests/integration/test_audio_converter_vlc.py"), root], { cwd: resolve(repo, "backend"), windowsHide: true, timeout: 30000 });
    const file = resolve(root, "Generated S01E01.mkv");
    const sourceHandle = openSync(file, "r"), originalSize = fstatSync(sourceHandle).size;
    closeSync(sourceHandle);
    backend = await startBackend(resolve(root, "data"));
    const connection = backend.connection, headers = { Authorization: `Bearer ${connection.token}`, "Content-Type": "application/json" };
    const imported = await (await fetch(`${connection.base_url}/api/v1/local-media/import`, { method: "POST", headers, body: JSON.stringify({ kind: "movie", files: [{ path: file, title: "Synthetic long file" }] }) })).json();
    const asset = imported.items[0].id, segments: number[] = [];
    let wholeFilePreparation = 0;
    page.on("request", request => {
      if (request.url().includes(`/local-media/${asset}/prepare`)) wholeFilePreparation++;
      const match = /\/segment\/(\d+)\.ts$/.exec(request.url());
      if (match) { segments.push(Number(match[1])); expect(request.headers().authorization).toBe(headers.Authorization); expect(new URL(request.url()).search).toBe(""); }
    });
    await page.addInitScript(connection => {
      const target = window as unknown as { isTauri: boolean; __TAURI_INTERNALS__: { invoke: (command: string) => Promise<unknown> } };
      target.isTauri = true; target.__TAURI_INTERNALS__ = { invoke: async command => {
        if (command === "api_bootstrap") return connection;
        if (command === "prepare_media_file") throw new Error("Fast compatibility must not wait for a whole-file grant");
        return { phase: "ready", error_code: null };
      } };
    }, connection);
    await page.goto("/");
    await page.getByRole("button", { name: "Continue as guest" }).click(); await page.getByRole("button", { name: "Library", exact: true }).click();
    await page.getByRole("button", { name: "Open Synthetic long file", exact: true }).click();
    const video = page.locator("video"), started = performance.now();
    await page.getByRole("button", { name: "Play here", exact: true }).click();
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).readyState)).toBeGreaterThanOrEqual(2);
    const initialMs = performance.now() - started;
    expect(await video.evaluate(element => (element as HTMLVideoElement).duration)).toBeCloseTo(300, 0);
    await video.evaluate(async element => {
      const media = element as HTMLVideoElement, audio = new AudioContext(); await audio.resume();
      const analyser = audio.createAnalyser(); audio.createMediaElementSource(media).connect(analyser); analyser.connect(audio.destination);
      (window as unknown as { fastAnalyser: AnalyserNode }).fastAnalyser = analyser;
      const evidence = { consecutiveQuiet: 0, maxQuiet: 0, samples: 0, timer: 0 };
      (window as unknown as { fastAudio: typeof evidence }).fastAudio = evidence;
      evidence.timer = window.setInterval(() => {
        if (media.paused || media.currentTime < 1 || media.currentTime > 8 || media.readyState < 2) return;
        const values = new Float32Array(analyser.fftSize); analyser.getFloatTimeDomainData(values);
        evidence.samples++;
        evidence.consecutiveQuiet = Math.max(...values.map(Math.abs)) < .005 ? evidence.consecutiveQuiet + 1 : 0;
        evidence.maxQuiet = Math.max(evidence.maxQuiet, evidence.consecutiveQuiet);
      }, 40);
      await media.play();
    });
    await expect.poll(() => page.evaluate(() => { const a = (window as unknown as { fastAnalyser: AnalyserNode }).fastAnalyser; const data = new Float32Array(a.fftSize); a.getFloatTimeDomainData(data); return Math.max(...data.map(Math.abs)); })).toBeGreaterThan(.005);
    // Short sections must sustain playback across several conversion boundaries.
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).currentTime), { timeout: 20000 }).toBeGreaterThan(8);
    expect(await video.evaluate(element => (element as HTMLVideoElement).getVideoPlaybackQuality().totalVideoFrames)).toBeGreaterThan(150);
    const audioContinuity = await page.evaluate(() => {
      const evidence = (window as unknown as { fastAudio: { maxQuiet: number; samples: number; timer: number } }).fastAudio;
      clearInterval(evidence.timer); return { samples: evidence.samples, max_quiet_samples: evidence.maxQuiet };
    });
    expect(audioContinuity.samples).toBeGreaterThan(50);
    expect(audioContinuity.max_quiet_samples).toBeLessThanOrEqual(2);
    await video.evaluate(element => (element as HTMLVideoElement).pause());
    const seekStarted = performance.now();
    await video.evaluate(element => { (element as HTMLVideoElement).currentTime = 240; });
    await expect.poll(() => video.evaluate(element => { const v = element as HTMLVideoElement; return { seeking: v.seeking, ready: v.readyState >= 2, position: v.currentTime }; })).toMatchObject({ seeking: false, ready: true, position: expect.closeTo(240, 0) });
    const seekMs = performance.now() - seekStarted;
    expect(segments).toContain(120);
    expect(segments.filter(number => number > 10 && number < 118)).toEqual([]);
    // Repeated scrubbing must return to the latest target without closing the stream.
    const rapidStarted = performance.now();
    await video.evaluate(async element => {
      const media = element as HTMLVideoElement;
      media.currentTime = 180; await new Promise(resolve => setTimeout(resolve, 100));
      media.currentTime = 60; await new Promise(resolve => setTimeout(resolve, 100));
      media.currentTime = 240;
    });
    await expect.poll(() => video.evaluate(element => { const v = element as HTMLVideoElement; return !v.seeking && v.readyState >= 2 && Math.abs(v.currentTime - 240) < 1; })).toBe(true);
    const rapidMs = performance.now() - rapidStarted;
    await video.evaluate(element => (element as HTMLVideoElement).play());
    await expect.poll(() => page.evaluate(() => { const a = (window as unknown as { fastAnalyser: AnalyserNode }).fastAnalyser; const data = new Float32Array(a.fftSize); a.getFloatTimeDomainData(data); return Math.max(...data.map(Math.abs)); })).toBeGreaterThan(.005);
    await expect(page.getByRole("button", { name: "Back 10 seconds", exact: true })).toBeEnabled();
    await video.evaluate(element => (element as HTMLVideoElement).pause());
    await page.getByRole("button", { name: "Save & close player", exact: true }).click(); await expect(video).toHaveCount(0);
    const progress = await (await fetch(`${connection.base_url}/api/v1/progress`, { headers })).json();
    expect(progress.items).toHaveLength(1); expect(progress.items[0].file_path).toBe(file);
    expect(progress.items[0].position_ms).toBeGreaterThanOrEqual(239000);
    const savedPosition = progress.items[0].position_ms / 1000;
    const reopened = performance.now();
    await page.getByRole("button", { name: "Play here", exact: true }).click();
    await expect.poll(() => video.evaluate(element => { const v = element as HTMLVideoElement; return { seeking: v.seeking, ready: v.readyState >= 2, position: v.currentTime }; })).toMatchObject({ seeking: false, ready: true, position: expect.closeTo(savedPosition, 0) });
    const resumeMs = performance.now() - reopened;
    expect(wholeFilePreparation).toBe(0);
    writeFileSync(resolve(repo, "runtime/evidence/fast-playback.json"), JSON.stringify({ source_duration_s: 300, source_bytes: originalSize, first_frame_ms: initialMs, far_seek_ms: seekMs, rapid_seek_ms: rapidMs, resume_ms: resumeMs, requested_segments: segments, whole_file_preparations: wholeFilePreparation, decoded_nonzero_audio: true, sustained_playback_seconds: 8, audio_continuity: audioContinuity, original_bookmark_identity: true }, null, 2));
    await page.getByRole("button", { name: "Save & close player", exact: true }).click(); await expect(video).toHaveCount(0);
  } finally {
    if (backend) await stop(backend.child);
    if (!resolve(root).startsWith(resolve(tmpdir()) + sep) || !root.includes("mediamark-fast-playback-")) throw new Error("Unsafe test cleanup");
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  }
});

test("imported local media decodes in the app and persists pause/seek across reopening", async ({ page }) => {
  const playbackErrors: string[] = [];
  page.on("response", async response => {
    // StrictMode may close a superseded preparation session; only rejected
    // observations indicate lost playback evidence.
    if (response.status() >= 400 && response.url().includes("/api/v1/local-playback/") && response.url().endsWith("/observations")) {
      const body = await response.json().catch(() => ({}));
      playbackErrors.push(`${response.status()}:${typeof body?.error?.code === "string" ? body.error.code : "request_failed"}`);
    }
  });
  const root = mkdtempSync(resolve(tmpdir(), "mediamark-player-"));
  const file = resolve(root, "Generated & test.wav");
  const audio = Buffer.alloc(44 + 8000 * 2 * 30);
  audio.write("RIFF", 0); audio.writeUInt32LE(audio.length - 8, 4); audio.write("WAVEfmt ", 8);
  audio.writeUInt32LE(16, 16); audio.writeUInt16LE(1, 20); audio.writeUInt16LE(1, 22);
  audio.writeUInt32LE(8000, 24); audio.writeUInt32LE(16000, 28); audio.writeUInt16LE(2, 32); audio.writeUInt16LE(16, 34);
  audio.write("data", 36); audio.writeUInt32LE(audio.length - 44, 40);
  // A nonzero tone, not the previous silent fixture: verify the audio path too.
  for (let sample = 0; sample < 8000 * 30; sample++) audio.writeInt16LE(Math.round(6000 * Math.sin(2 * Math.PI * 440 * sample / 8000)), 44 + sample * 2);
  writeFileSync(file, audio);
  let backend: Awaited<ReturnType<typeof startBackend>> | undefined;
  try {
    backend = await startBackend(resolve(root, "data"));
    await page.addInitScript(({ connection, file }) => {
      const target = window as unknown as { isTauri: boolean; __TAURI_INTERNALS__: { invoke: (command: string) => Promise<unknown>; convertFileSrc: (path: string) => string } };
      target.isTauri = true;
      target.__TAURI_INTERNALS__ = {
        invoke: async command => command === "api_bootstrap" ? connection : command === "select_media_files" ? [file]
          : command === "prepare_media_file" ? file : { phase: "ready", error_code: null },
        convertFileSrc: () => "http://127.0.0.1:1420/__generated.wav",
      };
    }, { connection: backend.connection, file });
    await page.route("**/__generated.wav", async route => {
      const match = /bytes=(\d+)-(\d*)/.exec(route.request().headers().range ?? "");
      const start = match ? Number(match[1]) : 0, end = match?.[2] ? Math.min(Number(match[2]), audio.length - 1) : audio.length - 1;
      await route.fulfill({ status: match ? 206 : 200, contentType: "audio/wav", headers: { "Accept-Ranges": "bytes", ...(match ? { "Content-Range": `bytes ${start}-${end}/${audio.length}` } : {}) }, body: audio.subarray(start, end + 1) });
    });
    await page.goto("/");
    await page.getByRole("button", { name: "Continue as guest" }).click();
    await page.getByRole("button", { name: "Library", exact: true }).click();
    await page.getByRole("button", { name: "Add local files", exact: true }).click();
    await page.getByLabel("Title 1", { exact: true }).fill("My generated movie");
    await page.getByRole("button", { name: "Add selected files", exact: true }).click();
    await expect(page.getByRole("heading", { name: "My generated movie", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Open My generated movie", exact: true }).click();
    await page.getByRole("button", { name: "Play here", exact: true }).click();
    const video = page.locator("video");
    await expect(page.getByRole("region", { name: "Player: My generated movie", exact: true })).toBeFocused();
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).readyState)).toBeGreaterThanOrEqual(1);
    const audit = await contrastAudit(page);
    expect(audit.failures).toEqual([]);
    writeFileSync(resolve(repo, "runtime/evidence/a11y-player-contrast.json"), JSON.stringify(audit, null, 2));
    await expect(page.getByRole("slider", { name: "Player volume" })).toHaveCount(0);
    await video.evaluate(async element => {
      const media = element as HTMLVideoElement;
      media.volume = .5;
      const context = new AudioContext(); await context.resume();
      const analyser = context.createAnalyser(); context.createMediaElementSource(media).connect(analyser); analyser.connect(context.destination);
      (window as unknown as { audioProbe: { context: AudioContext; analyser: AnalyserNode } }).audioProbe = { context, analyser };
      await media.play();
    });
    await expect.poll(async () => ({ moving: await video.evaluate(element => (element as HTMLVideoElement).currentTime) > .5, errors: playbackErrors })).toEqual({ moving: true, errors: [] });
    await expect.poll(() => page.evaluate(() => {
      const { analyser } = (window as unknown as { audioProbe: { analyser: AnalyserNode } }).audioProbe;
      const data = new Float32Array(analyser.fftSize); analyser.getFloatTimeDomainData(data);
      return Math.max(...data.map(Math.abs));
    })).toBeGreaterThan(.01);
    expect(await video.evaluate(element => (element as HTMLVideoElement).muted)).toBe(false);
    await video.evaluate(element => { (element as HTMLVideoElement).muted = true; });
    expect(await video.evaluate(element => (element as HTMLVideoElement).muted)).toBe(true);
    await video.evaluate(element => { (element as HTMLVideoElement).muted = false; });
    expect(await video.evaluate(element => (element as HTMLVideoElement).muted)).toBe(false);
    await video.evaluate(element => { (element as HTMLVideoElement).currentTime = 6; });
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).currentTime)).toBeGreaterThanOrEqual(6);
    await page.waitForTimeout(1200); // One real heartbeat after the observed seek.
    await video.evaluate(element => (element as HTMLVideoElement).pause());
    const token = backend.connection.token, url = backend.connection.base_url;
    const progress = async () => (await (await fetch(`${url}/api/v1/progress`, { headers: { Authorization: `Bearer ${token}` } })).json()).items;
    await expect.poll(async () => (await progress())[0]?.position_ms ?? 0).toBeGreaterThanOrEqual(6000);
    const sessions = async () => (await (await fetch(`${url}/api/v1/sessions`, { headers: { Authorization: `Bearer ${token}` } })).json()).items;
    await expect.poll(async () => (await sessions())[0]?.state).toBe("paused");
    const activeTime = async () => (await sessions()).reduce((sum: number, row: { active_time_ms: number }) => sum + row.active_time_ms, 0);
    const paused = await activeTime();
    await page.getByText("Sound troubleshooting", { exact: true }).click();
    await page.getByRole("button", { name: "Test sound", exact: true }).click();
    await expect(page.getByText("Test tone sent.", { exact: false })).toBeVisible();
    await page.waitForTimeout(1200);
    expect(await activeTime()).toBe(paused);
    await page.getByRole("button", { name: "Back 10 seconds", exact: true }).click();
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).currentTime)).toBeLessThan(1);
    await page.getByRole("button", { name: "Forward 10 seconds", exact: true }).click();
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).currentTime)).toBeGreaterThanOrEqual(10);
    await page.getByLabel("Playback speed").selectOption("1.5");
    expect(await video.evaluate(element => (element as HTMLVideoElement).playbackRate)).toBe(1.5);
    await page.getByLabel("Subtitle file", { exact: true }).setInputFiles({ name: "Synthetic.srt", mimeType: "text/plain", buffer: Buffer.from("1\n00:00:01,000 --> 00:00:25,000\nSynthetic local subtitles\n") });
    await expect(page.getByText("Local subtitles loaded for this playback session.")).toBeVisible();
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).textTracks[0]?.cues?.length ?? 0)).toBe(1);
    await page.getByRole("button", { name: "Hide subtitles", exact: true }).click();
    expect(await video.evaluate(element => (element as HTMLVideoElement).textTracks[0].mode)).toBe("disabled");
    await page.getByRole("button", { name: "Show subtitles", exact: true }).click();
    await page.getByRole("region", { name: "Player: My generated movie", exact: true }).focus();
    await page.keyboard.press("l");
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).currentTime)).toBeGreaterThanOrEqual(20);
    await page.getByRole("button", { name: "Save & close player", exact: true }).click();
    await expect(video).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Your library." })).toBeFocused();
    const saved = (await progress())[0].position_ms;
    await page.getByRole("button", { name: "Play here", exact: true }).click();
    await expect.poll(() => page.locator("video").evaluate(element => (element as HTMLVideoElement).currentTime)).toBeGreaterThanOrEqual(saved / 1000 - 1);
    await page.screenshot({ path: resolve(repo, "runtime/evidence/local-player.png"), fullPage: true });
    expect((await progress())).toHaveLength(1);
    // A decoder failure/reset must not replace the verified bookmark with zero.
    await expect.poll(async () => (await progress())[0].position_ms).toBe(saved);
    await video.evaluate(element => {
      (element as HTMLVideoElement).currentTime = 0;
      element.dispatchEvent(new Event("error"));
    });
    await expect(page.getByText("Playback or progress saving failed.", { exact: false })).toBeVisible();
    await page.getByRole("button", { name: "Save & close player", exact: true }).click();
    await expect(video).toHaveCount(0);
    expect((await progress())[0].position_ms).toBe(saved);
    // Hold an actual startup response: Close must wait for exact session cleanup,
    // and delayed startup must never reset the already persisted bookmark.
    let releaseStartup!: () => void, startupIssued!: () => void;
    const held = new Promise<void>(resolve => { releaseStartup = resolve; });
    const issued = new Promise<void>(resolve => { startupIssued = resolve; });
    await page.route("**/api/v1/local-media/*/play", async route => {
      if (route.request().method() !== "POST") { await route.continue(); return; }
      const response = await route.fetch(); startupIssued();
      await held; await route.fulfill({ response });
    });
    await page.getByRole("button", { name: "Play here", exact: true }).click();
    await issued;
    const closeButton = page.getByRole("button", { name: "Save & close player", exact: true });
    await closeButton.click();
    await expect(closeButton).toBeDisabled();
    await expect(video).toHaveCount(1);
    releaseStartup();
    await expect(video).toHaveCount(0);
    expect((await progress())[0].position_ms).toBe(saved);
    await page.unroute("**/api/v1/local-media/*/play");
    const headers = { Authorization: `Bearer ${token}`, "Content-Type": "application/json" };
    const asset = (await (await fetch(`${url}/api/v1/local-media`, { headers })).json()).items[0].id;
    const atEnd = await (await fetch(`${url}/api/v1/local-media/${asset}/play`, { method: "POST", headers })).json();
    expect((await fetch(`${url}/api/v1/local-playback/${atEnd.session_id}/observations`, {
      method: "POST", headers, body: JSON.stringify({ event_id: crypto.randomUUID(), sequence: 0, elapsed_ms: 0,
        kind: "pause", state: "paused", position_ms: 30000, duration_ms: 30000, rate: 1 }),
    })).status).toBe(200);
    expect((await fetch(`${url}/api/v1/local-playback/${atEnd.session_id}/close`, { method: "POST", headers })).status).toBe(200);
    await page.getByRole("button", { name: "Play here", exact: true }).click();
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).currentTime)).toBe(30);
    await page.getByRole("button", { name: "Save & close player", exact: true }).click();
    await expect(video).toHaveCount(0);
    expect((await progress())[0].position_ms).toBe(30000);
  } finally {
    if (backend) await stop(backend.child);
    if (!resolve(root).startsWith(resolve(tmpdir()) + sep) || !root.includes("mediamark-player-")) throw new Error("Unsafe test cleanup");
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  }
});

async function startBackend(root: string): Promise<{ child: ChildProcessWithoutNullStreams; connection: { base_url: string; token: string } }> {
  const child = spawn(python, ["-m", "mediamark.sidecar"], { cwd: resolve(repo, "backend"), windowsHide: true });
  const lines = createInterface({ input: child.stdout });
  const first = once(lines, "line");
  child.stdin.write(JSON.stringify({ protocol_version: 3, type: "bootstrap", token: "a".repeat(64),
    nonce: "b".repeat(64), origin: "http://127.0.0.1:1420", data_dir: root }) + "\n");
  const timeout = setTimeout(() => child.kill(), 15000);
  try {
    const [line] = await Promise.race([first, once(child, "exit").then(() => { throw new Error("Test backend exited"); })]);
    const ready = JSON.parse(String(line));
    if (ready.type !== "ready") throw new Error("Test backend failed");
    return { child, connection: { base_url: `http://127.0.0.1:${ready.port}`, token: "a".repeat(64) } };
  } finally { clearTimeout(timeout); lines.close(); }
}

async function stop(child: ChildProcessWithoutNullStreams) {
  if (child.exitCode !== null) return;
  const exited = once(child, "exit");
  child.stdin.end();
  const timeout = setTimeout(() => child.kill(), 5000);
  try { await exited; } finally { clearTimeout(timeout); }
}

test("show cards open season details and next episode saves before crossing episode gaps", async ({ page }) => {
  const root = mkdtempSync(resolve(tmpdir(), "mediamark-shelf-"));
  let backend: Awaited<ReturnType<typeof startBackend>> | undefined;
  const audio = Buffer.alloc(44 + 16000 * 30);
  audio.write("RIFF"); audio.writeUInt32LE(audio.length - 8, 4); audio.write("WAVEfmt ", 8); audio.writeUInt32LE(16, 16);
  audio.writeUInt16LE(1, 20); audio.writeUInt16LE(1, 22); audio.writeUInt32LE(8000, 24); audio.writeUInt32LE(16000, 28); audio.writeUInt16LE(2, 32); audio.writeUInt16LE(16, 34); audio.write("data", 36); audio.writeUInt32LE(audio.length - 44, 40);
  try {
    backend = await startBackend(resolve(root, "data"));
    const connection = backend.connection, headers = { Authorization: `Bearer ${connection.token}`, "Content-Type": "application/json" };
    const add = async (body: object) => { const result = await fetch(`${connection.base_url}/api/v1/local-media/import`, { method: "POST", headers, body: JSON.stringify(body) }); expect(result.status).toBe(200); };
    for (const [season, numbers] of [[1, [1, 10]], [2, [1]]] as const) {
      const files = numbers.map(number => { const file = resolve(root, `Aurora S${season}E${number}.wav`); writeFileSync(file, audio); return { path: file, title: `Aurora — S0${season}E${String(number).padStart(2, "0")}`, episode_number: number }; });
      await add({ kind: "episode", series_title: "Aurora", season, files });
    }
    for (const title of ["Synthetic Coast", "Synthetic Night", "Synthetic Orbit", "Synthetic River", "Synthetic Valley", "Synthetic City", "Synthetic Garden"]) {
      const file = resolve(root, `${title}.mp4`); writeFileSync(file, "synthetic fixture, never played");
      await add({ kind: "movie", files: [{ path: file, title }] });
    }
    await page.addInitScript(({ connection }) => {
      const target = window as unknown as { isTauri: boolean; __TAURI_INTERNALS__: { invoke: (command: string) => Promise<unknown>; convertFileSrc: () => string } };
      target.isTauri = true; target.__TAURI_INTERNALS__ = { invoke: async command => command === "api_bootstrap" ? connection : command === "prepare_media_file" ? "synthetic.wav" : { phase: "ready", error_code: null }, convertFileSrc: () => "http://127.0.0.1:1420/__episodes.wav" };
    }, { connection });
    await page.route("**/__episodes.wav", async route => {
      const match = /bytes=(\d+)-(\d*)/.exec(route.request().headers().range ?? "");
      const start = match ? Number(match[1]) : 0, end = match?.[2] ? Math.min(Number(match[2]), audio.length - 1) : audio.length - 1;
      await route.fulfill({ status: match ? 206 : 200, contentType: "audio/wav", headers: { "Accept-Ranges": "bytes", ...(match ? { "Content-Range": `bytes ${start}-${end}/${audio.length}` } : {}) }, body: audio.subarray(start, end + 1) });
    });
    await page.setViewportSize({ width: 1600, height: 1000 });
    await page.goto("/");
    await page.getByRole("button", { name: "Continue as guest" }).click(); await page.getByRole("button", { name: "Library", exact: true }).click();
    await expect(page.locator(".poster-card")).toHaveCount(8);
    await expect(page.locator(".library-browser").getByText("Aurora — S01E01", { exact: true })).toHaveCount(0);
    await page.screenshot({ path: resolve(repo, "runtime/evidence/library-shelf.png"), fullPage: true });
    await page.setViewportSize({ width: 480, height: 850 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.screenshot({ path: resolve(repo, "runtime/evidence/library-shelf-narrow.png"), fullPage: true });
    await page.setViewportSize({ width: 1600, height: 1000 });
    await page.getByRole("button", { name: "Open Aurora", exact: true }).click();
    await page.locator(".library-browser").getByLabel("Season", { exact: true }).selectOption("1");
    await expect(page.locator(".episode-list h4")).toHaveText(["Aurora — S01E01", "Aurora — S01E10"]);
    await page.screenshot({ path: resolve(repo, "runtime/evidence/library-show.png"), fullPage: true });
    await page.setViewportSize({ width: 480, height: 850 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.screenshot({ path: resolve(repo, "runtime/evidence/library-show-narrow.png"), fullPage: true });
    await page.setViewportSize({ width: 1600, height: 1000 });
    await page.locator(".episode-list li").filter({ has: page.getByRole("heading", { name: "Aurora — S01E01", exact: true }) }).getByRole("button", { name: "Play here", exact: true }).click();
    const video = page.locator("video");
    await expect(page.getByRole("button", { name: "Forward 10 seconds" })).toBeEnabled();
    await page.getByRole("button", { name: "Forward 10 seconds" }).click();
    await expect.poll(() => video.evaluate(element => (element as HTMLVideoElement).currentTime)).toBeGreaterThanOrEqual(10);
    await expect(page.getByRole("button", { name: "Previous episode", exact: false })).toBeDisabled();
    const player = page.getByRole("region", { name: "Player: Aurora — S01E01", exact: true });
    await expect(player.getByRole("button", { name: "Next episode", exact: false })).toHaveAccessibleDescription("Aurora — S01E10");
    for (const width of [998, 320]) {
      await page.setViewportSize({ width, height: 820 });
      expect(await player.evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true);
      await player.screenshot({ path: resolve(repo, `runtime/evidence/player-layout-${width}.png`) });
    }
    await page.getByRole("button", { name: "Next episode", exact: false }).click();
    await expect(page.getByRole("region", { name: "Player: Aurora — S01E10", exact: true })).toBeVisible();
    const rows = (await (await fetch(`${connection.base_url}/api/v1/progress`, { headers })).json()).items;
    expect(rows.find((row: { title: string }) => row.title === "Aurora — S01E01").position_ms).toBeGreaterThanOrEqual(10000);
    await page.getByRole("button", { name: "Next episode", exact: false }).click();
    await expect(page.getByRole("region", { name: "Player: Aurora — S02E01", exact: true })).toBeVisible();
  } finally {
    if (backend) await stop(backend.child);
    if (!resolve(root).startsWith(resolve(tmpdir()) + sep) || !root.includes("mediamark-shelf-")) throw new Error("Unsafe test cleanup");
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  }
});

test("folder review cleans names and persists multiple seasons in numeric order", async ({ page }) => {
  const root = mkdtempSync(resolve(tmpdir(), "mediamark-folder-"));
  const names = ["Neon Genesis Evangelion S02E01 1080p Bluray FLAC 2.0 x265 - Ryuuga.mkv",
    "Neon Genesis Evangelion S01E10 1080p Bluray.mkv", "Neon Genesis Evangelion S01E02 1080p Bluray.mkv"];
  const files = names.map(name => resolve(root, name));
  for (const file of files) writeFileSync(file, "synthetic, never decoded");
  let backend: Awaited<ReturnType<typeof startBackend>> | undefined;
  try {
    backend = await startBackend(resolve(root, "data"));
    await page.addInitScript(({ connection, files }) => {
      const target = window as unknown as { isTauri: boolean; __TAURI_INTERNALS__: { invoke: (command: string) => Promise<unknown> } };
      target.isTauri = true; target.__TAURI_INTERNALS__ = { invoke: async command => command === "api_bootstrap" ? connection
        : command === "select_media_folder" ? { files, skipped: 1, truncated: false } : { phase: "ready", error_code: null } };
    }, { connection: backend.connection, files });
    await page.goto("/");
    await page.getByRole("button", { name: "Continue as guest" }).click();
    await page.getByRole("button", { name: "Library", exact: true }).click();
    await page.getByRole("button", { name: "Add folder", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Review selected files", exact: true })).toBeFocused();
    await expect(page.getByLabel("Title 1", { exact: true })).toHaveValue("Neon Genesis Evangelion — S01E02");
    await expect(page.getByLabel("Show 1", { exact: true })).toHaveValue("Neon Genesis Evangelion");
    await expect(page.getByLabel("Episode 2", { exact: true })).toHaveValue("10");
    await expect(page.getByLabel("Season 3", { exact: true })).toHaveValue("2");
    await page.screenshot({ path: resolve(repo, "runtime/evidence/folder-review.png"), fullPage: true });
    await page.getByRole("button", { name: "Add selected files", exact: true }).click();
    await expect(page.getByRole("status").filter({ hasText: "3 files added locally." })).toBeVisible();
    await expect(page.getByRole("button", { name: "Add folder", exact: true })).toBeFocused();
    await expect(page.getByRole("button", { name: "Open Neon Genesis Evangelion", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Open Neon Genesis Evangelion", exact: true }).click();
    await expect(page.locator(".episode-list h4")).toHaveText([
      "Neon Genesis Evangelion — S01E02", "Neon Genesis Evangelion — S01E10", "Neon Genesis Evangelion — S02E01"]);
    await page.reload();
    await page.getByRole("button", { name: "Continue as guest" }).click();
    await page.getByRole("button", { name: "Library", exact: true }).click();
    await expect(page.getByRole("button", { name: "Open Neon Genesis Evangelion", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Open Neon Genesis Evangelion", exact: true }).click();
    await expect(page.locator(".episode-list h4")).toHaveText([
      "Neon Genesis Evangelion — S01E02", "Neon Genesis Evangelion — S01E10", "Neon Genesis Evangelion — S02E01"]);
  } finally {
    if (backend) await stop(backend.child);
    if (!resolve(root).startsWith(resolve(tmpdir()) + sep) || !root.includes("mediamark-folder-")) throw new Error("Unsafe test cleanup");
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  }
});

test("synthetic playback survives service restart and is displayed through real authenticated HTTP", async ({ page }) => {
  const root = mkdtempSync(resolve(tmpdir(), "mediamark-browser-"));
  let backend: Awaited<ReturnType<typeof startBackend>> | undefined;
  const wrongOwner = createServer();
  let credentialConnections = 0;
  wrongOwner.on("connection", socket => { credentialConnections++; socket.destroy(); });
  try {
    execFileSync(python, ["-m", "mediamark.connectors.simulation", "--data-dir", root], { cwd: resolve(repo, "backend"), windowsHide: true });
    backend = await startBackend(root);
    // Mock only native IPC. All fetches/CORS/auth/SQLite data are real.
    await page.addInitScript(connection => {
      const target = window as unknown as { isTauri: boolean; testConnection: typeof connection;
        __TAURI_INTERNALS__: { invoke: (command: string) => Promise<unknown> } };
      target.isTauri = true; target.testConnection = connection;
      target.__TAURI_INTERNALS__ = { invoke: async command => command === "api_bootstrap"
        ? target.testConnection : { phase: "ready", error_code: null } };
    }, backend.connection);
    await page.goto("/");
    await page.getByRole("button", { name: "Continue as guest" }).click();
    await expect(page.getByText("12:34", { exact: true })).toHaveCount(2);
    await new Promise<void>(resolve => wrongOwner.listen(0, "127.0.0.1", resolve));
    await page.getByRole("button", { name: "Connections", exact: true }).click();
    await expect(page.getByText("VLC: disabled", { exact: true })).toBeVisible();
    // Session mode never reads/changes the user's VLC preferences or vault.
    await page.getByLabel("Remember and reconnect automatically", { exact: true }).uncheck();
    await page.getByLabel("VLC HTTP port", { exact: true }).fill(String((wrongOwner.address() as AddressInfo).port));
    await page.getByLabel("VLC HTTP password", { exact: true }).fill("synthetic-browser-secret");
    await page.getByRole("button", { name: "Connect VLC", exact: true }).click();
    await expect(page.getByText("The selected port belongs to another application.")).toBeVisible({ timeout: 10000 });
    await expect(page.getByLabel("VLC HTTP password", { exact: true })).toHaveValue("");
    expect(credentialConnections).toBe(0);
    await page.screenshot({ path: resolve(repo, "runtime/evidence/frontend-connections.png"), fullPage: true });
    await page.getByRole("button", { name: "Home", exact: true }).click();
    await expect(page.getByText("Latest session playing time: 0:04")).toBeVisible();
    await expect(page.getByText("Unmatched · simulation · stopped")).toBeVisible();
    await stop(backend.child); backend = undefined;
    await expect(page.getByRole("button", { name: "Restart local service" })).toBeVisible({ timeout: 10000 });
    backend = await startBackend(root);
    await page.evaluate(connection => { (window as unknown as { testConnection: typeof connection }).testConnection = connection; }, backend.connection);
    await expect(page.getByText("12:34", { exact: true })).toHaveCount(2, { timeout: 10000 });
    await page.getByRole("button", { name: "Library", exact: true }).click();
    await page.getByText("Manage catalog and source matches", { exact: true }).click();
    await page.getByLabel("Title name", { exact: true }).fill("Synthetic series");
    await page.getByRole("button", { name: "Add title", exact: true }).click();
    await expect(page.getByRole("status").filter({ hasText: "Saved locally." })).toBeVisible();
    await expect(page.getByText("Manage catalog and source matches", { exact: true })).toBeFocused();
    await expect(page.getByRole("button", { name: "Edit Synthetic series" })).toBeVisible();
    await page.getByLabel("Playable name", { exact: true }).fill("Synthetic episode 1");
    await page.getByRole("combobox", { name: "Playable type", exact: true }).selectOption("episode");
    await page.getByRole("combobox", { name: "Parent series", exact: true }).selectOption({ label: "Synthetic series" });
    await page.getByLabel("Season", { exact: true }).fill("1");
    await page.getByLabel("Episode", { exact: true }).fill("1");
    await page.getByRole("button", { name: "Add playable", exact: true }).click();
    await expect(page.getByRole("button", { name: "Edit Synthetic episode 1" })).toBeVisible();
    await page.getByRole("combobox", { name: "Match Unmatched media to", exact: true }).selectOption({ label: "Synthetic episode 1" });
    await page.getByRole("button", { name: "Confirm match", exact: true }).click();
    await expect(page.getByRole("status").filter({ hasText: "Source match saved locally." })).toBeVisible();
    await expect(page.getByText("Manage catalog and source matches", { exact: true })).toBeFocused();
    await expect(page.getByRole("combobox", { name: "Match Synthetic episode 1 to", exact: true })).toBeVisible();
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: resolve(repo, "runtime/evidence/frontend-library.png"), fullPage: true });
    await page.getByRole("button", { name: "Home", exact: true }).click();
    await expect(page.getByText("Synthetic episode 1", { exact: true })).toHaveCount(3);
    await expect(page.getByText("12:34", { exact: true })).toHaveCount(2);
    await page.screenshot({ path: resolve(repo, "runtime/evidence/dashboard-simulation.png"), fullPage: true });
  } finally {
    if (wrongOwner.listening) await new Promise<void>((resolve, reject) => wrongOwner.close(error => error ? reject(error) : resolve()));
    if (backend) await stop(backend.child);
    if (!resolve(root).startsWith(resolve(tmpdir()) + sep) || !root.includes("mediamark-browser-")) throw new Error("Unsafe test cleanup root");
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  }
});

test("dashboard visual states and navigation use explicit synthetic fixtures", async ({ page }) => {
  const connection = { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) };
  const titles = ["Northbound", "The quiet archive", "Night signals", "A last horizon"];
  const progress = titles.map((title, index) => ({ playable_id: `synthetic-${index}`, device_id: "synthetic-device", title,
    last_session_id: `00000000-0000-4000-8000-${String(index).padStart(12, "0")}`,
    identity_status: index === 2 ? "provisional" : "confirmed", position_ms: (index + 1) * 754000,
    completed: false, file_path: `J:\\Synthetic Media\\${title}.mkv` }));
  const sessions = progress.map((row, index) => ({ ...row, id: row.last_session_id, source: "vlc",
    state: index === 0 ? "paused" : "stopped", active_time_ms: 24000 + index * 1000, duration_ms: 5400000 }));
  const outside: string[] = [];
  let empty = false;
  const resumes: string[] = [];
  page.on("request", request => { if (!new URL(request.url()).hostname.match(/^(127\.0\.0\.1|localhost)$/)) outside.push(request.url()); });
  await page.addInitScript(connection => {
    const target = window as unknown as { isTauri: boolean; __TAURI_INTERNALS__: { invoke: (command: string) => Promise<unknown> } };
    target.isTauri = true; target.__TAURI_INTERNALS__ = { invoke: async command => command === "api_bootstrap" ? connection : { phase: "ready", error_code: null } };
  }, connection);
  await page.route("http://127.0.0.1:43123/**", async route => {
    const request = route.request(), path = new URL(request.url()).pathname;
    if (path.endsWith("/resume") && request.method() === "POST") {
      expect(request.postData()).toBeNull();
      resumes.push(path);
    }
    const body = path.endsWith("/ready") ? { status: "ready", components: { api: "ready", storage: "ready" } }
      : path.endsWith("/resume") ? { status: "resumed", verified_position_ms: 754000 }
        : { items: empty ? [] : path.endsWith("/sessions") ? sessions : progress, next_cursor: null };
    await route.fulfill({ status: request.method() === "OPTIONS" ? 204 : 200,
      headers: { "Access-Control-Allow-Origin": "http://127.0.0.1:1420", "Access-Control-Allow-Headers": "authorization,content-type", "Access-Control-Allow-Methods": "GET,POST" },
      contentType: "application/json", body: request.method() === "OPTIONS" ? "" : JSON.stringify(body) });
  });
  await page.setViewportSize({ width: 1440, height: 1050 });
  await page.goto("/");
  await page.getByRole("button", { name: "Continue as guest" }).click();
  await expect(page.getByRole("heading", { name: "Northbound", level: 2 })).toBeVisible();
  await expect(page.getByRole("region", { name: "Saved progress" }).locator(".media-card")).toHaveCount(4);
  expect(resumes).toHaveLength(0);
  await page.getByRole("region", { name: "Northbound", exact: true }).getByRole("button", { name: "Resume Northbound in VLC" }).click();
  await expect(page.getByText("VLC resumed. Verified position: 12:34.")).toBeVisible();
  expect(resumes).toEqual(["/api/v1/sessions/00000000-0000-4000-8000-000000000000/resume"]);
  await page.screenshot({ path: resolve(repo, "runtime/evidence/frontend-desktop.png"), fullPage: true });
  await page.getByRole("button", { name: "View session details" }).click();
  await expect(page.getByText("Playback state: paused")).toBeVisible();
  await page.getByRole("button", { name: "History", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Playback history" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Saved progress" })).toHaveCount(0);
  await page.getByRole("button", { name: "Saved progress", exact: true }).click();
  await expect(page.getByRole("region", { name: "Recently played" })).toHaveCount(0);
  await page.getByRole("button", { name: "Home", exact: true }).click();
  await page.setViewportSize({ width: 480, height: 850 });
  await expect(page.getByRole("heading", { name: "Northbound", level: 2 })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: resolve(repo, "runtime/evidence/frontend-narrow.png"), fullPage: true });
  empty = true;
  await page.setViewportSize({ width: 1000, height: 720 });
  await page.getByRole("button", { name: "History", exact: true }).click();
  await page.getByRole("button", { name: "Home", exact: true }).click();
  await expect(page.getByText("No saved progress yet.")).toBeVisible();
  await page.screenshot({ path: resolve(repo, "runtime/evidence/frontend-empty.png"), fullPage: true });
  expect(outside).toEqual([]);
});
