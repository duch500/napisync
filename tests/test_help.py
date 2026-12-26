"""The manual: every button, setting and variable is described in both languages, nothing is described that isn't there, and what it says
of defaults and limits is true.

A failure names what is missing. Describe it in app/help.py, then run tools/build_manual.py. Or, if there is nothing to say about it, put it
on the list EXCEPT below with the reason.

Run:  python -m tests.test_help
"""
import ast
import glob
import os
import re

from fastapi.testclient import TestClient

from tests import helpers as T
from tests.helpers import check, db, settings
from tests.i18n_keys import APP, CALL, JINJA, read

from app import features, help as manual, i18n, main, pl  # noqa: E402
from tools import build_manual  # noqa: E402

ROOT = os.path.dirname(APP)
BUTTONS = [e for e in manual.ENTRIES if isinstance(e, manual.Button)]
SETTINGS = [e for e in manual.ENTRIES if isinstance(e, manual.Setting)]

# (template, where it leads, its labels): why there is nothing to describe
EXCEPT = {
    ("item.html", "summary", ()): "the menu of models: its name comes from where it is used, and that is collected separately",
    ("library.html", "/api/items/generate", ()): "the name of a Whisper model in the menu “Generate”",
}
# texts a script puts on something that isn't a button
JS_EXCEPT = {"No correction": "how far the lines are shifted", "There are no backups": "how much space they take", "OK": "says yes to a question: described with “Cancel”"}


# ------------------------------------------------------------------ the buttons of the templates
def keys(block):
    return [ast.literal_eval("'" + m[1] + "'") for m in CALL.finditer(block)]


def leads(tag, attrs, inside, name):
    """Where a button leads, as in Button.at. attrs: with {{ ... }} already replaced by *"""
    of = lambda a: (re.search(rf'(?<![\w-]){a}="([^"]*)"', attrs) or [None, None])[1]      # noqa: E731
    if tag == "summary":
        return "summary"
    if tag == "a":
        href = of("href") or ""
        return next(("a:" + p for p in ("/rate/", "/change/", "/offers/") if href.startswith(p)), "a:" + name if name in ("library.html", "rate.html", "queue.html", "error.html") else href)
    if of("data-post") or of("data-bulk"):
        return of("data-post") or of("data-bulk")
    if of("id"):
        return "#" + of("id")
    data = re.search(r"(?<![\w-])data-(?!ok|confirm|again)[\w-]+", attrs)
    return data[0] if data else name


def template(name):
    """[(where it leads, labels, features it belongs to)] of every button and everything that looks like one."""
    text, blocks = read(f"{APP}/templates/{name}"), []
    text = re.sub(r"\{#.*?#\}", "", text, flags=re.S)
    parts, needs, at = [], [], 0
    for m in JINJA.finditer(text):
        code = m[0]
        if code.startswith("{%"):
            word = re.sub(r"^\{%-?\s*", "", code)
            if word.startswith("if "):
                needs.append(set(re.findall(r"features\.(\w+)", word)) | ({"GENERATE"} if "j.gen " in word else set()))
            elif word.startswith("endif"):
                needs.pop()
            elif word.startswith("macro"):
                needs.append({"GENERATE"} if re.match(r"macro (modelmenu|regenmenu)", word) else set())
            elif word.startswith("endmacro"):
                needs.pop()
        blocks.append((code, set().union(*needs)))
        parts += [text[at:m.start()], f"\x01{len(blocks) - 1}\x02"]
        at = m.end()
    flat = "".join(parts + [text[at:]])
    put_in = lambda s: re.sub("\x01(\\d+)\x02", lambda m: "*" if blocks[int(m[1])][0].startswith("{{") else "", s)      # noqa: E731
    texts = lambda s: [k for n in re.findall("\x01(\\d+)\x02", s) for k in keys(blocks[int(n)][0])]      # noqa: E731
    out = []
    menus = [(m.start(), m.end()) for m in re.finditer(r'<details class="more tbmenu">.*?</details>', flat, re.S)]
    for m in re.finditer(r"<(button|summary|a)\b([^>]*)>(.*?)</\1>", flat, re.S):
        tag, attrs, inside = m[1], m[2], m[3]
        looks = re.search(r'class="[^"]*\b(btn|chip)\b', attrs)
        if tag == "summary" and not looks or tag == "a" and not looks and not any(a < m.start() < b for a, b in menus):
            continue
        inside = re.sub(r"<small\b.*?</small>", "", inside, flags=re.S)
        words = re.sub(r"<[^>]+>|\x01\d+\x02|&\w+;", " ", inside)
        labels = texts(inside) or [w for w in [" ".join(words.split())] if re.search(r"[A-Za-z]{2}", w)]
        for attr in ("aria-label", "title"):
            hit = re.search(rf'(?<![\w-]){attr}="([^"]*)"', attrs)
            if hit and not labels:
                labels = texts(hit[1]) or [hit[1]] * bool(re.search(r"[A-Za-z]{2}", put_in(hit[1])))
        if not labels and re.search(r"data-(part|n)=|/anime", put_in(attrs)):
            labels = []
        before = re.findall("\x01(\\d+)\x02", flat[:m.end()])
        out.append((leads(tag, put_in(attrs), inside, name), tuple(labels), frozenset(blocks[int(before[-1])][1] if before else ())))
    for code, need in blocks:           # buttons made by macros
        for call in re.finditer(r"\bwatch\('(/\w+/)'(.*)", code):
            out.append(("a:" + call[1], tuple(keys(call[2])), frozenset(need)))
        for call in re.finditer(r"\b(?:modelmenu|regenmenu)\((?!url|ids, label)(.*)", code):
            out.append(("summary", tuple(k for k in keys(call[1]) if k[-1] not in ".?"), frozenset(need | {"GENERATE"})))
    return out


