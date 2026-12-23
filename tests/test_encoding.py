"""Subtitle files that aren't UTF-8 (B1, B2): Polish letters survive a fix; when unsure, nothing is written.

Run:  python -m tests.test_encoding
"""
import collections
import os
import unicodedata

from tests import helpers as T
from tests.helpers import MEDIA, check, engine, movie, settings, state

from app import subs

PL = "Zażółć gęślą jaźń. ZAŻÓŁĆ GĘŚLĄ JAŹŃ."
LETTERS = "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ"


def read(data, lang="pol"):
    try:
        return subs.decode(data, lang)
    except subs.UnsureEncoding:
        return None


# ------------------------------------------------------------------ the decoder
for enc in ("utf-8", "utf-8-sig", "utf-16", "cp1250", "iso8859_2"):
    check(read(PL.encode(enc)) == PL, f"Polish text in {enc} is read right")
wrong = [(ch, enc) for enc in ("cp1250", "iso8859_2") for ch in LETTERS
         if read(f"To jest {ch} tutaj".encode(enc)) != f"To jest {ch} tutaj"]
check(not wrong, f"one Polish letter in the whole file is enough -> {wrong}")
quoted = "„Cześć” – powiedział… François"
check(read(quoted.encode("cp1250")) == quoted, "Polish quotes, dashes and a foreign name in Windows-1250")
check(read("Příliš žluťoučký kůň".encode("cp1250"), "cze") == "Příliš žluťoučký kůň", "Czech in Windows-1250")
check(read("It’s a café – naïve façade".encode("cp1252"), "eng") == "It’s a café – naïve façade", "English in Windows-1252")
check(read("¿Qué? El Niño".encode("cp1252"), "spa") == "¿Qué? El Niño", "Spanish in Windows-1252")
for data, lang, what in (
        (PL.encode("cp1250"), "eng", "Polish text in a file marked as English"),
        ("Привет, как дела".encode("cp1251"), "pol", "Russian text in a file marked as Polish"),
        ("Привет, как дела".encode("cp1251"), "rus", "too little text to tell the Cyrillic pages apart"),
        (b"\xc6\xcc\xd7\xe1\xe2 " * 20, "hin", "a language with no known page"),
        (("Zażółć gęślą jaźń. " * 20).encode("cp1250"), "rus", "Polish text in a file marked as Russian"),
        (("Привет, как дела? " * 20).encode("cp1251"), "gre", "Russian text in a file marked as Greek"),
        (("Привет, как дела? " * 20).encode("cp1251"), "heb", "Russian text in a file marked as Hebrew"),
        (("Привет, как дела? " * 20).encode("cp1251"), "tur", "Russian text in a file marked as Turkish"),
        (("你在做什么？我不知道，这是他的。" * 9).encode("gb18030"), "kor", "Chinese text in a file marked as Korean"),
        (("你在做什么？我不知道，这是他的。" * 9).encode("gb18030"), "jpn", "Chinese text in a file marked as Japanese"),
        (("Zażółć gęślą jaźń, łódź. " * 20).encode("utf-8") + b"\xc5", "pol", "UTF-8 with a broken byte"),
        (PL.encode("utf-16-le"), "pol", "UTF-16 without a mark"),
        ((PL + PL).encode("cp1250")[:40] + PL.encode("iso8859_2"), "pol", "two encodings in one file")):
    check(read(data, lang) is None, f"unsure: {what}")

# Other languages: every page that was in use, in a normal file, in one with only capitals and with ASS line breaks.
CYR = ("cp1251", "koi8_u", "iso8859_5", "cp866")
SAY = {
    "rus": (CYR, "Привет, как дела? Я не знаю, что тебе сказать. Мы должны вернуться домой, пока не стало темно. Это не твоя вина, Джон."),
    "ukr": (("cp1251", "koi8_u", "iso8859_5"), "Привіт, як справи? Я не знаю, що тобі сказати. Ми маємо повернутися додому, поки не стемніло. Її немає."),
    "bul": (CYR, "Здравей, как си? Не знам какво да ти кажа. Трябва да се върнем у дома, преди да се стъмни. Това не е твоя вина."),
    "mac": (("cp1251", "iso8859_5"), "Здраво, како си? Не знам што да ти кажам. Мора да се вратиме дома пред да се стемни. Ќе дојдам, ѓаволе."),
    "srp": (("cp1251", "iso8859_5"), "Здраво, како си? Не знам шта да ти кажем. Морамо да се вратимо кући пре него што падне мрак. Њега нема, љубави."),
    "gre": (("cp1253", "iso8859_7"), "Γεια σου, τι κάνεις; Δεν ξέρω τι να σου πω. Πρέπει να γυρίσουμε σπίτι πριν νυχτώσει. Δεν φταις εσύ, Γιάννη."),
    "heb": (("cp1255", "iso8859_8"), "שלום, מה שלומך? אני לא יודע מה להגיד לך. אנחנו חייבים לחזור הביתה לפני שיחשיך. זו לא אשמתך."),
    "ara": (("cp1256", "iso8859_6"), "مرحبا، كيف حالك؟ لا أعرف ماذا أقول لك. يجب أن نعود إلى المنزل قبل أن يحل الظلام. هذا ليس خطأك."),
    "per": (("cp1256",), "سلام، حالت چطوره؟ نمي دونم چي بهت بگم. بايد قبل از تاريک شدن هوا به خونه برگرديم. تقصير تو نيست، پسر."),
    "tha": (("cp874",), "สวัสดี เป็นอย่างไรบ้าง ฉันไม่รู้จะบอกคุณว่าอะไร เราต้องกลับบ้านก่อนมืด มันไม่ใช่ความผิดของคุณ"),
    "jpn": (("cp932", "euc_jp"), "こんにちは、元気ですか？何と言えばいいのか分かりません。暗くなる前に家に帰らなければ。あなたのせいじゃない。"),
    "kor": (("cp949",), "안녕, 어떻게 지내? 너에게 무슨 말을 해야 할지 모르겠어. 어두워지기 전에 집에 돌아가야 해. 이건 네 잘못이 아니야."),
}
for lang, (pages, line) in SAY.items():
    for enc in pages:
        # capitals in Greek carry no accents
        caps = "".join(c for c in unicodedata.normalize("NFD", line * 3) if lang != "gre" or c != "\u0301")
        caps = unicodedata.normalize("NFC", caps).upper()
        for text in (line * 3, caps, "Dialogue: 0,0:00:01.00,Default,," + line.replace(", ", "\\N") * 3, line * 3 + " iPhone 'Friends' DVD"):
            got = read(text.encode(enc), lang)
            check(got == text, f"{lang} in {enc}: {text[-34:]!r}" + ("" if got == text else f" -> {got and got[:40]!r}"))
