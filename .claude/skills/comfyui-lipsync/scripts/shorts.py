#!/usr/bin/env python3
"""Turn one voice recording + one avatar image into a full-length lipsynced video.

  python shorts.py --voice voice.m4a --avatar me.png --workflow api.json --out short.mp4
  python shorts.py --voice voice.m4a --plan          only show how the voice would be split

api.json is a lipsync_2_* workflow exported from ComfyUI with "Export (API)".
ComfyUI must be running and ffmpeg must be on PATH. No Python packages are needed.

The voice is cut at pauses, each piece is rendered by ComfyUI, and the pieces are joined under the
untouched original recording, so sync does not drift. Finished pieces are kept in <out>.parts/ and
reused on the next run; delete one file there to re-render just that piece.
"""
import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
from pathlib import Path

FPS = 24
# length node -> (its input name, grid step, grid offset, default w, default h). Sizes are about 9:16.
VIDEO_NODES = {
    "EmptyLTXVLatentVideo": ("length", 8, 1, 512, 896),
    "MiniMaxH3ReferenceToVideo": ("length", 17, 5, 576, 1024),
    "WanVaceToVideo": ("length", 4, 1, 480, 832),
}
OTHER_LENGTHS = {"SystmsPoseLipsyncBrief": "total_frames", "SystmsPoseVoiceLipsync": "total_frames",
                 "LTXVEmptyLatentAudio": "frames_number"}


def ffmpeg(*args):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *map(str, args)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit("ERROR: ffmpeg failed\n" + r.stderr[-1500:])
    return r.stderr


def plan(wav, max_frames, noise):
    """Return [(start_frame, end_frame)], cutting in the middle of pauses where possible."""
    with wave.open(str(wav)) as w:
        total = math.ceil(w.getnframes() / w.getframerate() * FPS)
    log = ffmpeg("-i", wav, "-af", f"silencedetect=noise={noise}dB:d=0.15", "-f", "null", "-")
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", log)]
    pauses = [round((a + b) / 2 * FPS) for a, b in zip(starts, ends)]
    out, pos = [], 0
    while total - pos > max_frames:
        # at least one second per piece; the last usable pause wins
        fit = [p for p in pauses if pos + FPS <= p <= pos + max_frames]
        cut = fit[-1] if fit else pos + max_frames
        out.append((pos, cut))
        pos = cut
    out.append((pos, total))
    return out


