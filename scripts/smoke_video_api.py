"""Smoke POST /api/media/video/analyze"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
video = ROOT / "uploads" / "videos" / "smoke_test.avi"
if not video.exists():
    raise SystemExit(f"missing {video}")

data = video.read_bytes()
boundary = "----bound"
chunks = [
    f"--{boundary}\r\n".encode(),
    b'Content-Disposition: form-data; name="file"; filename="smoke_test.avi"\r\n',
    b"Content-Type: video/avi\r\n\r\n",
    data,
    b"\r\n",
    f"--{boundary}--\r\n".encode(),
]
body = b"".join(chunks)
req = urllib.request.Request(
    "http://127.0.0.1:3001/api/media/video/analyze",
    data=body,
    headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=120) as r:
    payload = json.loads(r.read().decode())
print("code", payload.get("code"))
print("engine", (payload.get("data") or {}).get("analysis", {}).get("engine"))
print("frames", (payload.get("data") or {}).get("frameCount"))