found = {}      # (template, where, labels) -> features
for path in sorted(glob.glob(APP + "/templates/*.html")):
    name = os.path.basename(path)
    for where, labels, need in template(name):
        found[name, where, labels] = need
check(len(found) > 90, f"the buttons are found -> {len(found)}")
check({where for _, where, _ in found} >= {"/api/files/check", "/api/items/monitor".replace("monitor", "enable"), "#okb", "a:/rate/", "#test-notify", "data-n", "#save-settings"}, "...of all kinds")
raw = sum(len(re.findall(r"<button\b", read(p))) for p in glob.glob(APP + "/templates/*.html"))
read_ = sum(len([1 for w, *_ in template(os.path.basename(p)) if w != "summary" and not w.startswith("a:") and not w.startswith(("/movies", "/series", "?"))]) for p in glob.glob(APP + "/templates/*.html"))
check(read_ == raw, f"not one <button> escapes -> {read_} of {raw}")


def about(where, labels):
    return [b for b in BUTTONS if where in b.at and (set(labels) <= set(b.labels) if labels else not b.labels)]


missing = [k for k in found if k not in EXCEPT and len(about(*k[1:])) != 1]
check(not missing, f"every button is described, and only once -> {[(k, [b.key for b in about(*k[1:])]) for k in missing]}")
check(not [k for k in EXCEPT if k not in found], f"no exception for a button that is gone -> {[k for k in EXCEPT if k not in found]}")
wrong = [(k, sorted(need)) for k, need in found.items() for b in about(*k[1:]) if {b.feature} - {None} != need]
check(not wrong, f"buttons of functions that are switched off are marked as such -> {wrong}")

# ------------------------------------------------------------------ the buttons the scripts make, and those they rename
TX = re.compile(r'\btx\("((?:[^"\\]|\\.)*)"')
scripts = {os.path.basename(p): read(p) for p in sorted(glob.glob(APP + "/static/*.js"), key=lambda p: (not p.endswith("help.js"), p))}     # a name in both belongs to the other
made, js_leads = {}, set()
for name, code in scripts.items():
    for m in re.finditer(r'\bel\("(?:button"|a", "btn)', code):
        args = code[m.end():code.find(";", m.end())].split(", el(")[0]
        texts = TX.findall(args) or re.findall(r'\|\| "([^"]+)"', args)
        made.update({k: name for k in (texts if " ? tx(" in args else texts[:1]) or [f"?{args[:50]}"]})
    for m in re.finditer(r"\.textContent = [^;\n]*?\? (tx\([^;\n]*?\) : tx\([^;\n]*?\));", code):
        made.update({k: name for k in TX.findall(m[1])})
    check("createElement(\"button\")" not in code, f"{name}: buttons are made with el(), so that they are found here")
    js_leads |= set(re.findall(r'dataset\.post = "([^"]+)"', code))
