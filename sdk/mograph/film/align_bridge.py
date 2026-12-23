"""FLM-03: Bridge mograph.align ({"w","t","end"}) -> film timing.json ({"text","start"}) + draft subs + film voice."""
from __future__ import annotations

import json
import sys
import wave
from pathlib import Path


def words_to_timing(raw_words: list[dict]) -> dict:
    """Convert mograph.align word entries ({"w","t","end"}) to film/timing.py format ({"text","start","end"})."""
    out = []
    for item in raw_words:
        text = str(item.get("text", item.get("w", ""))).strip()
        if not text:
            continue
        start = round(float(item.get("start", item.get("t", 0.0))), 3)
        end = round(float(item.get("end", start + 0.15)), 3)
        out.append({"text": text, "start": start, "end": max(start, end)})
    return {"words": out}


def words_to_draft_subs(raw_words: list[dict], max_words: int = 6, max_dur: float = 3.5) -> list[dict]:
    """Group aligned words into readable draft subtitle entries {"t0","t1","text"} (film.json schema)."""
    norm = words_to_timing(raw_words)["words"]
    subs: list[dict] = []
    cur: list[dict] = []
    for w in norm:
        if cur and (
            len(cur) >= max_words
            or (w["end"] - cur[0]["start"]) > max_dur
            or (w["start"] - cur[-1]["end"]) > 0.75
        ):
            subs.append({
                "text": " ".join(x["text"] for x in cur),
                "t0": round(cur[0]["start"], 3),
                "t1": round(cur[-1]["end"], 3),
            })
            cur = []
        cur.append(w)
    if cur:
        subs.append({
            "text": " ".join(x["text"] for x in cur),
            "t0": round(cur[0]["start"], 3),
            "t1": round(cur[-1]["end"], 3),
        })
    return subs


def _find_narration_audio(project: Path, film: dict, explicit: str | None = None) -> Path | None:
    if explicit:
        p = Path(explicit)
        return p if p.is_absolute() else (project / p)
    meta_nar = film.get("meta", {}).get("narration")
    if meta_nar:
        p = project / meta_nar
        if p.is_file():
            return p
    for cand in ("assets/narration.mp3", "assets/narration.wav", "assets/narration.m4a"):
        p = project / cand
        if p.is_file():
            return p
    return None


def align_project(
    project: Path,
    audio_path: str | None = None,
    script_path: str | None = None,
    language: str = "fa",
    model_size: str = "small",
    apply_subs: bool = False,
) -> dict:
    """Run mograph.align on project narration and write timing.json + build/draft_subs.json."""
    from .. import align as mo_align

    project = Path(project).resolve()
    fp = project / "film.json"
    film = json.loads(fp.read_text(encoding="utf-8")) if fp.is_file() else {}
    audio = _find_narration_audio(project, film, audio_path)
    if audio is None or not audio.is_file():
        raise FileNotFoundError(
            f"no narration audio found in {project}; add assets/narration.mp3 or run: python3 -m mograph.film voice {project}"
        )

    words = mo_align.transcribe_words(str(audio), language=language, model_size=model_size)
    script = Path(script_path) if script_path else (project / "narration.txt")
    if script.is_file():
        words = mo_align.snap_to_script(words, script.read_text(encoding="utf-8"))

    timing_doc = words_to_timing(words)
    draft_subs = words_to_draft_subs(words)

    timing_path = project / "timing.json"
    timing_path.write_text(json.dumps(timing_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    build_dir = project / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    subs_path = build_dir / "draft_subs.json"
    subs_path.write_text(json.dumps(draft_subs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if apply_subs and fp.is_file():
        film["subs"] = draft_subs
        fp.write_text(json.dumps(film, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {"timing": timing_path, "draft_subs": subs_path, "word_count": len(timing_doc["words"]), "sub_count": len(draft_subs)}


def synthesize_voice(text: str, out_path: Path, provider: str = "local", voice: str = "amir", lang: str = "fa") -> str:
    """Synthesize narration WAV via mograph.voice (local Piper/VITS or draft fallback)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        from .. import voice as mo_voice
        if provider == "local" and hasattr(mo_voice, "_synth_local"):
            pcm, _ = mo_voice._synth_local(text, {"provider": "local", "voice": voice, "lang": lang})
            mo_voice._write_wav(str(out_path), pcm)
            return str(out_path)
        if hasattr(mo_voice, "_synth_draft"):
            pcm, _ = mo_voice._synth_draft(text, {"provider": "draft", "lang": lang})
            mo_voice._write_wav(str(out_path), pcm)
            return str(out_path)
    except Exception as exc:
        print(f"[VE] WARNING: speech synthesis failed ({exc})", file=sys.stderr)
    print("[VE] WARNING: no speech engine available - writing SILENT placeholder narration", file=sys.stderr)
    # Deterministic silent/speech-duration WAV fallback when neither Piper nor numpy draft is available
    sr = 22050
    dur = max(1.0, len(text.split()) * 0.42)
    n_samples = int(sr * dur)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * n_samples)
    return str(out_path)


def voice_project(project: Path, provider: str = "local", voice: str = "amir", lang: str = "fa") -> Path:
    """Synthesize narration audio from narration.txt or film.json subs when narration audio is absent."""
    project = Path(project).resolve()
    fp = project / "film.json"
    film = json.loads(fp.read_text(encoding="utf-8")) if fp.is_file() else {}
    nar_txt = project / "narration.txt"
    if nar_txt.is_file():
        text = nar_txt.read_text(encoding="utf-8").strip()
    else:
        text = " ".join(str(s.get("text", "")).strip() for s in film.get("subs", []) if s.get("text"))
    if not text:
        raise ValueError(f"no narration text found in {project / 'narration.txt'} or film.json subs")
    out_wav = project / "assets" / "narration.wav"
    synthesize_voice(text, out_wav, provider=provider, voice=voice, lang=lang)
    if fp.is_file() and not film.get("meta", {}).get("narration"):
        film.setdefault("meta", {})["narration"] = "assets/narration.wav"
        fp.write_text(json.dumps(film, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out_wav
