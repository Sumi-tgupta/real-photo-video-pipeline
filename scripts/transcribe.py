#!/usr/bin/env python3
"""audio/Unit{N}_*.mp3 -> work/unit{N}/{transcript.json, words.json, scenes_draft.txt}
Scenes = lagataar segments ka group (~12-26s). Scene boundaries continuous hain, to total = audio length."""
import glob, json, os, re, subprocess, sys
from pathlib import Path
from faster_whisper import WhisperModel

unit = sys.argv[1]
cands = sorted(glob.glob(f"audio/[Uu]nit{unit}[_.-]*.mp3") + glob.glob(f"audio/[Uu]nit{unit}.mp3"))
if not cands:
    sys.exit(f"audio/Unit{unit}_*.mp3 repo mein nahi mila - pehle audio/ folder mein upload karo")
audio = cands[0]
size = os.environ.get("WHISPER_MODEL", "medium")
lang = os.environ.get("WHISPER_LANG", "hi")
lang = None if lang == "auto" else lang
out = Path(f"work/unit{unit}"); out.mkdir(parents=True, exist_ok=True)

dur = float(subprocess.check_output(
    ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", audio]).decode())
print(f"unit {unit}: {audio} ({dur:.0f}s) model={size} lang={lang}", flush=True)

model = WhisperModel(size, device="cpu", compute_type="int8")
prompt = ("Yeh ek Hinglish explainer video ki narration hai. Hindi aur English mix hai, "
          "technical words Roman letters mein likho.")
segs, info = model.transcribe(audio, language=lang, initial_prompt=prompt, word_timestamps=True,
                              vad_filter=True, beam_size=5, condition_on_previous_text=False)

MIN, MAX = 12.0, 26.0
scenes, cur = [], []


def flush():
    global cur
    if not cur:
        return
    words = [[w.word.strip(), round(w.start, 2), round(w.end, 2)]
             for s in cur for w in (s.words or []) if w.word.strip()]
    scenes.append({"start": cur[0].start, "end": cur[-1].end,
                   "text": " ".join(s.text.strip() for s in cur), "words": words})
    cur = []


for s in segs:
    cur.append(s)
    ends = re.search(r"[.!?।]\s*$", s.text.strip())
    d = s.end - cur[0].start
    if (d >= MIN and ends) or d >= MAX:
        flush()
    print(f"\r{s.end:7.0f}s / {dur:.0f}s", end="", flush=True)
flush()
print()

if len(scenes) > 1 and scenes[-1]["end"] - scenes[-1]["start"] < 4:  # chhota tukda pichle mein mila do
    last = scenes.pop()
    scenes[-1]["end"] = last["end"]; scenes[-1]["text"] += " " + last["text"]
    scenes[-1]["words"] += last["words"]
# continuous timeline
scenes[0]["start"] = 0.0
for a, b in zip(scenes, scenes[1:]):
    a["end"] = b["start"]
scenes[-1]["end"] = dur
words = {}
for i, sc in enumerate(scenes, 1):
    sc["id"] = f"u{unit}_s{i:03d}"
    sc["start"], sc["end"] = round(sc["start"], 2), round(sc["end"], 2)
    words[sc["id"]] = sc.pop("words")

json.dump({"unit": unit, "audio": audio, "duration": dur, "language": info.language,
           "scenes": scenes}, open(out / "transcript.json", "w"), ensure_ascii=False, indent=1)
json.dump(words, open(out / "words.json", "w"), ensure_ascii=False)


def mmss(t):
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


with open(out / "scenes_draft.txt", "w") as f:
    for sc in scenes:
        f.write(f"{sc['id']} [{mmss(sc['start'])}-{mmss(sc['end'])}] {sc['text']}\n")
print(f"{len(scenes)} scenes, detected language: {info.language}")
