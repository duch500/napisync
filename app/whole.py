"""Part of the engine: doubtful results, looked at once more with everything that is said in the film (heard.py, dense.py).

A job of its own, after the checks. It never touches a good result and the checks themselves stay as they are, so nothing in the
library has to be measured again because of it. Each doubtful file gets one answer; it's asked about again only when its files change,
when you switch `autopilot`, or when dense.WAY is raised, and what was heard is kept for that."""
import json
import logging
import time

from . import db, dense, heard, languages, library, media, results, settings, subs, sync
from .words import say

log = logging.getLogger("subarr.whole")
CLEAR = ("in_sync", *sync.FIXABLE)


def trusted(v):
    return bool(((v or {}).get("deep") or {}).get("trusted"))


class WholeFilm:
    DOUBTFUL = ("review", "out_of_sync", "bad")
    TRIES = 2            # a film the program died over so often is left alone
    REST = 86400         # seconds before a film that couldn't be read, or that you took off the queue, is taken up again
    resting = {}         # (app, file id) -> when it may be tried again

    @staticmethod
    def deep_key(sig):
        """What an answer depends on. Not on the film itself: its size is part of sig."""
        return f"{dense.WAY}:{sig}:{int(bool(settings.get('autopilot')))}"

    @staticmethod
    def polish(r, v):
        """A correction by an older way of looking at the whole film: what was heard then is kept, so it can be looked at once more
        without the film. Only autopilot does that."""
        deep = (v or {}).get("deep") or {}
        old = 3 if (v or {}).get("kind") == "cut" and deep.get("lines", 0) >= dense.FILM else 2        # way 3: the end of a film may have been minutes off
        return r["status"] == "fixed" and bool(deep.get("trusted")) and deep.get("way", 0) < old and not deep.get("each") and bool(settings.get("autopilot"))

    def deep_wanted(self):
        """[(app, file id)] with a doubtful result nobody has looked at this way. The database alone: no disk is touched."""
        langs, out = languages.wanted(), {}
        for r in db.q("SELECT r.app, r.file_id, r.status, r.sig, r.verdict, r.source FROM results r JOIN files f ON f.app=r.app AND f.file_id=r.file_id "
                      f"JOIN items i ON i.app=f.app AND i.item_id=f.item_id WHERE i.enabled=1 AND (r.status IN ({','.join('?' * len(self.DOUBTFUL))}) OR r.status='fixed' AND r.verdict LIKE '%\"deep\"%') "
                      f"AND r.lang IN ({','.join('?' * len(langs))}) AND r.sig IS NOT NULL ORDER BY f.app DESC, i.sort_title, f.season, f.episode",
                      (*self.DOUBTFUL, *langs)):
            v, src = db.jload(r["verdict"], {}) or {}, db.jload(r["source"], {}) or {}
            if r["status"] == "fixed" and not self.polish(r, v):
                continue
            if src.get("kind") in ("sidecar", "embedded") and (v.get("deep") or {}).get("key") != self.deep_key(r["sig"]):
                out[r["app"], r["file_id"]] = 1
        tries = settings.get("_deep_tries") or {}
        return [at for at in out if self.resting.get(at, 0) < time.time() and tries.get("%s:%s" % at, 0) < self.TRIES]

    def see_to_doubtful(self):
        """Once the checks are through, in the working hours."""
        if not settings.get("listen_whole") or self.paused or self.offline or not settings.checks_allowed(settings.local_now()):
            return
        with self.pending_lock:
            if self.lanes["sync"] or self.lanes["light"] or (self.current and self.current[0] in ("deep", "check", "full_scan")):
                return
        for at in self.deep_wanted():
            self.enqueue("deep", *at)

    def _tried(self, app, file_id, more):
        """Written down before the work starts and struck out when it ends in any way the program lives to see."""
        key, known = f"{app}:{file_id}", settings.get("_deep_tries") or {}
        n = known.pop(key, 0)
        settings.set("_deep_tries", {**known, key: n + 1} if more else known)

    def job_deep(self, app, file_id):
        f = db.q1("SELECT * FROM files WHERE app=? AND file_id=?", (app, file_id))
        item = db.q1("SELECT * FROM items WHERE app=? AND item_id=?", (app, f["item_id"])) if f else None
        if not item or not item.get("enabled") or not settings.get("listen_whole"):
            return
        self._tried(app, file_id, True)
        try:
            self.require_library(item)
            self.look_whole(app, file_id, f, item)
        except media.CantRead as e:
            self.require_library(item)
            self.resting[app, file_id] = time.time() + self.REST
            log.warning("couldn't listen to %s %s: %s", app, file_id, e)
            db.log("info", say("Couldn't listen to the whole film"), say("Napisync tries again tomorrow. The reason: {e}", e=e), app, f["item_id"], file_id)
        except library.LibraryOffline:
            raise
        except Exception:
            self.resting[app, file_id] = time.time() + self.REST       # or it would come back every minute
            raise
        finally:
            self._tried(app, file_id, False)

    def voice_of(self, info, original, known):
        """(the audio track to listen to, its language, is that certain) or None. known: the source of a result, which says what it was measured with."""
        if original:
            tracks, _ = self.reference_audio(info["audio"], original, original)
            return (tracks[0]["n"], original, bool(tracks[0]["lang"])) if tracks else None
        return (known["audio_n"], known["audio_lang"], True) if known.get("audio_lang") and known.get("audio_n") is not None else None

    def look_whole(self, app, file_id, f, item):
        from .engine import local_sig
        local, original = settings.map_path(f["path"]), self.original_language(item)
        sig, rows = local_sig(local), results.rows(app, file_id)
        again = [code for code, r in rows.items() if r["sig"] == sig and sig and self.polish(r, db.jload(r["verdict"], {}))]
        todo = [code for code, r in rows.items() if r["status"] in self.DOUBTFUL and r["sig"] == sig and sig] + again
        if not todo:         # the files have changed: the next scan measures them first
            self.resting[app, file_id] = time.time() + 3600
            return
        self.know_nothing()
        self.batch = None
        with languages.using(todo[0]):
            ch, err = self.choose(local, self.dub_info(app, f), original)
        if err:
            raise media.CantRead(err)
        voice = None if self.is_anime(item) else self.voice_of(ch["info"], original, db.jload(rows[todo[0]]["source"], {}) or {})
        if not voice:
            return self.deep_done(app, file_id, todo)
        track, speaks, certain = voice
        duration = ch["info"]["duration"]
        if todo == again and heard.known(app, file_id, local, track, speaks) is None:       # not worth reading a film for
            return self.deep_done(app, file_id, todo)
        self.at(app, f, "listen")
        words = heard.listen(app, file_id, local, track, speaks, duration, self.will_need[1] if self.will_need[0] == local else (), self.on_piece)
        self.at(app, f, "match")
        name = f"{item.get('title', '?')} {f['label'] if app == 'sonarr' else ''}".strip()
        base = None          # the subtitles in the language of the film, their verdict, and where their lines belong
        for code in [speaks] + [c for c in todo if c != speaks]:
            self.checkpoint()
            r = rows.get(code)
            with languages.using(code):
                ch, err = self.choose(local, self.dub_info(app, f), original)
                src = None if err else ch["source"]
                if not src or src["kind"] == "image" or not media.readable_name(src.get("path") or ""):
                    continue
                try:
                    sub = self.load_sub(local, src)
                except (subs.Unsure, OSError, RuntimeError) as e:
                    log.warning("can't use the %s subtitles of %s: %s", code, local, e)
                    continue
                v = self.deep_verdict(sub, code, speaks, words, base, duration, certain) or {}
                if code == speaks and trusted(v):
                    certain = True         # its words are said here: so it's the right track
                    base = self.base_of(sub, v, code)
                if code not in todo or not v or (code in again and not (dense.sure(v) and (v["deep"].get("each") or duration >= dense.LONG))):
                    continue
                was, old_src = db.jload(r["verdict"], {}) or {}, db.jload(r["source"], {}) or {}
                self.asis[code] = sub
                src = {**{k: old_src[k] for k in ("audio_n", "audio_lang", "check_kw", "change", "written") if k in old_src and src.get("path") == old_src.get("path")}, **src}
                src.setdefault("audio_n", track)
                src.setdefault("audio_lang", speaks)
                v.update({k: was[k] for k in ("content", "machine", "mark") if k in was})
                self.deep_result(app, results.file(app, file_id), item, name, local, sig, src, sub, v, was, duration)
                sig = local_sig(local)         # a correction was written: the next language is saved over the files as they are now
        self.deep_done(app, file_id, todo)

    def on_piece(self, done, of):
        self.checkpoint()
        self.on_spot(int(done // 60), int(of // 60))

    @staticmethod
    def base_of(sub, v, code):
        """What the subtitles in the language of the film tell the others: where its lines are by their parts, and how each is off besides."""
        placed = dense.apply(sub, v, parts=True) if v["kind"] in sync.FIXABLE else sub
        base = {"sub": sub, "v": v, "code": code, "starts": sorted((c.start, 1.0) for c in placed.speech_cues()), "far": v["deep"]["far"]}
        if v["deep"].get("each"):
            ways = dict(map(tuple, v["deep"]["each"]))
            pairs = sorted((b.start, b.start - ways[round(a.start, 3)]) for a, b in zip(sub.cues, placed.cues) if round(a.start, 3) in ways)
            base["each"] = [x for x, _ in pairs], [y for _, y in pairs]
        return base

    @staticmethod
    def deep_verdict(sub, code, speaks, words, base, duration, certain):
        from .engine import cfg
        c = cfg()
        limits, cues = (float(c.accept_early), float(c.accept_late)), sub.speech_cues()
        nothing = dense.unmeasurable(cues, words, duration, limits)
        if nothing and (certain or nothing["kind"] == "silent"):
            return nothing
        if code == speaks:
            v = dense.judge(cues, duration, limits, words=words)
            if v:
                v["firm"] = trusted(v)
            return v if certain or trusted(v) else None        # a track without a tag may be a dub: that says nothing about the subtitles
        if base and trusted(base["v"]) and sync.same_times(sub, base["sub"]):
            v = json.loads(json.dumps({**base["v"], "firm": False}))
            v["deep"]["by"] = "same"
            v["detail"] = say("The same times as in the subtitles: {name}, so the same result. {detail}", name=languages.name(base["code"]), detail=v["detail"])
            return v
        found = []
        if base:
            v = dense.judge(cues, duration, limits, starts=base["starts"], far=base["far"])
            if v:
                v = dense.follow(sub, v, *base["each"]) if base.get("each") else v
                v["detail"] = say("Compared with the subtitles: {name}. {detail}", name=languages.name(base["code"]), detail=v["detail"])
                found.append(v)
        if certain and not (found and trusted(found[0])):
            found.append(dense.judge(cues, duration, limits, starts=dense.beginnings(words)))
        return max((v for v in found if v), key=lambda v: v["deep"]["held"], default=None)

    def deep_result(self, app, f, item, name, local, sig, src, sub, v, was, duration):
        """What to do with the answer. Only `autopilot` lets it write without you."""
        code, file_id = languages.primary(), f["file_id"]
        if v["kind"] == "silent":
            self._set(app, file_id, status="na", detail=v["detail"], verdict=json.dumps(v), source=json.dumps(src), last_check=time.time())
            return self.refresh_item(app, f["item_id"])
        if v["kind"] in CLEAR or v["kind"] == "mismatch":
            return self.apply_verdict(app, f, item, name, local, sig, src, sub, v, duration, False)
        # nothing found here either: what was measured before is still true
        self._set(app, file_id, status="review" if f["status"] == "bad" and was.get("kind") != "mismatch" else f["status"],
                  detail=v["detail"], verdict=json.dumps({"kind": "review", "windows": [], **was, "detail": v["detail"], "deep": v["deep"]}), last_check=time.time())
        if settings.get("autopilot") and self.bazarr_on() and not settings.get("dry_run"):
            self.replace(app, file_id, self.in_lang(name, code), "no correction fits the whole film")
        self.refresh_item(app, f["item_id"])

    def deep_done(self, app, file_id, codes):
        """Written last: a correction in one language has changed the signature of all."""
        for code in codes:
            r = results.rows(app, file_id).get(code) or {}
            v = db.jload(r.get("verdict"), None)
            if v or r.get("status") in self.DOUBTFUL:       # without a verdict, too: "no reliable track", say
                v = v or {"kind": "review", "windows": [], "detail": r["detail"]}
                results.put(app, file_id, code, verdict=json.dumps({**v, "deep": {**(v.get("deep") or {}), "way": dense.WAY, "key": self.deep_key(r["sig"])}}))

    # ------------------------------------------------------------- a film that was listened to before
    def known_already(self, app, f, item, local, ch):
        """(verdict, audio track) for new or changed subtitles of a film whose words are known: no clip is cut out, the disk with the
        film sleeps on. None: measure as always."""
        if not settings.get("listen_whole") or self.is_anime(item):
            return None
        voice = self.voice_of(ch["info"], self.original_language(item), {})
        try:
            if not voice or not heard.known(app, f["file_id"], local, *voice[:2]):
                return None
            v = self.weigh_whole(app, f["file_id"], local, item, ch, self.load_sub(local, ch["source"]), ch["target"])
        except (subs.Unsure, OSError, RuntimeError):
            return None         # the usual way says what's wrong with it
        return (v, {"n": voice[0], "lang": voice[1] if voice[2] else "", "kw": {}}) if v else None

    def weigh_whole(self, app, file_id, local, item, ch, sub, target):
        """The verdict on subtitles Bazarr brought, by what was heard in this film before: without touching the disk with the film.
        None: it wasn't listened to, or that doesn't tell."""
        voice = None if self.is_anime(item) else self.voice_of(ch["info"], self.original_language(item), {})
        words = heard.known(app, file_id, local, *voice[:2]) if voice else None
        if not words:
            return None
        base = None
        for code, (ref, gap) in sorted(self.in_sync.items(), key=lambda x: x[0] not in self.strong):
            if code != target:
                base = {"sub": ref, "v": {}, "code": code, "starts": [(c.start - gap, 1.0) for c in ref.speech_cues()], "far": False}
                break
        v = self.deep_verdict(sub, target, voice[1], words, base, ch["info"]["duration"], voice[2])
        return v if v and (v["kind"] in CLEAR or v["kind"] == "mismatch") else None
