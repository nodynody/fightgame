#!/usr/bin/env python3
"""ComfyUI + SYSTMS-Pose lipsync setup helper (standard library only).

  python setup.py check    --comfy DIR             show GPU, disk, python, what is missing
  python setup.py nodes    --comfy DIR             clone node packs, install missing pip deps
  python setup.py models   --comfy DIR --set pose  download models (pose | ltx | h3 | wan | all); add --dry-run for sizes
  python setup.py workflow --comfy DIR             copy the ready-made workflows into ComfyUI
  python setup.py verify   [--url URL] [--only ltx] ask a RUNNING ComfyUI whether everything is loadable

DIR is the folder that contains custom_nodes/ and models/.
Every step skips what already exists, so it is safe to run again.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
HF = os.environ.get("HF_ENDPOINT", "https://huggingface.co").rstrip("/")

# Commits these workflows were checked against. Use --latest to track main.
NODES = {
    "ComfyUI-Sapiens2": ("https://github.com/kijai/ComfyUI-Sapiens2.git",
                         "5090003002b66cab52565cdac765d0a9e1ef69c2"),
    "ComfyUI-SYSTMS-Pose": ("https://github.com/systms-ai/ComfyUI-SYSTMS-Pose.git",
                            "f64d711c6e66c99f6f00d77d4e771ea041e39577"),
}

# import name -> pip package
PIP = {"numpy": "numpy", "PIL": "pillow", "cv2": "opencv-python",
       "onnxruntime": "onnxruntime", "huggingface_hub": "huggingface-hub"}

WAN = "Comfy-Org/Wan_2.2_ComfyUI_Repackaged"
WAN21 = "Comfy-Org/Wan_2.1_ComfyUI_repackaged"
LTX = "Lightricks/LTX-2.5"
H3 = "Comfy-Org/MiniMax-H3"
H3FUN = "alibaba-pai/MiniMax-H3-Fun-Controlnet-Union"
# (models subfolder, file name, repos to look in). The path inside the repo is looked up live.
MODELS = {
    "pose": [("sapiens2", "sapiens2_1b_pose.safetensors", ["facebook/sapiens2-pose-1b"])],
    "wan": [
        ("diffusion_models", "wan2.2_fun_vace_high_noise_14B_fp8_scaled.safetensors", [WAN]),
        ("diffusion_models", "wan2.2_fun_vace_low_noise_14B_fp8_scaled.safetensors", [WAN]),
        ("loras", "wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors", [WAN]),
        ("loras", "wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors", [WAN]),
        ("text_encoders", "umt5_xxl_fp8_e4m3fn_scaled.safetensors", [WAN, WAN21]),
        ("vae", "wan_2.1_vae.safetensors", [WAN, WAN21]),
    ],
    "ltx": [
        ("diffusion_models", "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors", [LTX]),
        ("loras", "ltx-2.3-22b-ic-lora-union-control-ref0.5.safetensors",
         ["Lightricks/LTX-2.3-22b-IC-LoRA-Union-Control", LTX]),
        ("text_encoders", "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
         [LTX, "Comfy-Org/gemma-4"]),
        ("vae", "ltx-2.5-video-vae-bf16.safetensors", [LTX]),
        ("vae", "ltx-2.5-audio-vae-bf16.safetensors", [LTX]),
    ],
    "h3": [
        ("diffusion_models", "minimax_h3_ref2va_pruned_int8_convrot.safetensors", [H3]),
        ("model_patches", "minimax_h3_fun_controlnet_union_pruned_int8_convrot.safetensors", [H3, H3FUN]),
        ("loras", "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors", [H3, H3FUN]),
        ("text_encoders", "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", [H3]),
        ("vae", "minimax_h3_video_vae_int8_convrot.safetensors", [H3]),
        ("vae", "minimax_h3_audio_vae_fp32.safetensors", [H3]),
    ],
}


def gb(n):
    return f"{n / 1e9:.2f} GB"


def comfy_dir(value):
    p = Path(value).expanduser().resolve()
    for c in (p, p / "ComfyUI"):
        if (c / "custom_nodes").is_dir() and (c / "models").is_dir():
            return c
    sys.exit(f"ERROR: {p} has no custom_nodes/ and models/ - not a ComfyUI folder")


def comfy_python(root, override):
    if override:
        p = Path(override).expanduser()
        if not p.is_file():
            sys.exit(f"ERROR: no python at {p}")
        return str(p)
    for base in (root, root.parent):
        for rel in ("python_embeded/python.exe", ".venv/Scripts/python.exe", "venv/Scripts/python.exe",
                    ".venv/bin/python", "venv/bin/python"):
            if (base / rel).is_file():
                return str(base / rel)
    return None


def missing_modules(py):
    code = "import importlib.util as u,sys;print(' '.join(m for m in sys.argv[1:] if u.find_spec(m) is None))"
    out = subprocess.run([py, "-c", code, *PIP], capture_output=True, text=True)
    if out.returncode:
        sys.exit(f"ERROR: {py} failed: {out.stderr.strip()}")
    return out.stdout.split()


def find_model(root, folder, name):
    return next((p for p in (root / "models" / folder).rglob(name) if p.is_file()), None)


def cmd_check(a):
    root = comfy_dir(a.comfy)
    print(f"ComfyUI : {root}")
    print(f"disk    : {gb(shutil.disk_usage(root).free)} free")
    if shutil.which("nvidia-smi"):
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
                            "--format=csv,noheader"], capture_output=True, text=True)
        print(f"GPU     : {(r.stdout or r.stderr).strip()}")
    else:
        print("GPU     : nvidia-smi not found (no NVIDIA GPU, or driver missing)")
    print(f"git     : {shutil.which('git') or 'MISSING'}")
    py = comfy_python(root, a.python)
    print(f"python  : {py or 'NOT FOUND - pass --python'}")
    if py:
        print(f"pip     : missing {missing_modules(py) or 'nothing'}")
    for name in NODES:
        print(f"node    : {'ok     ' if (root / 'custom_nodes' / name).is_dir() else 'MISSING'} {name}")
    for key, items in MODELS.items():
        for folder, name, _ in items:
            print(f"{key:<8}: {'ok     ' if find_model(root, folder, name) else 'MISSING'} {folder}/{name}")


def cmd_nodes(a):
    root = comfy_dir(a.comfy)
    py = comfy_python(root, a.python)
    if not py:
        sys.exit("ERROR: could not find ComfyUI's own python; pass --python")
    if not shutil.which("git"):
        sys.exit("ERROR: git is not installed")
    for name, (url, commit) in NODES.items():
        dest = root / "custom_nodes" / name
        if dest.exists():
            print(f"skip {name} (exists, left as is)")
            continue
        subprocess.run(["git", "clone", url, str(dest)], check=True)
        if not a.latest:
            subprocess.run(["git", "-C", str(dest), "checkout", "-q", commit], check=True)
        print(f"installed {name}")
    # Install only what is absent: never replaces onnxruntime-gpu or an existing opencv.
    need = [PIP[m] for m in missing_modules(py)]
    if need:
        subprocess.run([py, "-m", "pip", "install", *need], check=True)
    print("Done. Restart ComfyUI.")


def hf_open(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    token = os.environ.get("HF_TOKEN")
    if token:
        # unredirected: the token must not follow the redirect to the CDN host
        req.add_unredirected_header("Authorization", f"Bearer {token}")
    return urllib.request.urlopen(req, timeout=60)


def locate(name, repos):
    """Return (repo, path, size, sha256) for a file name, searching the repos in order."""
    errors = []
    for repo in repos:
        url = f"{HF}/api/models/{repo}/tree/main?recursive=true"
        try:
            while url:
                with hf_open(url) as r:
                    entries, link = json.load(r), r.headers.get("Link", "")
                for e in entries:
                    if e["type"] == "file" and e["path"].rsplit("/", 1)[-1] == name:
                        return repo, e["path"], e["size"], (e.get("lfs") or {}).get("oid")
                url = link.split("<", 1)[1].split(">", 1)[0] if 'rel="next"' in link else None
            errors.append(f"{repo}: no such file")
        except (urllib.error.URLError, OSError) as e:
            errors.append(f"{repo}: {e}")
    sys.exit(f"ERROR: cannot locate {name}\n  " + "\n  ".join(errors))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 22):
            h.update(chunk)
    return h.hexdigest()


def download(repo, path, size, digest, dest):
    part = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        part.unlink()
        have = 0
    if have < size:
        url = f"{HF}/{repo}/resolve/main/{urllib.parse.quote(path)}"
        try:
            r = hf_open(url, {"Range": f"bytes={have}-"} if have else {})
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                sys.exit(f"ERROR {e.code}: accept the licence at {HF}/{repo} and set HF_TOKEN, then rerun")
            raise
        with r:
            if have and r.status != 206:
                have = 0
            shown = -1
            with open(part, "ab" if have else "wb") as f:
                while chunk := r.read(1 << 22):
                    f.write(chunk)
                    have += len(chunk)
                    pct = have * 100 // size
                    if pct // 5 != shown:
                        shown = pct // 5
                        print(f"  {dest.name}: {pct}% of {gb(size)}", flush=True)
    if part.stat().st_size != size:
        sys.exit(f"ERROR: {dest.name} incomplete; rerun to resume")
    if digest and sha256(part) != digest:
        part.unlink()
        sys.exit(f"ERROR: {dest.name} failed its checksum and was removed; rerun")
    part.replace(dest)


def cmd_models(a):
    root = comfy_dir(a.comfy)
    todo, failed = [], []
    for key in ("pose", "ltx", "h3", "wan") if a.set == "all" else (a.set,):
        for folder, name, repos in MODELS[key]:
            if find_model(root, folder, name):
                print(f"skip {name} (exists)")
                continue
            try:
                repo, path, size, digest = locate(name, repos)
            except SystemExit as e:
                failed.append(str(e))
                continue
            print(f"get  {gb(size):>10}  {repo}/{path}")
            todo.append((repo, path, size, digest, root / "models" / folder / name))
    total = sum(t[2] for t in todo)
    free = shutil.disk_usage(root / "models").free
    print(f"total {gb(total)}, free {gb(free)}", flush=True)
    if not a.dry_run and todo:
        if total + 5e9 > free:
            sys.exit("ERROR: not enough disk space")
        # One blocked or broken file must not stop the rest; rerun to retry only what is missing.
        for t in todo:
            try:
                download(*t)
                print(f"ok   {t[4].name}", flush=True)
            except SystemExit as e:
                failed.append(f"{t[4].name}: {e}")
            except (urllib.error.URLError, OSError) as e:
                failed.append(f"{t[4].name}: {e} (rerun to resume)")
    if failed:
        sys.exit("NOT DONE:\n" + "\n".join(failed))


def cmd_workflow(a):
    dest = comfy_dir(a.comfy) / "user" / "default" / "workflows"
    dest.mkdir(parents=True, exist_ok=True)
    for f in sorted((HERE / "workflows").glob("*.json")):
        if (dest / f.name).exists():
            print(f"skip {f.name} (exists, may contain your edits)")
        else:
            shutil.copy2(f, dest / f.name)
            print(f"copied {dest / f.name}")


def cmd_verify(a):
    try:
        with urllib.request.urlopen(f"{a.url.rstrip('/')}/object_info", timeout=60) as r:
            info = json.load(r)
    except OSError as e:
        sys.exit(f"ERROR: ComfyUI is not answering at {a.url}: {e}")
    options = set()
    for node in info.values():
        for group in node.get("input", {}).values():
            for spec in group.values():
                if not isinstance(spec, list) or not spec:
                    continue
                combo = spec[0] if isinstance(spec[0], list) else (
                    spec[1].get("options", []) if len(spec) > 1 and isinstance(spec[1], dict) else [])
                options.update(str(o).replace("\\", "/").rsplit("/", 1)[-1] for o in combo or [])
    bad = False
    flows = [f for f in sorted((HERE / "workflows").glob("*.json")) if a.only in f.name]
    if not flows:
        sys.exit(f"ERROR: no workflow name contains {a.only!r}")
    for f in flows:
        nodes = json.loads(f.read_text(encoding="utf-8"))["nodes"]
        types = {n["type"] for n in nodes} - {"MarkdownNote"}
        files = {v for n in nodes for v in n.get("widgets_values") or []
                 if isinstance(v, str) and v.endswith((".safetensors", ".gguf"))}
        problems = [f"node type not loaded: {t}" for t in sorted(types - info.keys())]
        problems += [f"model not visible: {m}" for m in sorted(files - options)]
        print(f"{'FAIL' if problems else 'OK  '} {f.name}")
        for p in problems:
            print(f"     {p}")
        bad = bad or bool(problems)
    sys.exit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("check", cmd_check), ("nodes", cmd_nodes), ("models", cmd_models),
                     ("workflow", cmd_workflow), ("verify", cmd_verify)):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        if name == "verify":
            p.add_argument("--url", default="http://127.0.0.1:8188")
            p.add_argument("--only", default="", help="check only workflows whose name contains this")
            continue
        p.add_argument("--comfy", required=True)
        if name in ("check", "nodes"):
            p.add_argument("--python", help="python that runs ComfyUI")
        if name == "nodes":
            p.add_argument("--latest", action="store_true")
        if name == "models":
            p.add_argument("--set", choices=[*MODELS, "all"], required=True)
            p.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
