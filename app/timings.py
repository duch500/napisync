"""Prints the timings of one title as JSON, to turn a real file into a test. No words, no sound, no file names.

    docker exec napisync python -m app.timings "Title" > title.json

For every file: when somebody speaks in the original audio, when each subtitle line starts and ends and how many characters it
has, and the last results. Reads the whole film once, so it takes a few minutes. Changes nothing.
"""
import json
import sys

from . import asr, db, i18n, languages, media, results, settings, subs
from .engine import engine

CHUNK = 300     # seconds of audio at a time


def speech(path, track, duration):
    out, t = [], 0.0
    while t < duration:
        samples = media.audio(path, track, t, min(CHUNK, duration - t))
        if samples.size:
            out += [[round(t + a, 2), round(t + b, 2)] for a, b in asr.backend.vad(samples)]
        t += CHUNK
        print(f"  {min(t, duration) / duration:.0%}", file=sys.stderr, flush=True)
    return out


def one(f, item):
    path = settings.map_path(f["path"])
    info = media.probe(path)
    if not info:
        raise RuntimeError(i18n.t("the video file can't be read"))
    original = engine.original_language(item)
    out = {"duration": info["duration"], "original": original, "audio": [a["lang"] for a in info["audio"]], "subtitles": {}}
    track = None
    for code in languages.wanted():
        with languages.using(code):
            ch, err = engine.choose(path, original=original)
        if err or not ch["source"]:
            continue
        track = track or next(iter(ch["audio"]), None)
        src = ch["source"]
        if src["kind"] == "image":
            cues = [[round(a, 2), round(b, 2), 0] for a, b in media.picture_timings(path, src["n"])]
        else:
            try:
                sub = engine.load_sub(path, src)
            except subs.Unsure:
                continue
            cues = [[round(c.start, 2), round(c.end, 2), len(c.plain)] for c in sub.speech_cues()]
        r = results.rows(f["app"], f["file_id"]).get(code, {})
        v = db.jload(r.get("verdict"), {}) or {}
        keep = ("t", "status", "mode", "offset", "n", "pairs", "spread")
        out["subtitles"][code] = {
            "kind": src["kind"], "cues": cues, "status": r.get("status"),
            "windows": [{k: w[k] for k in keep if k in w} for w in v.get("windows") or []]}
    if track:
        out["reference"] = track["lang"]
        out["speech"] = speech(path, track["n"], info["duration"])
    return out


def main(title):
    items = [i for i in db.q("SELECT * FROM items") if title.lower() == (i["title"] or "").lower()]
    if not items:
        raise SystemExit(i18n.t("There is no title “{title}” in Napisync. Type it exactly as on the list.", title=title))
    out = []
    for item in items:
        for f in db.q("SELECT * FROM files WHERE app=? AND item_id=? ORDER BY season, episode", (item["app"], item["item_id"])):
            print(f"{item['title']} {f['label'] if item['app'] == 'sonarr' else ''}", file=sys.stderr, flush=True)
            out.append({"label": f["label"], **one(f, item)})
    json.dump(out, sys.stdout)
    print()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(i18n.t("Usage: python -m app.timings \"Title\""))
    main(sys.argv[1])
