"""A made-up Bazarr that behaves like 1.6: it answers at once and does the work later, in its own queue.

Endpoints and field names as in Bazarr 1.6.2 (bazarr/api/..., bazarr/app/jobs_queue.py).
"""
import json
import os
import threading
import time

from app import bazarr


class Answer:
    def __init__(self, data=None, status=200, text=None):
        self.status_code = status
        self.text = text if text is not None else "" if data is None else json.dumps(data)
        self.content = self.text.encode()

    def json(self):
        return json.loads(self.text)


class FakeBazarr:
    def __init__(self, delay=.4):
        self.delay, self.calls, self.jobs, self.offers, self.history, self.subtitles = delay, [], [], [], [], []
        self.write = lambda what: None       # what a finished job does to the library
        self.forgets, self.down = False, False
        self.providers = []         # [{name, status, retry}], as the page Providers in Bazarr lists them
        self.settings = Answer(status=404)       # GET system/settings: see settings_of()
        self.lock = threading.Lock()

    def install(self):
        bazarr.net.request = self.request
        bazarr.POLL = .05
        return self

    def changes(self):
        return [(m, p) for m, p, _ in self.calls if m != "GET"]

    def add(self, name, what):
        with self.lock:
            if any(j["what"] == what and j["status"] in ("pending", "running") for j in self.jobs):
                return          # like Bazarr: the same job twice is dropped, without a word
            job = {"job_id": len(self.jobs) + 1, "job_name": name, "status": "pending", "progress_message": "", "what": what}
            self.jobs.append(job)
        threading.Thread(target=self._run, args=(job, what), daemon=True).start()

    def _run(self, job, what):
        time.sleep(self.delay / 2)
        with self.lock:
            if job["status"] != "pending":
                return
            job["status"] = "running"
        time.sleep(self.delay / 2)
        try:
            message = self.write(what)
            job.update(status="completed", **({"progress_message": message} if isinstance(message, str) else {}))
        except Exception as e:  # noqa: BLE001
            job.update(status="failed", progress_message=str(e))

    @staticmethod
    def gemini_fails(path, key, code=503, says="Service Unavailable"):
        """A write() like Bazarr's Gemini translator on a bad day: it empties the file first, removes it when nothing came,
        and its message has the whole address in it, key and all."""
        def write(_what):
            open(path, "w").close()
            time.sleep(.05)
            os.remove(path)
            raise RuntimeError(f"Gemini translation failed: {code} Server Error: {says} for url: https://generativelanguage.googleapis.com"
                               f"/v1beta/models/gemini-flash:generateContent?key={key}")
        return write

    def idle(self):
        while any(j["status"] in ("pending", "running") for j in self.jobs):
            time.sleep(.02)

    def request(self, method, url, params=None, data=None, **_kw):
        path = url.split("/api/", 1)[1]
        self.calls.append((method, path, data or params))
        if self.down:
            raise bazarr.httpx.ConnectError("down")
        what = (method, path)
        if what == ("GET", "system/jobs"):
            return Answer({"data": [dict(j) for j in self.jobs if j["status"] != "deleted" and not (self.forgets and j["status"] == "completed")]})
        if what == ("DELETE", "system/jobs"):
            job = next(j for j in self.jobs if j["job_id"] == int((params or data)["id"]))
            with self.lock:
                if job["status"] != "pending":
                    return Answer("Job ID not provided", 400)
                job["status"] = "deleted"
            return Answer(status=204)
        if what == ("GET", "providers"):
            return Answer({"data": self.providers})
        if what == ("GET", "system/settings"):
            if isinstance(self.settings, Exception):
                raise self.settings
            return self.settings
        if what == ("GET", "providers/movies"):
            return Answer({"data": self.offers})
        if what == ("POST", "providers/movies"):
            self.add("Manually downloading Subtitles", data)
            return Answer(status=204)
        if what == ("PATCH", "subtitles"):
            self.add(f"Translating from EN to {data['language'].upper()} using Google Translate", data)
            return Answer(status=204)
        if what == ("GET", "movies/history"):
            return Answer({"data": self.history})
        if what == ("POST", "movies/blacklist"):
            os.remove(data["subtitles_path"])
            self.add("Downloading missing subtitles for Film", data)
            return Answer(status=200, data="")
        if what == ("GET", "movies"):
            return Answer({"data": [{"radarrId": 1, "profileId": 1, "subtitles": self.subtitles}]})
        if what == ("GET", "system/status"):
            return Answer({"data": {"bazarr_version": "1.6.2"}})
        return Answer(status=204)


SECRETS = ("made-up-bazarr-key", "made-up-gemini-key", "made-up-lingarr-token", "made-up-password", "made-up-sonarr-key")


def settings_of(**translator):
    """What Bazarr 1.6.2 answers about its settings (get_settings() in bazarr/app/config.py): every secret it has, in plain text."""
    return {"general": {"port": 6767, "enabled_providers": ["napisy24"]}, "auth": {"apikey": SECRETS[0], "type": "form", "username": "me", "password": SECRETS[3]},
            "sonarr": {"ip": "sonarr", "apikey": SECRETS[4]}, "napisy24": {"username": "me", "password": SECRETS[3]},
            "translator": {"default_score": 50, "gemini_keys": [], "gemini_model": "gemini-2.0-flash", "gemini_batch_size": 300, "translator_info": True,
                           "translator_type": "google_translate", "lingarr_url": "http://lingarr:9876", "lingarr_token": SECRETS[2], **translator},
            "notifications": {"providers": [{"name": "Discord", "enabled": True, "url": f"discord://{SECRETS[3]}"}]}}


def offer(subtitle, score=90, language="pl", provider="napisy24", release="Film.1080p"):
    return {"provider": provider, "subtitle": subtitle, "score": score, "language": language, "forced": "False",
            "hearing_impaired": "False", "url": f"https://x/{subtitle}", "release_info": [release], "matches": [],
            "uploader": "ktoś"}