made = {k: v for k, v in made.items() if v != "help.js" and not re.search(r"\{\w+\}|\.$", k)}      # sentences aren't names of buttons; help.js: Close
check({"First", "Cancel", "Save this shift", "Stop", "Collapse all", "Done selecting"} <= set(made), f"the scripts' buttons are found -> {sorted(made)}")
labels = {x for b in BUTTONS for x in b.labels}
missing = {k: v for k, v in made.items() if k not in labels and k not in JS_EXCEPT}
check(not missing, f"every button made by a script is described -> {missing}")

# ------------------------------------------------------------------ nothing is described that isn't there
there = {(where, x) for _, where, ls in found for x in ls or [None]}
gone = [(b.key, x) for b in BUTTONS for x in b.labels if x not in made and not any(w in b.at and y == x for w, y in there)]
gone += [(b.key, a) for b in BUTTONS for a in b.at if a not in js_leads | {"js"} and not any(w == a for w, _ in there)]
check(not gone, f"no description without a button -> {gone}")
twice = [e.key for e in manual.ENTRIES if sum(x.anchor == e.anchor for x in manual.ENTRIES) > 1]
check(not twice, f"every address in the manual is used once -> {twice}")

# ------------------------------------------------------------------ the settings
READ_ONLY = {"find": "the search box", "pick": "the section to show"}


def fields(html):
    """{field: its label} of a page; the label None where it has none of its own."""
    out = {}
    for m in re.finditer(r"<(input|select|textarea)\b([^>]*)>", html):
        name, own = (re.search(rf'(?<![\w-]){a}="([^"]*)"', m[2]) for a in ("name", "id"))
        key = name[1] if name else own[1] if own else None
        if key and key not in READ_ONLY:
            label = re.search(rf'<label for="{re.escape(own[1])}">(.*?)</label>', html) if own else None
            out[key] = label[1] if label else None
    return out


