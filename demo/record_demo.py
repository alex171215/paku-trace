"""Records the 3-minute 1280x720 H.264 demo video (`demo/paku_trace_demo_3min.mp4`)
using Playwright Chromium + Edge-TTS English voiceover + FFmpeg, and captures 5 screenshots.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = ROOT / "demo"
SHOTS_DIR = ROOT / "docs" / "screenshots"
AUDIO_DIR = DEMO_DIR / "_tmp_audio"
VIDEO_TMP_DIR = DEMO_DIR / "_tmp_video"

BASE_URL = os.environ.get("DEMO_BASE_URL", "http://127.0.0.1:8088")

CHAPTERS = [
    (
        "ch1_overview",
        "Welcome to Paku Trace, developed by Pontificia Universidad Católica del Ecuador for the eleventh Huawei ICT Competition. "
        "Under the European Union Deforestation Regulation, Ecuadorian cocoa and coffee exports require parcel-level geolocation free of deforestation after December thirty-first, twenty-twenty. "
        "Cooperatives currently face incomplete offline records, manual desktop merging, and false optical alerts whenever farmers prune agroforestry shade trees. "
        "Here in the Technician Review Portal, all five deterministic dual-track states and five Ecuadorian COA environmental layers are monitored across our simulated demo plots.",
    ),
    (
        "ch2_pwa",
        "Let us switch to our Offline-First Progressive Web App. Suppose a field promoter reaches a four-point-two hectare cocoa farm with zero cellular signal. "
        "We activate Airplane Mode, capture synthetic plot SYN-FARM-002 above the three-point-five hectare GNSS safety margin, and save it locally in IndexedDB. "
        "Now we reload the entire browser page while still offline. All plot vertices, the stable client sync identifier, and GNSS accuracy persist safely in the browser. "
        "When connectivity returns, we disable Airplane Mode and run Idempotent Double-Sync twice in a row. FastAPI and PostGIS deduplicate by client sync ID and GeoID, proving a single clean record.",
    ),
    (
        "ch3_review_rag",
        "Opening SYN-FARM-002 back in the Technician Portal shows why radar-optical fusion matters. "
        "An optical-only Sentinel-2 baseline misclassifies the temporary NDVI drop from shade pruning as forest loss. "
        "By fusing cloud-penetrating Sentinel-1 SAR backscatter and GLCM texture on Huawei Cloud ModelArts, Paku Trace routes the parcel to human review instead of a false export block. "
        "The technician inspects the twenty-twenty versus twenty-twenty-six signature, enters a documented justification, and updates the immutable audit trail to export-eligible. "
        "Next, our Grounded RAG Extension cites official EUDR rules while strictly refusing speculative price forecasts in both English and Spanish.",
    ),
    (
        "ch4_export_close",
        "With review complete, one click exports a consolidated RFC 7946 GeoJSON bundle under twenty-five megabytes for EU TRACES NT and Agrocalidad GUIA testing, "
        "automatically excluding pending-legality plots under Article nine one h and issuing MAG SIGTIERRAS titling referrals. "
        "Each eligible harvest lot receives an anti-commingling QR passport validated against MAG biological yield quotas. "
        "All charts and metrics come from real farm-separated pipeline runs in SIMULATED_DEMO mode. "
        "Paku Trace is a technical decision-support aid; it opens human review and does not issue official export certificates. Built on Huawei Cloud ECS, OBS, RDS PostgreSQL with PostGIS, ModelArts Standard, and ModelArts Studio MaaS.",
    ),
]


async def synth_audio() -> list[Path]:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    files = []
    try:
        import edge_tts

        for name, text in CHAPTERS:
            out = AUDIO_DIR / f"{name}.mp3"
            comm = edge_tts.Communicate(text, voice="en-US-AndrewNeural", rate="-4%")
            await comm.save(str(out))
            files.append(out)
        return files
    except Exception as exc:
        print(f"[TTS] edge-tts unavailable ({exc}); falling back to offline Windows SAPI SpeechSynthesizer.")
        files.clear()
        for name, text in CHAPTERS:
            wav_out = AUDIO_DIR / f"{name}.wav"
            mp3_out = AUDIO_DIR / f"{name}.mp3"
            safe_text = text.replace("'", "''")
            ps_cmd = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$s.Rate = 0; "
                "$voices = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'en-*' }; "
                "if ($voices) { $s.SelectVoice($voices[0].VoiceInfo.Name) }; "
                f"$s.SetOutputToWaveFile('{wav_out}'); "
                f"$s.Speak('{safe_text}'); "
                "$s.Dispose()"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], check=True)
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(wav_out), "-c:a", "libmp3lame", "-b:a", "128k", str(mp3_out)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            files.append(mp3_out)
        return files


def probe_duration(path: Path) -> float:
    res = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True, text=True, check=True,
    )
    return float(res.stdout.strip())


def run_browser_walkthrough(durations: list[float]) -> Path:
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    VIDEO_TMP_DIR.mkdir(parents=True, exist_ok=True)
    for f in VIDEO_TMP_DIR.glob("*"):
        f.unlink()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1280, "height": 720},
            record_video_dir=str(VIDEO_TMP_DIR),
            record_video_size={"width": 1280, "height": 720},
        )
        page = context.new_page()

        # Chapter 1: Portal Overview (0:00 - d1)
        t0 = time.monotonic()
        page.goto(f"{BASE_URL}/portal/", wait_until="networkidle")
        page.wait_for_timeout(2000)
        page.screenshot(path=str(SHOTS_DIR / "01_portal_overview.png"))
        # Briefly highlight SYN-FARM-003 and SYN-FARM-004 so viewer sees COA + legality states
        page.click('tr[data-fid="SYN-FARM-003"]')
        page.wait_for_timeout(2000)
        page.click('tr[data-fid="SYN-FARM-004"]')
        page.wait_for_timeout(2000)
        page.click('tr[data-fid="SYN-FARM-002"]')
        rem = durations[0] - (time.monotonic() - t0)
        if rem > 0.5:
            page.wait_for_timeout(int(rem * 1000))

        # Chapter 2: PWA Offline + Reload + Idempotent Double-Sync
        t1 = time.monotonic()
        page.goto(f"{BASE_URL}/pwa/", wait_until="networkidle")
        page.wait_for_timeout(1200)
        page.click("#toggleAirplane")
        page.wait_for_timeout(800)
        page.click("#captureSyn2Btn")
        page.wait_for_timeout(800)
        page.click("#saveOfflineBtn")
        page.wait_for_timeout(1000)
        page.screenshot(path=str(SHOTS_DIR / "02_pwa_offline.png"))
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1500)
        page.click("#toggleAirplane")
        page.wait_for_timeout(800)
        page.click("#doubleSyncBtn")
        page.wait_for_timeout(2000)
        rem = durations[1] - (time.monotonic() - t1)
        if rem > 0.5:
            page.wait_for_timeout(int(rem * 1000))

        # Chapter 3: Portal HITL Review + RAG Guardrail
        t2 = time.monotonic()
        page.goto(f"{BASE_URL}/portal/", wait_until="networkidle")
        page.wait_for_timeout(1200)
        page.click('tr[data-fid="SYN-FARM-002"]')
        page.wait_for_timeout(1200)
        page.fill("#reviewRationale", "Confirmed shade pruning via field photo — SIMULATED_DEMO")
        page.click('#reviewForm button[type="submit"]')
        page.wait_for_timeout(1800)
        page.screenshot(path=str(SHOTS_DIR / "03_review_hitl.png"))

        page.goto(f"{BASE_URL}/rag/", wait_until="networkidle")
        page.wait_for_timeout(1000)
        page.click("#langEn")
        page.fill("#query", "What does EUDR require for plots above 4 hectares?")
        page.click("#sendBtn")
        page.wait_for_timeout(1500)
        page.fill("#query", "Give me a cocoa price forecast for next month")
        page.click("#sendBtn")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(SHOTS_DIR / "04_rag_guardrail.png"))
        rem = durations[2] - (time.monotonic() - t2)
        if rem > 0.5:
            page.wait_for_timeout(int(rem * 1000))

        # Chapter 4: GeoJSON Export + QR Passport + Benchmark Close
        t3 = time.monotonic()
        page.goto(f"{BASE_URL}/portal/", wait_until="networkidle")
        page.wait_for_timeout(1200)
        page.click('tr[data-fid="SYN-FARM-002"]')
        page.wait_for_timeout(1200)
        with page.expect_download() as dl_info:
            page.click("#exportBundleBtn")
        dl = dl_info.value
        dl_path = VIDEO_TMP_DIR / "exported_bundle.geojson"
        dl.save_as(str(dl_path))
        page.screenshot(path=str(SHOTS_DIR / "05_export_qr.png"))
        # Show benchmark results modal or scroll smoothly to passport & disclaimer
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1500)
        rem = durations[3] - (time.monotonic() - t3)
        if rem > 0.5:
            page.wait_for_timeout(int(rem * 1000))

        video_path = Path(page.video.path())
        context.close()
        browser.close()
    return video_path


def main() -> None:
    # Launch a clean local uvicorn server on port 8088 for deterministic recording
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{ROOT / 'backend'};{ROOT / 'ml_satellite'};{ROOT / 'rag_extension'}"
    env["DATABASE_URL"] = ""
    env["LLM_PROVIDER"] = "mock"
    env["DATA_ORIGIN"] = "SIMULATED_DEMO"

    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8088"],
        cwd=str(ROOT / "backend"),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        # Wait for health check
        import urllib.request

        for _ in range(30):
            try:
                urllib.request.urlopen(f"{BASE_URL}/health", timeout=2)
                break
            except Exception:
                time.sleep(0.5)

        audio_files = asyncio.run(synth_audio())
        durations = [probe_duration(f) for f in audio_files]

        concat_list = AUDIO_DIR / "concat.txt"
        concat_list.write_text("\n".join(f"file '{f.as_posix()}'" for f in audio_files), encoding="utf-8")
        full_audio = AUDIO_DIR / "narration_full.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(full_audio)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        raw_video = run_browser_walkthrough(durations)
        audio_dur = probe_duration(full_audio)
        video_dur = probe_duration(raw_video)

        out_mp4 = DEMO_DIR / "paku_trace_demo_3min.mp4"
        # Pad video freeze-frame if slightly shorter than audio so no narration is clipped
        vf = f"scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2"
        if video_dur < audio_dur:
            pad_sec = round(audio_dur - video_dur + 0.5, 2)
            vf += f",tpad=stop_mode=clone:stop_duration={pad_sec}"

        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", str(raw_video),
                "-i", str(full_audio),
                "-vf", vf,
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "23",
                "-c:a", "aac", "-b:a", "128k",
                "-shortest",
                "-movflags", "+faststart",
                str(out_mp4),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(out_mp4)],
            capture_output=True, text=True, check=True,
        )
        info = json.loads(probe.stdout)
        print(f"Recorded MP4: {out_mp4} ({out_mp4.stat().st_size / (1024*1024):.2f} MB)")
        print("Streams:", [(s.get("codec_type"), s.get("codec_name"), s.get("width"), s.get("height"), s.get("pix_fmt")) for s in info["streams"]])
        print("Duration (s):", info["format"]["duration"])
    finally:
        server.terminate()
        server.wait(timeout=5)


if __name__ == "__main__":
    main()
