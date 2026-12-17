"""Read-only installer extraction: no installer execution, registry edits or user data."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import wave
from datetime import UTC, datetime
from pathlib import Path
from queue import Queue
from urllib.parse import quote
from uuid import uuid4

import httpx
import pytest
from test_audio_converter_vlc import synthetic_source

from mediamark.connectors.simulation import simulate
from mediamark.connectors.youtube_thumbnails import CACHE_MARKER
from mediamark.local_media.compatibility import MARKER
from mediamark.local_media.formats import mp4_metadata
from mediamark.local_media.segments import valid_transport

ROOT = Path(__file__).resolve().parents[3]
INSTALLER = ROOT / "dist/MediaMark-Setup.exe"
SEVEN_ZIP = shutil.which("7z")


@pytest.mark.skipif(
    sys.platform != "win32" or not SEVEN_ZIP or not INSTALLER.is_file(),
    reason="Build scripts/Package-Desktop.ps1 and provide 7z for installer extraction proof",
)
def test_single_installer_payload_relocates_and_reads_isolated_history(tmp_path):
    config = json.loads((ROOT / "apps/desktop/src-tauri/tauri.conf.json").read_text("utf-8"))
    versioned = (
        ROOT
        / f"apps/desktop/src-tauri/target/release/bundle/nsis/MediaMark_{config['version']}_x64-setup.exe"
    )
    assert (
        hashlib.sha256(INSTALLER.read_bytes()).digest()
        == hashlib.sha256(versioned.read_bytes()).digest()
    )
    extracted = tmp_path / "Extracted app with spaces"
    result = subprocess.run(
        [SEVEN_ZIP, "x", str(INSTALLER), f"-o{extracted}", "-y"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert result.returncode == 0
    for name in ["mediamark-desktop.exe", "mediamark-sidecar.exe", "_internal"]:
        assert (extracted / name).exists()
    release = ROOT / "apps/desktop/src-tauri/target/release"
    for name in ["mediamark-desktop.exe", "mediamark-sidecar.exe"]:
        expected = (release / name).read_bytes()
        if name == "mediamark-desktop.exe":
            # Tauri patches only its fixed bundle marker for NSIS, then restores
            # the unbundled build. All frontend/native bytes must otherwise match.
            marker = b"__TAURI_BUNDLE_TYPE_VAR_UNK"
            assert expected.count(marker) == 1
            expected = expected.replace(marker, b"__TAURI_BUNDLE_TYPE_VAR_NSS")
        assert (
            hashlib.sha256((extracted / name).read_bytes()).digest()
            == hashlib.sha256(expected).digest()
        )
    assert list((extracted / "_internal").glob("python3*.dll"))
    packaged_auth = extracted / "_internal" / "mediamark" / "core" / "supabase_public.json"
    assert (
        packaged_auth.read_bytes()
        == (ROOT / "backend/mediamark/core/supabase_public.json").read_bytes()
    )
    assert not list(extracted.rglob("*.sqlite3"))
    assert not list(extracted.rglob("vlc-automatic.json"))
    assert not list(extracted.rglob("ffmpeg*.exe"))  # Fixture generator is dev-only.
    assert (extracted / "licenses/hls.js-LICENSE.txt").is_file()
    assert (extracted / "licenses/Apache-2.0.txt").is_file()
    extension = extracted / "youtube-extension"
    expected_extension = ROOT / "apps/browser-extension/dist"
    for name in (
        "manifest.json",
        "popup.html",
        "popup.css",
        "popup.js",
        "observer.js",
        "auto-start.js",
        "pairing-worker.js",
        "loopback-writer.js",
        "site-observer.js",
        "site-origin.js",
        "site-popup.js",
        "site-worker.js",
        "episode-writer.js",
        "episode-cover.js",
    ):
        assert (extension / name).read_bytes() == (expected_extension / name).read_bytes()
    manifest = json.loads((extension / "manifest.json").read_text("utf-8"))
    assert manifest["manifest_version"] == 3
    assert manifest["optional_host_permissions"] == [
        "http://127.0.0.1/*",
        "https://www.youtube.com/*",
        "https://*/*",
    ]
    assert "nativeMessaging" in manifest["permissions"]
    assert "host_permissions" not in manifest
    bundled_vlc = extracted / "libvlc"
    staged_vlc = ROOT / "apps/desktop/src-tauri/binaries/libvlc"
    for name in ("libvlc.dll", "libvlccore.dll", "COPYING.txt"):
        assert (bundled_vlc / name).read_bytes() == (staged_vlc / name).read_bytes()
    assert list((bundled_vlc / "plugins/codec").glob("*.dll"))
    assert list((bundled_vlc / "plugins/video_output").glob("*.dll"))
    assert list((bundled_vlc / "plugins/audio_output").glob("*.dll"))
    assert not (bundled_vlc / "vlc.exe").exists()
    data = tmp_path / "isolated-data"
    simulate(data)
    # Existing Windows installations have the exact old CRLF ownership marker.
    cache = data / "audio-cache-v1"
    cache.mkdir(exist_ok=True)
    (cache / ".mediamark-cache").write_bytes(MARKER.replace("\n", "\r\n").encode("utf-8"))
    environment = os.environ.copy()
    environment["PATH"] = str(Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32")
    environment.pop("PYTHONHOME", None)
    environment.pop("PYTHONPATH", None)
    environment.pop("MEDIAMARK_DATA_DIR", None)
    process = subprocess.Popen(
        [str(extracted / "mediamark-sidecar.exe")],
        cwd=tmp_path,
        env=environment,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        process.stdin.write(
            json.dumps(
                {
                    "protocol_version": 3,
                    "type": "bootstrap",
                    "token": "a" * 64,
                    "nonce": "b" * 64,
                    "origin": "http://tauri.localhost",
                    "data_dir": str(data),
                }
            )
            + "\n"
        )
        process.stdin.flush()
        frames = Queue()
        threading.Thread(
            target=lambda: frames.put(process.stdout.readline(4097)), daemon=True
        ).start()
        ready = json.loads(frames.get(timeout=15))
        assert ready["type"] == "ready" and ready["frozen"]
        with httpx.Client(
            base_url=f"http://127.0.0.1:{ready['port']}",
            trust_env=False,
            headers={"Authorization": "Bearer " + "a" * 64},
            timeout=5,
        ) as client:
            assert client.get("/api/v1/ready").json()["status"] == "ready"
            assert client.get("/api/v1/account").json() == {"state": "signed_out"}
            preflight = client.options("/api/v1/account/google-start", headers={
                "Origin": "http://tauri.localhost",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization",
            })
            assert preflight.status_code == 204
            assert preflight.headers["Access-Control-Allow-Methods"] == "POST"
            assert client.get("/api/v1/progress").json()["items"][0]["position_ms"] == 754000
            assert not client.get("/api/v1/connectors").json()["vlc"]["automatic_enabled"]
            assert client.get("/api/v1/connectors/youtube").json() == {"extension_id": None}
            assert client.post("/api/v1/connectors/youtube/connect").status_code == 503
            assert (
                client.post("/api/v1/connectors/youtube/connect?extension=other").status_code == 422
            )
            extension_id = "p" * 32
            approval = client.post(
                "/api/v1/connectors/youtube/approve", json={"extension_id": extension_id}
            )
            assert approval.status_code == 200
            grant = approval.json()
            browser_headers = {
                "Origin": f"chrome-extension://{extension_id}",
                "Authorization": f"Bearer {grant['token']}",
                "X-MediaMark-YouTube-Title": quote("Synthetic YouTube café"),
            }
            event = {
                "schema_version": 1,
                "event_id": str(uuid4()),
                "session_id": str(uuid4()),
                "device_id": grant["device_id"],
                "connector_instance_id": grant["connector_instance_id"],
                "source": "youtube",
                "source_item_key": "Fixture0001",
                "sequence": 0,
                "event_type": "snapshot",
                "observed_state": "paused",
                "reason": "startup",
                "observed_monotonic_ms": 0,
                "occurred_at": datetime.now(UTC)
                .isoformat(timespec="milliseconds")
                .replace("+00:00", "Z"),
                "position_ms": 42000,
                "duration_ms": 60000,
                "playback_rate": 1,
            }
            browser_headers.update({
                "X-MediaMark-YouTube-Channel": quote("@SyntheticChannel"),
                "X-MediaMark-YouTube-Category": quote("Science & Technology"),
                "X-MediaMark-YouTube-Description": quote("This documentary explores the deep ocean."),
            })
            assert (
                client.post("/api/v1/playback-events", json=event, headers=browser_headers)
            ).status_code == 201
            assert client.get("/api/v1/progress", headers=browser_headers).status_code == 403
            assert (
                client.post(
                    "/api/v1/connectors/youtube/connect", headers=browser_headers
                ).status_code
                == 403
            )
            assert client.post("/api/v1/connectors/youtube/disconnect").status_code == 200
            assert (
                client.post("/api/v1/playback-events", json=event, headers=browser_headers)
            ).status_code == 403
            assert any(
                row["last_session_id"] == event["session_id"]
                and row["position_ms"] == 42000
                and row["title"] == "Synthetic YouTube café"
                and row["source"] == "youtube"
                and row["youtube_video_id"] == "Fixture0001"
                for row in client.get("/api/v1/progress").json()["items"]
            )
            assert any(
                row["id"] == event["session_id"]
                and row["source"] == "youtube"
                and row["youtube_video_id"] == "Fixture0001"
                for row in client.get("/api/v1/sessions").json()["items"]
            )
            history = client.get("/api/v1/sessions", params={"history": "youtube", "limit": 1})
            assert history.status_code == 200
            assert [row["id"] for row in history.json()["items"]] == [event["session_id"]]
            assert history.json()["items"][0]["youtube_channel"] == "@SyntheticChannel"
            assert history.json()["items"][0]["youtube_category"] == "Science & Technology"
            assert history.json()["items"][0]["youtube_description"] == "This documentary explores the deep ocean."
            category_history = client.get("/api/v1/youtube/category-history", params={"limit": 1})
            assert category_history.status_code == 200
            assert category_history.json()["next_cursor"] is None
            category_video, = category_history.json()["items"]
            assert category_video["youtube_video_id"] == "Fixture0001"
            assert category_video["youtube_description"] == "This documentary explores the deep ocean."
            assert "file_path" not in category_video and "diagnostics" not in category_video
            local_history = client.get("/api/v1/sessions", params={"history": "local"})
            assert local_history.status_code == 200
            assert all(
                row["source"] in {"vlc", "mediamark"} for row in local_history.json()["items"]
            )
            thumbnails = data / "youtube-thumbnails-v1"
            thumbnails.mkdir()
            (thumbnails / ".mediamark-cache").write_bytes(CACHE_MARKER)
            image = b"\xff\xd8synthetic-thumbnail\xff\xd9"
            (thumbnails / "Fixture0001.jpg").write_bytes(image)
            thumbnail = client.get("/api/v1/youtube/thumbnails/Fixture0001")
            assert (thumbnail.status_code, thumbnail.content) == (200, image)
            assert thumbnail.headers["content-type"] == "image/jpeg"
            # Exercise the new modules from the extracted frozen runtime as well.
            media = tmp_path / "generated media.wav"
            with wave.open(str(media), "wb") as output:
                output.setnchannels(1)
                output.setsampwidth(2)
                output.setframerate(8000)
                output.writeframes(b"\0\0" * 16000)
            imported = client.post(
                "/api/v1/local-media/import",
                json={"kind": "movie", "files": [{"path": str(media), "title": "Synthetic"}]},
            )
            assert imported.status_code == 200
            asset = imported.json()["items"][0]["id"]
            assert client.get(f"/api/v1/local-media/{asset}/file").json() == {
                "file_path": str(media)
            }
            session = client.post(f"/api/v1/local-media/{asset}/play").json()["session_id"]
            saved = client.post(
                f"/api/v1/local-playback/{session}/observations",
                json={
                    "event_id": "00000000-0000-4000-8000-000000000001",
                    "sequence": 0,
                    "elapsed_ms": 0,
                    "kind": "pause",
                    "state": "paused",
                    "position_ms": 1000,
                    "duration_ms": 2000,
                    "rate": 1.0,
                },
            )
            assert saved.status_code == 200
            assert client.post(f"/api/v1/local-playback/{session}/close").status_code == 200
            assert client.get("/api/v1/local-media").json()["items"][0]["position_ms"] == 1000
            from_history = f"/api/v1/local-playback/from-history/{session}"
            assert client.post(from_history).json()["id"] == asset
            rewatch = client.post(f"/api/v1/local-media/{asset}/play").json()["session_id"]
            assert (
                client.post(
                    f"/api/v1/local-playback/{rewatch}/observations",
                    json={
                        "event_id": "00000000-0000-4000-8000-000000000002",
                        "sequence": 0,
                        "elapsed_ms": 0,
                        "kind": "pause",
                        "state": "paused",
                        "position_ms": 400,
                        "duration_ms": 2000,
                        "rate": 1.0,
                    },
                ).status_code
                == 200
            )
            assert client.post(f"/api/v1/local-playback/{rewatch}/close").status_code == 200
            history = client.get("/api/v1/sessions?history=local").json()["items"]
            assert [(row["id"], row["position_ms"]) for row in history] == [(rewatch, 400)]
            raw = client.get("/api/v1/sessions").json()["items"]
            assert next(row for row in raw if row["id"] == session)["position_ms"] == 1000
            assert client.post(from_history).json()["position_ms"] == 400
            episodes = []
            for number in [10, 2]:
                episode = tmp_path / f"Synthetic S01E{number}.mkv"
                episode.write_bytes(b"synthetic, never decoded")
                episodes.append(
                    {"path": str(episode), "title": f"Episode {number}", "episode_number": number}
                )
            assert (
                client.post(
                    "/api/v1/local-media/import",
                    json={
                        "kind": "episode",
                        "series_title": "Synthetic series",
                        "season": 1,
                        "files": episodes,
                    },
                ).status_code
                == 200
            )
            rows = client.get("/api/v1/local-media").json()["items"]
            assert [row["episode_number"] for row in rows if row["kind"] == "episode"] == [2, 10]
            groups = client.get("/api/v1/local-library?kind=series").json()["items"]
            assert len(groups) == 1 and groups[0]["playable_count"] == 2
            group = client.get(f"/api/v1/local-library/{groups[0]['id']}?season=1").json()
            assert group["seasons"] == [1]
            assert [row["episode_number"] for row in group["items"]] == [2, 10]
            neighbors = client.get(
                f"/api/v1/local-media/{group['items'][0]['id']}/neighbors"
            ).json()
            assert neighbors["previous"] is None
            assert neighbors["next"]["episode_number"] == 10
            generated = synthetic_source(tmp_path)
            imported = client.post(
                "/api/v1/local-media/import",
                json={
                    "kind": "movie",
                    "files": [{"path": str(generated), "title": "Synthetic codec"}],
                },
            )
            assert imported.status_code == 200
            codec_asset = imported.json()["items"][0]["id"]
            result = client.post(f"/api/v1/local-media/{codec_asset}/prepare")
            assert result.status_code == 200
            deadline = time.monotonic() + 30
            while result.json()["state"] == "preparing" and time.monotonic() < deadline:
                time.sleep(0.05)
                result = client.get(f"/api/v1/local-media/{codec_asset}/preparation")
            assert result.json() == {"state": "ready", "converted": True}
            converted_file = Path(
                client.get(f"/api/v1/local-media/{codec_asset}/file").json()["file_path"]
            )
            assert converted_file != generated
            assert {b"avc1", b"mp4a"} <= mp4_metadata(converted_file)[0]
            plan = client.post(f"/api/v1/local-media/{codec_asset}/stream").json()
            assert plan["streaming"]
            prefix = f"/api/v1/local-media/{codec_asset}/stream/{plan['stream_id']}"
            assert "#EXT-X-ENDLIST" in client.get(prefix + "/index.m3u8").text
            response = client.get(prefix + "/segment/0.ts")
            assert response.status_code == 200
            segment = tmp_path / "verified-generated-segment.ts"
            segment.write_bytes(response.content)
            assert valid_transport(segment)
            assert client.post(prefix + "/close").status_code == 200
        process.stdin.close()
        assert process.wait(timeout=6) == 0
        assert not converted_file.exists()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