settings.set("ui_language", "en")
was = features.GENERATE, features.REMOVE_TRACKS, features.DUBBARR
with TestClient(main.app, base_url="http://localhost") as c:
    H = T.login(c)
    seen, shown_off = {}, set()
    for on in (True, False):
        features.GENERATE = features.REMOVE_TRACKS = features.DUBBARR = on
        pages = {"settings": c.get("/settings").text, **{s: c.get(f"/welcome?step={s}").text for s in main.STEPS}}
        now = {k: v for html in pages.values() for k, v in fields(html[html.find("<form id="):]).items()}
        seen, shown_off = (now, shown_off) if on else (seen, set(now))
        if on:
            asked = [k for k in now for html in pages.values() if k in fields(html[html.find("<form id="):]) and f'/help#s-{manual.entry_of(k)}"' not in html]
            check(not asked, f"every field has a “?” that leads to its description -> {asked}")
            helped = c.get("/help").text
            check("s-quiet_hours" in helped and "b-cleanup" in helped and "s-dubbarr_url" in helped, "functions that are switched on are in the manual")
    features.GENERATE, features.REMOVE_TRACKS, features.DUBBARR = was
    check(len(seen) > 60, f"the fields are found -> {len(seen)}")
    missing = [k for k in seen if k not in manual.FIELDS]
    check(not missing, f"every field in Settings and First steps is described -> {missing}")
    gone = [k for k in manual.FIELDS if k not in seen]
    check(not gone, f"no description without a field -> {gone}")
    by_key = {e.key: e for e in SETTINGS}
    wrong = [k for k in seen if bool(getattr(by_key.get(manual.entry_of(k)), "feature", None)) == (k in shown_off)]
    check(not wrong, f"settings of functions that are switched off are marked as such -> {wrong}")
    first = {k: v for k, v in fields(c.get("/settings").text).items()}
    wrong = {k: (v, by_key[k].label) for k, v in first.items() if v and k in by_key and not by_key[k].names and i18n._plain(by_key[k].label) != v}
    check(not wrong, f"settings are called what the page calls them -> {wrong}")

    # what is said of defaults and limits
    wrong = {}
    for e in SETTINGS:
        for k, d in (e.default if isinstance(e.default, dict) else {e.key: e.default}).items():
            if k in settings.DEFAULTS and (settings.DEFAULTS[k] != d or type(settings.DEFAULTS[k]) is not type(d)):
                wrong[k] = d, settings.DEFAULTS[k]
            if k not in settings.DEFAULTS and d is not None:
                wrong[k] = d, "not a setting"
    check(not wrong, f"the defaults are those of the program -> {wrong}")
    covered = {k for e in SETTINGS for k in (e.default if isinstance(e.default, dict) else [e.key])}
    left = [k for k in seen if k in settings.DEFAULTS and k not in covered]
    check(not left, f"...and none is left out -> {left}")
    wrong = {}
    for e in SETTINGS:
        kind = main.SETTING_TYPES.get(e.key)
        if (kind in (int, float)) != bool(e.limits):
            wrong[e.key] = "limits"
        if not e.limits:
            continue
        before = settings.get(e.key), settings.get("min_clips"), settings.get("check_clips")
        got = []
        for x in (-10 ** 5, 10 ** 7):
            c.post("/api/settings", headers=H, json={"check_clips": 10, e.key: x})
            got.append(settings.get(e.key))
        if tuple(got) != e.limits:
            wrong[e.key] = got, e.limits
        settings.set("check_clips", before[2]), settings.set("min_clips", before[1]), settings.set(e.key, before[0])
    check(not wrong, f"the limits are those that can be saved -> {wrong}")
    check(f"_('{settings.DEFAULTS['anime_dub_tolerance']} by default.')" in read(APP + "/templates/settings.html"), "the hint of the dub setting names its default")

    # -------------------------------------------------------------- the variables
    env = dict(re.findall(r"^([A-Z_]+)=(.*)$", read(ROOT + "/.env.example"), re.M))
    said = {v.key: v.default for v in manual.ENVIRONMENT}
    check(env and said == env, f"the variables of .env.example with their values -> {set(env.items()) ^ set(said.items())}")
    compose = dict(re.findall(r"\$\{([A-Z_]+):-([^}]*)\}", read(ROOT + "/docker-compose.yml")))
    check(not {k: v for k, v in compose.items() if said.get(k) != v}, f"...and of docker-compose.yml -> { {k: v for k, v in compose.items() if said.get(k) != v} }")

    # -------------------------------------------------------------- the texts
    pairs = []

    def walk(x, where):
        if isinstance(x, tuple) and len(x) == 2 and all(isinstance(s, str) for s in x) and not where.endswith((".labels", ".at", ".names")):
            pairs.append((where, *x))
        elif isinstance(x, tuple):
            for n, y in enumerate(x):
                walk(y, where)
        elif hasattr(x, "__dataclass_fields__"):
            for f in x.__dataclass_fields__:
                if f not in ("default", "limits"):
                    walk(getattr(x, f), f"{x.key if hasattr(x, 'key') else x.title[0]}.{f}")
    walk(manual.CHAPTERS, "")
    walk(manual.ENVIRONMENT, "")
    check(len(pairs) > 700, f"the texts are found -> {len(pairs)}")
    check(not [p for p in pairs if not p[1].strip() or not p[2].strip()], "none is empty in either language")
    same = [p for p in pairs if p[1] == p[2] and len(p[1]) > 12 and not p[0].endswith("title")]
    check(not same, f"none was left untranslated -> {same}")
    mixed = [p[0] for p in pairs if re.search(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ„]", p[1]) or "“" in p[2]]
    check(not mixed, f"each is in its own language -> {mixed}")
    check(not [p for p in pairs if "—" in p[1] + p[2] or "–" in p[1] + p[2]], "no dashes")
    links = [p for p in pairs if sorted(re.findall(r"\]\((#[\w-]+)\)", p[1])) != sorted(re.findall(r"\]\((#[\w-]+)\)", p[2]))]
    check(not links, f"the same links in both languages -> {links}")

    # names in quotation marks are names the reader can find on a page
    names = {"en": set(), "pl": set()}
    bare = lambda s: re.sub(r"[\s:.(]+$", "", re.sub(r"\s*\(?\{\w+\}\)?", "", s)).strip()      # noqa: E731
    for k, v in {**pl.TEXTS, **pl.MESSAGES}.items():
        names["en"].add(bare(i18n._plain(k))), names["pl"].add(bare(v))
    for e in manual.ENTRIES + manual.CHAPTERS:
        for n, lang in enumerate(names):
            names[lang] |= {x.strip() for x in (manual.title(e, lang) if e in manual.ENTRIES else e.title[n]).split("/")}
    OTHER = {"en": {"forced", "Anime", "Live", "Test", "8 of 8", "Checking: 12 ✕", "… despite the changes", "no longer lists", "has other titles under the numbers", "Out of sync 3", "1. 5:20", "can't write next to the video"},
             "pl": {"forced", "Anime", "Live", "Test", "8 z 8", "Sprawdzenie: 12 ✕", "… mimo zmian", "nie podaje", "ma inne tytuły pod numerami", "Rozjechane 3", "1. 5:20", "nie może zapisać pliku obok filmu", "tak", "Pierwszych krokach", "Historii", "Aktywności"}}
    odd = []
    for where, en, po in pairs:
        for lang, text, rx in (("en", en, r"“([^”]+)”"), ("pl", po, r"„([^”]+)”")):
            odd += [(where, q) for q in re.findall(rx, text) if bare(q.rstrip(".")) not in names[lang] | OTHER[lang] and q not in OTHER[lang]]
    check(not odd, f"every name in quotation marks is on a page -> {odd}")
    states = {lang: manual.STATES.intro[n] for n, lang in enumerate(manual.LANGS)}
    for lang, text in states.items():
        with i18n.using(lang):
            left = [i18n.t(name) for s, (name, _) in i18n.STATUS.items() if s not in ("generated", "gen_queued") and i18n.t(name) not in text]
        check(not left, f"every state is explained ({lang}) -> {left}")

    # -------------------------------------------------------------- the page
    for lang in manual.LANGS:
        settings.set("ui_language", lang)
        r = c.get("/help")
        html, ids = r.text, re.findall(r'\bid="([^"]+)"', r.text)
        check(r.status_code == 200 and f'lang="{lang}"' in html and len(ids) == len(set(ids)), f"{lang}: the page opens, no address in it twice -> {[i for i in set(ids) if ids.count(i) > 1]}")
        dead = [a for a in re.findall(r'href="(?:/help)?#([\w-]+)"', html[html.find('id="manual"'):]) if a not in ids]
        check(not dead, f"{lang}: every link leads somewhere -> {dead}")
        there_ = [e.key for e in manual.ENTRIES if (f'id="{e.anchor}"' in html) != manual.visible(e)]
        check(not there_, f"{lang}: all entries are on it, except those of functions that are switched off -> {there_}")
        text = re.sub(r"<[^>]+>", " ", html[html.find('id="manual"'):html.find("</main>")])
        check(not re.search(r"\*\*|\]\(#|\{#|`", text), f"{lang}: no marks are left over -> {re.findall(r'.{20}(?:[*]{2}|`).{20}', text)[:3]}")
        check("<script>" not in html and "onclick" not in html and "script-src 'self'" in r.headers["content-security-policy"] and not re.search(r'(?:src|href)="https?://(?!github\.com)', html), f"{lang}: nothing from outside, no scripts in the page")
        menu = c.get("/movies").text
        check('href="/help"' in menu and f"<span>{i18n.t('Help')}</span>" in menu, f"{lang}: it's in the menu")
        for url, chapter in (("/tasks", "tasks"), ("/history", "history"), ("/settings", "settings")):
            check(f'/help#ch-{chapter}"' in c.get(url).text, f"{lang}: {url} leads to its chapter")
    for name, chapter in (("item.html", "title"), ("rate.html", "review")):
        check(f'/help#ch-{chapter}"' in read(f"{APP}/templates/{name}"), f"{name} leads to its chapter")
    out = TestClient(main.app, base_url="http://localhost")
    check(out.get("/help", follow_redirects=False).status_code == 303, "without a login the manual stays closed, like every page")

# ------------------------------------------------------------------ the files in docs/
check(not build_manual.stale(), f"the files in docs/ say the same: run tools/build_manual.py -> {build_manual.stale()}")
for lang, name in build_manual.FILES.items():
    text = manual.markdown(lang)
    ids = set(re.findall(r'<a id="([\w-]+)"></a>', text))
    dead = [a for a in re.findall(r"\]\(#([\w-]+)\)", text) if a not in ids]
    check(not dead, f"{name}: every link leads somewhere -> {dead}")
    readme = read(f"{ROOT}/README{'.pl' if lang == 'pl' else ''}.md")
    check(f"]({name})" in readme, f"{name}: the README leads there")
settings.set("ui_language", "pl")
T.done()