for text, enc in (("你在做什么？我不知道，这是他的，不是我们的。你好吗？" * 3, "gb18030"), ("你在做什麼？我不知道，這是他的，不是我們的。你好嗎？" * 3, "big5")):
    check(read(text.encode(enc), "chi") == text, f"Chinese in {enc}")
for lang, enc, text in (
        ("tur", "cp1254", "İyi akşamlar… Çok güzel, değil mi? Işığı söndür, kâğıt"), ("tur", "iso8859_9", "İyi akşamlar. Çok güzel, değil mi?"),
        ("lit", "cp1257", "Ačiū, ąžuolas – šįvakar"), ("lav", "cp1257", "Paldies, šķiet, ēna ļoti žēl"),
        ("est", "cp1257", "Õhtu šokolaad, žanr"), ("est", "cp1252", "Õhtu šokolaad, žanr"),
        ("rum", "cp1250", "Bună ziua, ţară şi oraş… în"), ("bos", "cp1250", "Šta će biti, đače? Žao mi je"),
        ("srp", "cp1250", "Šta će biti, đače? Žao mi je. Čovek ne zna šta će reći."), ("cat", "cp1252", "Què fas, noi? Això és meu")):
    got = read(text.encode(enc), lang)
    check(got == text, f"{lang} in {enc}: {text[:30]}" + ("" if got == text else f" -> {got!r}"))
greek = "Άντε, πάμε. Σ’ αγαπώ. " + SAY["gre"][1] * 3
for enc in SAY["gre"][0]:
    check(read(greek.encode(enc), "gre") == greek, f"the Greek letter that the two pages keep in different places, {enc}")

# ------------------------------------------------------------------ through the app: fix, clean, refuse
cues = T.talk(600)
polish = [(a, b, f"{t} {PL}") for a, b, t in cues]
T.Speech(cues).install(600)
settings.set("subtitle_language", "pol")
settings.set("dry_run", False)
count = collections.Counter(ch for _, _, t in polish for ch in t if ch in LETTERS)

for n, enc in enumerate(("cp1250", "iso8859_2"), 1):
    video = T.mkv(f"{MEDIA}/{n}/F.mkv", [("eng", 1, "")])
    path = T.write(f"{MEDIA}/{n}/F.pl.srt", T.shifted(polish, 3), enc)
    movie(n, video)
    engine.enqueue("fix_now", "radarr", n)
    T.drain()
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    check(state(n)["status"] == "fixed", f"{enc}: re-timed -> {state(n)['status']}: {state(n)['detail'][:80]}")
    check(collections.Counter(ch for ch in text if ch in LETTERS) == count, f"{enc}: every Polish letter is still there")
    cue = subs.load(path).cues[5]
    check(abs(cue.start - cues[5][0]) < 0.35 and cue.text == polish[5][2], f"{enc}: and it's in sync with its words unchanged")

video = T.mkv(f"{MEDIA}/3/F.mkv", [("eng", 1, "")])
path = T.write(f"{MEDIA}/3/F.pl.srt", [(a, b, t + "@h.") for a, b, t in polish], "cp1250")
movie(3, video, source={"kind": "sidecar", "path": path, "lang": "pol"})
settings.set("clean_codes", True)
check(engine.clean_codes("radarr", 3), "cleaning codes out of a Windows-1250 file")
with open(path, encoding="utf-8") as fh:
    text = fh.read()
check("\\h" not in text and collections.Counter(ch for ch in text if ch in LETTERS) == count,
      "...keeps every Polish letter")

video = T.mkv(f"{MEDIA}/4/F.mkv", [("eng", 1, "")])
path = f"{MEDIA}/4/F.pl.srt"
with open(path, "wb") as fh:
    fh.write(T.fixtures.srt([(a, b, "Привет@h") for a, b, _ in T.shifted(cues, 3)]).replace("@h", "\\h").encode("cp1251"))
movie(4, video, source={"kind": "sidecar", "path": path, "lang": "pol"})
before = T.sums()
engine.enqueue("fix_now", "radarr", 4)
T.drain()
engine.clean_codes("radarr", 4)
check(state(4)["status"] == "review" and "kodowania" in T.shown(state(4)["detail"]), f"unsure encoding goes to review -> {state(4)['detail']}")
check(T.sums() == before and not os.path.exists(f"{MEDIA}/4/.subarr-backup"), "...and the file isn't touched")

T.done()
