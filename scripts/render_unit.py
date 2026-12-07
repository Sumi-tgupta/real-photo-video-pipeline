#!/usr/bin/env python3
"""work/unit{N}/* + audio -> out/unit{N}.mp4 + credits_unit{N}.txt + report_unit{N}.md
Env: FPS(24) QUALITY(1080|720) FORMAT(16:9|9:16) WORKERS(2) LIMIT_SCENES(0=all)"""
import glob, json, os, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests
from PIL import Image

unit = sys.argv[1]
W, B, OUT = Path(f"work/unit{unit}"), Path(f"build/unit{unit}"), Path("out")
FPS = int(os.environ.get("FPS", "24"))
FMT = os.environ.get("FORMAT", "16:9")
Q = os.environ.get("QUALITY", "1080")
WORKERS = int(os.environ.get("WORKERS", "2"))
LIMIT = int(os.environ.get("LIMIT_SCENES", "0") or 0)
long_side, short_side = (1920, 1080) if Q == "1080" else (1280, 720)
RW, RH = (long_side, short_side) if FMT == "16:9" else (short_side, long_side)
for d in ("img", "spec", "clips", "media"):
    (B / d).mkdir(parents=True, exist_ok=True)
OUT.mkdir(exist_ok=True)

tr = json.load(open(W / "transcript.json"))
scenes = tr["scenes"][:LIMIT] if LIMIT else tr["scenes"]
words = json.load(open(W / "words.json"))
ann = json.load(open(W / "annotations.json")) if (W / "annotations.json").exists() else {}
cands = json.load(open(W / "candidates.json")) if (W / "candidates.json").exists() else {}
approved = json.load(open(W / "approved.json")) if (W / "approved.json").exists() else {}
skipped = json.load(open(W / "skip.json")) if (W / "skip.json").exists() else []
audio = tr["audio"]

S = requests.Session()
S.headers["User-Agent"] = "DocVideoPipeline/1.0 (https://github.com/Sumi-tgupta; personal educational video project)"


def fetch(url, dest):
    if url.startswith("file://"):
        shutil.copy(url[7:], dest); return True
    for i in range(6):
        r = S.get(url, timeout=90)
        if r.status_code in (429, 500, 502, 503):
            time.sleep(6 * (i + 1)); continue
        if r.status_code != 200:
            return False
        dest.write_bytes(r.content); return True
    return False


# ---- 1. approved photos download + credits ----
credits, used, failed = [], {}, []
for sid, title in approved.items():
    if not title or sid not in {s["id"] for s in scenes}:
        continue
    c = next((x for x in cands.get(sid, []) if x["title"] == title), None)
    if not c:
        failed.append((sid, title, "title candidates.json mein nahi")); continue
    dest = B / "img" / f"{sid}.jpg"
    try:
        tmp = dest.with_suffix(".raw")
        if not fetch(c["thumb"], tmp):
            raise RuntimeError("download fail")
        Image.open(tmp).convert("RGB").save(dest, quality=92)
        tmp.unlink()
        used[sid] = c
        credits.append(f"{c['title']} | {c['license']} | {c['artist'] or 'Unknown'} | {c['desc_url']}")
        time.sleep(0.5)
    except Exception as e:
        failed.append((sid, title, str(e)))

# ---- 2. frame-exact scene specs ----
bounds = [0]
for sc in scenes:
    bounds.append(max(bounds[-1] + 2, round(sc["end"] * FPS)))
specs = []
for i, sc in enumerate(scenes):
    f0, f1 = bounds[i], bounds[i + 1]
    t0 = f0 / FPS
    c = used.get(sc["id"])
    specs.append(dict(
        id=sc["id"], fps=FPS, frames=f1 - f0, variant=i,
        words=[[w, round(s - t0, 3), round(e - t0, 3)] for w, s, e in words.get(sc["id"], [])],
        image=str((B / "img" / f"{sc['id']}.jpg").resolve()) if c else None,
        credit=(f"Photo: {(c['artist'] or 'Unknown')[:40]} · {c['license']} · Wikimedia Commons" if c else None)))