class Comfy:
    def __init__(self, url):
        self.url = url.rstrip("/")

    def call(self, path, data=None, headers=None):
        req = urllib.request.Request(self.url + path, data=data, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            sys.exit(f"ERROR: ComfyUI rejected {path}: {e.read().decode(errors='replace')[:1500]}")
        except OSError as e:
            sys.exit(f"ERROR: ComfyUI is not answering at {self.url}: {e}")

    def upload(self, path):
        name = f"shorts_{hashlib.sha256(path.read_bytes()).hexdigest()[:16]}{path.suffix.lower()}"
        b = uuid.uuid4().hex
        body = (f'--{b}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'
                f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n").encode() + path.read_bytes() \
            + f"\r\n--{b}--\r\n".encode()
        r = json.loads(self.call("/upload/image", body, {"Content-Type": f"multipart/form-data; boundary={b}"}))
        return r["name"]

    def render(self, graph, dest):
        body = json.dumps({"prompt": graph}).encode()
        pid = json.loads(self.call("/prompt", body, {"Content-Type": "application/json"}))["prompt_id"]
        while True:
            entry = json.loads(self.call(f"/history/{pid}")).get(pid)
            if entry:
                break
            time.sleep(2)
        if entry.get("status", {}).get("status_str") == "error":
            sys.exit("ERROR: ComfyUI failed\n" + json.dumps(entry["status"].get("messages", []))[-1500:])
        for node in entry["outputs"].values():
            for items in node.values():
                for f in items if isinstance(items, list) else []:
                    if isinstance(f, dict) and str(f.get("filename", "")).endswith((".mp4", ".webm", ".mkv")):
                        q = urllib.parse.urlencode({k: f.get(k, "") for k in ("filename", "subfolder", "type")})
                        tmp = dest.with_suffix(".tmp")
                        tmp.write_bytes(self.call("/view?" + q))
                        tmp.replace(dest)
                        return
        sys.exit("ERROR: ComfyUI finished but returned no video")


def prepare(graph, frames, size, audio, image, index):
    g = json.loads(json.dumps(graph))
    for n in g.values():
        t, i = n["class_type"], n["inputs"]
        if t in VIDEO_NODES:
            i[VIDEO_NODES[t][0]] = frames
        if t in OTHER_LENGTHS:
            i[OTHER_LENGTHS[t]] = frames
        if t in VIDEO_NODES or t == "ImageScale":
            i["width"], i["height"] = size
        if t == "LoadAudio":
            i["audio"] = audio
        if t == "LoadImage":
            i["image"] = image
        if t == "SystmsPoseLipsyncBrief":
            i["audio_offset_sec"] = 0.0
        if t == "SystmsPoseAmbientFace" and isinstance(i.get("seed"), int):
            i["seed"] += index  # otherwise every piece blinks at the same moments
    return g


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--voice", type=Path, required=True)
    ap.add_argument("--avatar", type=Path)
    ap.add_argument("--workflow", type=Path)
    ap.add_argument("--out", type=Path, default=Path("short.mp4"))
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--max-seconds", type=float, default=4.0, help="longest piece (default 4)")
    ap.add_argument("--noise", type=float, default=-35, help="pause threshold in dB (default -35)")
    ap.add_argument("--size", help="WIDTHxHEIGHT per piece; default is about 9:16 for the model used")
    ap.add_argument("--canvas", default="1080x1920", help="final size (default 1080x1920)")
    ap.add_argument("--url", default="http://127.0.0.1:8188")
    a = ap.parse_args()

    if not shutil.which("ffmpeg"):
        sys.exit("ERROR: ffmpeg is not on PATH")
    if not a.voice.is_file():
        sys.exit(f"ERROR: no such file: {a.voice}")
    if not a.plan and not (a.avatar and a.workflow):
        sys.exit("ERROR: --avatar and --workflow are required unless --plan is used")
    parts = a.out.with_name(a.out.name + ".parts")
    parts.mkdir(parents=True, exist_ok=True)
    wav = parts / "voice.wav"
    ffmpeg("-i", a.voice, "-vn", "-ac", "1", "-ar", "48000", wav)

    graph, step, offset, size = None, 1, 0, None
    if a.workflow:
        graph = json.loads(a.workflow.read_text(encoding="utf-8"))
        if "nodes" in graph:
            sys.exit('ERROR: this is the normal workflow file; use "Export (API)" in ComfyUI')
        kind = next((n["class_type"] for n in graph.values() if n["class_type"] in VIDEO_NODES), None)
        if not kind:
            sys.exit("ERROR: no LTX / MiniMax H3 / Wan video node in this workflow")
        _, step, offset, *size = VIDEO_NODES[kind]
    if a.size:
        size = [int(x) for x in a.size.lower().split("x")]
    # largest frame count on the model's grid that fits the limit
    limit = (int(a.max_seconds * FPS + 1) - offset) // step * step + offset
    if limit < 2 * FPS:
        sys.exit("ERROR: --max-seconds is too short (use 2.2 or more)")

    chunks = plan(wav, limit, a.noise)
    print(f"{chunks[-1][1] / FPS:.1f}s of voice -> {len(chunks)} pieces")
    for k, (s, e) in enumerate(chunks):
        print(f"  {k:03d}  {s / FPS:6.2f}s - {e / FPS:6.2f}s")
    if a.plan:
        return

    comfy = Comfy(a.url)
    image = comfy.upload(a.avatar)
    inputs = hashlib.sha256(a.avatar.read_bytes() + a.workflow.read_bytes()).hexdigest()
    cw, ch = (int(x) for x in a.canvas.lower().split("x"))
    clips = []
    for k, (s, e) in enumerate(chunks):
        frames = max(0, math.ceil((e - s - offset) / step)) * step + offset
        piece = parts / f"{k:03d}.wav"
        # pad with silence to the full generated length so the mouth closes at the end
        ffmpeg("-i", wav, "-af", f"atrim=start={s / FPS}:end={e / FPS},asetpts=PTS-STARTPTS,"
               f"apad=whole_dur={frames / FPS}", piece)
        tag = hashlib.sha256(f"{inputs}{size}{frames}".encode() + piece.read_bytes()).hexdigest()[:10]
        clip = parts / f"{k:03d}_{tag}.mp4"
        if clip.exists():
            print(f"[{k + 1}/{len(chunks)}] reuse", flush=True)
        else:
            print(f"[{k + 1}/{len(chunks)}] rendering {frames} frames", flush=True)
            t0 = time.time()
            comfy.render(prepare(graph, frames, size, comfy.upload(piece), image, k), clip)
            print(f"    {time.time() - t0:.0f}s", flush=True)
        clips.append((clip, e - s))

    args, chain = [], ""
    for k, (clip, n) in enumerate(clips):
        args += ["-i", clip]
        chain += (f"[{k}:v]fps={FPS},tpad=stop_mode=clone:stop_duration=1,trim=end_frame={n},"
                  f"setpts=PTS-STARTPTS,scale={cw}:{ch}:force_original_aspect_ratio=increase,"
                  f"crop={cw}:{ch},setsar=1[v{k}];")
    chain += "".join(f"[v{k}]" for k in range(len(clips))) + f"concat=n={len(clips)}:v=1:a=0[v]"
    ffmpeg(*args, "-i", a.voice, "-filter_complex", chain, "-map", "[v]", "-map", f"{len(clips)}:a:0",
           "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", a.out)
    print(f"done: {a.out}")


if __name__ == "__main__":
    main()
