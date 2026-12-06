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
from pathlib import Path
from queue import Queue

import httpx
import pytest
from test_audio_converter_vlc import synthetic_source

from mediamark.connectors.simulation import simulate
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
    assert not list(extracted.rglob("*.sqlite3"))
    assert not list(extracted.rglob("vlc-automatic.json"))
    assert not list(extracted.rglob("ffmpeg*.exe"))  # Fixture generator is dev-only.
    assert (extracted / "licenses/hls.js-LICENSE.txt").is_file()
    assert (extracted / "licenses/Apache-2.0.txt").is_file()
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
            assert client.get("/api/v1/progress").json()["items"][0]["position_ms"] == 754000
            assert not client.get("/api/v1/connectors").json()["vlc"]["automatic_enabled"]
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