def nframes(p):
    try:
        return int(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                            "stream=nb_frames", "-of", "csv=p=0", str(p)]).decode().strip())
    except Exception:
        return -1


def render(spec):
    clip = B / "clips" / f"{spec['id']}.mp4"
    if clip.exists() and nframes(clip) == spec["frames"]:
        return spec["id"], "cached"
    for attempt in (1, 2):
        sp = B / "spec" / f"{spec['id']}.json"
        sp.write_text(json.dumps(spec, ensure_ascii=False))
        md = B / "media" / spec["id"]
        env = dict(os.environ, SCENE_SPEC=str(sp.resolve()))
        r = subprocess.run(["manim", "render", "scripts/video.py", "UnitScene", "-r", f"{RW},{RH}", "--fps", str(FPS),
                            "--media_dir", str(md), "-o", spec["id"], "--disable_caching", "-v", "WARNING",
                            "--progress_bar", "none"], env=env, capture_output=True, text=True)
        out = glob.glob(str(md / "videos" / "video" / "*" / f"{spec['id']}.mp4"))
        if r.returncode == 0 and out and nframes(out[0]) == spec["frames"]:
            shutil.move(out[0], clip); shutil.rmtree(md, ignore_errors=True)
            return spec["id"], "ok" if attempt == 1 else "ok-fallback"
        print(f"[{spec['id']}] attempt {attempt} fail:\n{r.stderr[-800:]}", flush=True)
        if spec["image"]:  # photo scene toot gaya -> kinetic fallback
            spec = dict(spec, image=None, credit=None)
            failed.append((spec["id"], "-", "render fail -> kinetic fallback"))
    raise SystemExit(f"scene {spec['id']} render fail")


t0 = time.time()
with ThreadPoolExecutor(WORKERS) as ex:
    for n, (sid, st) in enumerate(ex.map(render, specs), 1):
        print(f"[{n}/{len(specs)}] {sid} {st}  ({time.time() - t0:.0f}s)", flush=True)

# ---- 3. concat + mux ----
lst = B / "concat.txt"
lst.write_text("".join(f"file '{(B / 'clips' / (s['id'] + '.mp4')).resolve()}'\n" for s in specs))
silent = B / "silent.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(silent)], check=True)
final = OUT / f"unit{unit}.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(silent), "-i", audio, "-map", "0:v", "-map", "1:a",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-shortest", str(final)], check=True)
(OUT / f"credits_unit{unit}.txt").write_text("\n".join(sorted(set(credits))) + ("\n" if credits else ""))

# ---- 4. report ----
ids = [s["id"] for s in scenes]
annotated = [i for i in ids if ann.get(i, {}).get("queries")]
kinetic = [s["id"] for s in specs if not s["image"]]
not_found = [i for i in annotated if i not in used]
rep = [f"# Unit {unit} report", "",
       "| item | count |", "|---|---|",
       f"| scenes total | {len(ids)} |",
       f"| scenes jinke liye photo dhundi (annotated) | {len(annotated)} |",
       f"| photos mili aur lagi | {len(used)} |",
       f"| photos skip (skip list, galat match) | {len(skipped)} |",
       f"| annotated par photo nahi mili -> fallback | {len(not_found)} |",
       f"| kinetic-text fallback scenes (total) | {len(kinetic)} |", "",
       f"Abstract scenes (photo nahi dhundi): {len(kinetic) - len(not_found)}",
       f"Fallback after search: {', '.join(not_found) or '-'}",
       f"Download/render failures: {failed or '-'}"]
(OUT / f"report_unit{unit}.md").write_text("\n".join(rep) + "\n")
shutil.copy(OUT / f"report_unit{unit}.md", W / "report.md")
print("\n".join(rep))
