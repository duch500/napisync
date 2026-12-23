"""What the pages say. The engine keeps Subarr's English sentences (they're in the database already, and upstream changes keep
merging); here they turn into Polish. A sentence nobody foresaw is shown as it is."""
import re
import time
from datetime import datetime, timedelta

from . import languages

STATUS = {
    "in_sync": ("Zgodne", "ok"),
    "fixed": ("Naprawione", "ok"),
    "generated": ("Wygenerowane", "ok"),
    "trusted": ("Z płyty, uznane za dobre", "ok"),
    "replaced": ("Podmienione przez Bazarra", "ok"),
    "bazarr_queued": ("Bazarr szuka", "rep"),
    "bazarr_wait": ("Czeka na Bazarra", "rep"),
    "out_of_sync": ("Rozjechane", "miss"),
    "bad": ("Nie do naprawienia", "miss"),
    "missing": ("Brak napisów", "miss"),
    "review": ("Do oceny", "rev"),
    "image_only": ("Tylko obrazkowe", "rev"),
    "gen_queued": ("Generowanie", "rep"),
    "error": ("Błąd", "gave"),
    "unchecked": ("Niesprawdzone", "off"),
    "ignored": ("Ignorowane", "off"),
    "na": ("Nie dotyczy", "off"),
}

DOING = {"full_scan": "Synchronizuję bibliotekę", "list_library": "Pobieram listę tytułów", "list_item": "Pobieram listę plików",
         "hook_item": "Synchronizuję", "sync_item": "Synchronizuję", "check": "Sprawdzam", "check_now": "Sprawdzam",
         "check_once": "Sprawdzam", "survey_item": "Sprawdzam", "survey_now": "Sprawdzam", "fix_now": "Naprawiam",
         "generate": "Generuję", "generate_now": "Generuję", "bazarr": "Pytam Bazarra", "bazarr_now": "Pytam Bazarra",
         "restore": "Przywracam", "tidy": "Porządkuję napisy", "tidy_now": "Usuwam inne napisy", "cleanup": "Usuwam stare kopie",
         "confirm_removal": "Usuwam brakujące tytuły", "clips": "Przygotowuję klipy", "clips_later": "Przygotowuję klipy",
         "offers": "Pytam Bazarra o listę napisów", "pick": "Pobieram wybrane napisy", "translate": "Tłumaczę w Bazarrze",
         "late": "Sprawdzam spóźnione napisy z Bazarra", "late_now": "Sprawdzam spóźnione napisy z Bazarra",
         "adjust": "Przesuwam", "set_aside": "Odkładam plik", "cc_item": "Szukam CC", "cc_item_now": "Szukam CC",
         "cut_cc": "Wycinam CC", "drop_original": "Usuwam oryginał filmu"}

SETTINGS = {
    "dry_run": "Dry run", "auto_fix": "Naprawiaj czasy bez pytania", "monitor_new": "Monitoruj nowe tytuły", "bazarr_replace": "Szukaj w Bazarrze",
    "bazarr_set_profile": "Dodawaj tytuły do Bazarra", "bazarr_profile": "Profil w Bazarrze", "bazarr_candidates": "Ile napisów próbować",
    "bazarr_daily_limit": "Pobrania dziennie", "subtitle_language": "Pierwszy język", "second_language": "Drugi język",
    "more_languages": "Kolejne języki", "assume_untagged_sidecar": "Plik bez języka w nazwie", "trust_disc_subs": "Ufaj napisom z płyt",
    "check_forced": "Napisy wymuszone", "clean_codes": "Usuwaj śmieciowe kody", "anime_detect": "Traktuj anime inaczej",
    "anime_dub_tolerance": "Różnica przy dubbingu anime", "check_days": "Dni pracy", "check_hours": "Godziny pracy",
    "scan_interval_min": "Skan biblioteki co (min)", "check_clips": "Miejsca w pliku", "min_clips": "Najmniej dobrych miejsc",
    "clip_seconds": "Długość próbki", "skip_edges_sec": "Pomijany początek i koniec", "accept_late": "Dopuszczalne spóźnienie",
    "accept_early": "Dopuszczalne wyprzedzenie", "sync_tolerance": "Zgodność punktów", "whisper_device": "Urządzenie Whispera",
    "check_model": "Model do sprawdzania", "cpu_threads": "Wątki procesora", "whisper_idle_minutes": "Zwalnianie pamięci",
    "clips_auto": "Klipy z wyprzedzeniem", "clip_max_mb": "Miejsce na klipy", "clip_max_days": "Klipy trzymane przez",
    "weekly_report": "Raport tygodniowy", "notify_events": "Powiadomienia o", "notify_urls": "Adresy powiadomień", "auth_method": "Sposób logowania",
    "auth_required": "Wymagane logowanie", "path_mappings": "Ścieżki", "plex_path_mappings": "Ścieżki Jellyfina i Plexa",
    "sonarr_url": "Adres Sonarra", "radarr_url": "Adres Radarra", "bazarr_url": "Adres Bazarra", "jellyfin_url": "Adres Jellyfina",
    "plex_url": "Adres Plexa", "sonarr_api_key": "Klucz Sonarra", "radarr_api_key": "Klucz Radarra", "bazarr_api_key": "Klucz Bazarra",
    "jellyfin_api_key": "Klucz Jellyfina", "plex_token": "Token Plexa"}

EVENTS = {"fixed": "Naprawione napisy", "generated": "Wygenerowane napisy", "review": "Plik do oceny", "failed": "Nie udało się naprawić"}

_ENGLISH = {v[0]: k for k, v in languages.LANGS.items()}


def lang(name):
    code = _ENGLISH.get(name)
    return languages.polish(code) if code else name


def _langs(m):
    return m.group(1) + ", ".join(lang(x.strip()) for x in m.group(2).split(",")) + m.group(3)


# In this order: whole sentences first, then the pieces they're made of
RULES = [(re.compile(a), b) for a, b in (
    # ---- a measurement
    (r"In sync: within ([\d.]+)s at all (\d+) spots\.", r"Najwyżej \1s różnicy w \2 miejscach."),
    (r"In sync at most spots \(([+-][\d.]+)s\), but ([+-][\d.]+)s at one of them\.", r"Prawie wszędzie zgodne (\1s), ale w jednym miejscu \2s."),
    (r"Subtitles are ([\d.]+)s late all the way through\.", r"Spóźnione o \1s przez cały film."),
    (r"Subtitles are ([\d.]+)s early all the way through\.", r"Za wcześnie o \1s przez cały film."),
    (r"Subtitles drift from ([+-][\d.]+)s to ([+-][\d.]+)s \((.*?)\)\.", r"Rozjeżdżają się od \1s do \2s (\3)."),
    (r"looks like a (.+?) framerate mismatch", r"zła liczba klatek: \1"),
    (r"([+-][\d.]+)s per hour, no known framerate mismatch", r"\1s na godzinę, nieznana przyczyna"),
    (r"Subtitles were timed for a different cut: (\d+) parts \((.*?)\)\.", r"Zrobione do innej wersji filmu: \1 części (\2)."),
    (r"The gap jumps \(from ([+-][\d.]+)s to ([+-][\d.]+)s\), but a part of the film was measured at one spot only, so it isn't certain\.",
     r"Różnica skacze (od \1s do \2s), ale część filmu zmierzono tylko w jednym miejscu, więc to nic pewnego."),
    (r"The gap varies from ([+-][\d.]+)s to ([+-][\d.]+)s: too much to call it in sync, too little for another cut\.",
     r"Różnice wahają się od \1s do \2s: za dużo na „zgodne”, za mało na inną wersję filmu."),
    (r"The gaps don't follow a pattern that can be fixed by shifting or stretching\.",
     "Różnice nie układają się w nic, co da się naprawić przesunięciem albo rozciągnięciem."),
    (r"The gap changes slowly, from ([+-][\d.]+)s to ([+-][\d.]+)s, but no framerate mix-up does that\.",
     r"Różnica powoli rośnie od \1s do \2s, ale nie wynika to z liczby klatek."),
    (r"At (\d+) spots people are talking but none of it matches the subtitle\. It's probably for another episode, another cut, or another language\.",
     r"W \1 miejscach słychać mowę, ale nic nie zgadza się z napisami. To pewnie napisy do innego odcinka, innej wersji albo w innym języku."),
    (r"Only (\d+) usable spot\(s\) out of (\d+) tried \((\d+) had no clear dialogue\)\. Not enough to judge, so nothing was changed\.",
     r"Za mało wyraźnych dialogów: udało się zmierzyć \1 z \2 miejsc, a w \3 nie było wyraźnej mowy. Nic nie zmieniono."),
    (r"The (\d+) usable spots are all in one part of the film\. They say nothing about the rest, so nothing was changed\.",
     r"Wszystkie zmierzone miejsca (\1) są w jednej części filmu. O reszcie nic nie wiadomo, więc nic nie zmieniono."),
    (r"Only (\d+) usable spot\(s\) out of (\d+) tried \((\d+) had no clear dialogue\)\. Not enough to judge\.",
     r"Za mało wyraźnych dialogów: udało się zmierzyć \1 z \2 miejsc, a w \3 nie było wyraźnej mowy."),
    (r"The (\d+) usable spots are all in one part of the film\. They say nothing about the rest\.",
     r"Wszystkie zmierzone miejsca (\1) są w jednej części filmu. O reszcie nic nie wiadomo."),
    (r"This subtitle has too few dialogue lines to check\.", "Za mało kwestii, żeby sprawdzić te napisy."),
    (r"Too few dialogue lines to compare the two subtitles\.", "Za mało kwestii, żeby porównać oba pliki."),
    (r"The two subtitles line up at only (\d+) of (\d+) spots: one of them may be for another film or cut\.",
     r"Oba pliki zgadzają się tylko w \1 z \2 miejsc. Jeden z nich może być do innego filmu albo innej wersji."),
    (r"The audio track has no language tag and turned out to be in another language, so it may be a voice-over\. Nothing to compare the subtitle with for certain\.",
     "Ścieżka dźwiękowa nie ma podanego języka i okazała się w innym, więc może to być lektor. Nie ma z czym pewnie porównać napisów."),
    (r"Couldn't confirm the fix \(not enough dialogue at the check spots\)\.?", "za mało dialogów, żeby potwierdzić poprawkę"),
    (r"The re-timed subtitle still doesn't line up\.?", "po poprawce napisy nadal się nie zgadzają"),
    (r"Couldn't compare the re-timed subtitle with the original one\.?", "nie udało się porównać poprawki z oryginałem"),
    (r"The re-timed subtitle isn't clearly better: typically ([\d.]+)s off, ([\d.]+)s before\.?", r"poprawka nie jest wyraźnie lepsza: zwykle \1s różnicy, przedtem \2s"),
    (r"Confirmed at (\d+) new spots\.", r"Sprawdzone w \1 innych miejscach."),
    (r"Re-timed and confirmed: ", "Poprawione. "),
    (r"Re-timed and confirmed\.", "Poprawione i sprawdzone."),
    (r"Re-timing didn't check out \((.*)\)", r"Poprawka się nie sprawdziła: \1."),
    (r" \(subtitle next to the video\)", ""),
    (r" \(embedded subtitle\)", " Napisy wbudowane w film."),
    (r" \(Anime: timing checked against the (.+?) audio, a dub, so within ([\d.]+)s counts as in sync\.\)",
     lambda m: f" Anime: czasy porównane z dubbingiem ({lang(m[1])}), dopuszczalne {m[2]}s różnicy."),
    (r" \(Anime: timing checked against the main audio\.\)", " Anime: czasy porównane z główną ścieżką dźwiękową."),
    (r" \(Anime: timing checked against the (.+?) audio\.\)", lambda m: f" Anime: czasy porównane z dźwiękiem ({lang(m[1])})."),
    # ---- what to do about it
    (r"Not monitored, so nothing was changed: press Fix to re-time it\.", "Tytuł nie jest monitorowany, więc nic nie zmieniono. Kliknij „Napraw”, żeby poprawić."),
    (r"Not monitored, so nothing was changed\.", "Tytuł nie jest monitorowany, więc nic nie zmieniono."),
    (r"Dry run: would re-time it\.", "Dry run: nic nie zmieniono."),
    (r"Dry run: would replace it\.", "Dry run: nic nie podmieniono."),
    (r"Re-time it with the Fix button\.", "Kliknij „Napraw”, żeby poprawić."),
    (r"możesz użyć Fix\.", "możesz kliknąć „Napraw”."),
    (r"Use Generate to make a new one\.", "Kliknij „Generuj”, żeby zrobić nowe."),
    (r"A replacement is queued\.", "Podmiana czeka w kolejce."),
    (r"Generating one instead\.", "Zamiast tego powstaną nowe."),
    (r"Napisync can't write next to the video \(media (?:mounted )?read-only\?\)\.", "Napisync nie może zapisać pliku obok filmu. Biblioteka jest chyba tylko do odczytu."),
    (r"Cancelled by you on the Tasks page\.", "Anulowane przez Ciebie na stronie Zadania."),
    (r"Left alone by you\. Press Check to look at it again\.", "Ignorowane na Twoje polecenie. „Sprawdź” to odwoła."),
    (r"Restored the original\. Napisync leaves this file alone until you press Check\.", "Cofnięto zmianę, więc są tu poprzednie napisy. Napisync ich nie rusza, dopóki nie klikniesz „Sprawdź”."),
    # ---- files
    (r"No (\w+) subtitle\.", lambda m: f"Nie ma napisów w tym języku ({lang(m[1])}) w filmie ani obok niego."),
    (r"Napisync can't see the file\. Sonarr/Radarr say (.+?)(?:, which is (.+?) in Napisync)?\. Napisync tries to find .*?\(e\.g\. /tv=/media/tv\)\.",
     lambda m: f"Napisync nie widzi pliku: {m[2] or m[1]}. Sprawdź, czy biblioteka jest podłączona pod tą samą ścieżką co w Sonarrze i Radarrze, "
               "albo dodaj mapowanie w Ustawieniach."),
    (r"Couldn't read the file with ffprobe\.", "Nie udało się odczytać pliku filmu (ffprobe)."),
    (r"The file has no audio track\.", "Film nie ma ścieżki dźwiękowej."),
    (r"Couldn't read the subtitle: ", "Nie udało się odczytać napisów: "),
    (r"Couldn't read the audio\.", "Nie udało się odczytać dźwięku."),
    (r"Picture subtitles from the disc \((.+?)\)\. These come with the video and are almost always in sync, so they count as good\.",
     r"Napisy obrazkowe z płyty (\1). Prawie zawsze są zgodne z filmem, więc są uznane za dobre."),
    (r"There were too few lines to check the timing\.", "Za mało kwestii, żeby sprawdzić czasy."),
    (r"The quick timing check couldn't confirm it \(not enough clear dialogue\)\.", "Szybki test tego nie potwierdził: za mało wyraźnych dialogów."),
    (r"Picture subtitles \((.+?)\) with too few lines to check\.", r"Napisy obrazkowe (\1), za mało kwestii do sprawdzenia."),
    (r"Picture subtitles \((.+?)\) are out of sync: ", r"Napisy obrazkowe (\1) nie zgadzają się: "),
    (r"They're images, so Napisync can't re-time them\.", "To obrazki, więc Napisync ich nie poprawi."),
    (r"Picture subtitles \((.+?)\): ", r"Napisy obrazkowe (\1). "),
    # ---- Bazarr
    (r"Asking Bazarr for a better subtitle(?: \((.*?)\))?\.", "Bazarr szuka lepszych napisów."),
    (r"Not monitored any more: Bazarr wasn't asked\.", "Tytuł nie jest już monitorowany, więc nie pytano Bazarra."),
    (r"Bazarr's daily limit \((\d+) downloads?\) is used up\. Napisync tries again tomorrow\.", r"Wykorzystany dzienny limit pobrań (\1). Następna próba jutro."),
    (r"Bazarr had nothing better \((.*?)\)\.", r"Bazarr nie znalazł nic lepszego (\1)."),
    (r"Replaced via Bazarr\. ", "Podmienione przez Bazarra. "),
    (r"\(Before that: (.*?)\.\)", r"(Wcześniej: \1.)"), (r" Tried: ", " Próby: "),
    (r"no more candidates", "nie ma więcej propozycji"), (r"Bazarr found no other subtitles", "nie ma innych napisów"),
    (r"\(tried (\d+)\)", r"(prób: \1)"), (r"\bBazarr's own pick\b", "wybór Bazarra"), (r"\(score ([\d.]+|None)%\)", r"(ocena \1%)"),
    (r"blacklisted the (\S+) subtitle", r"napisy z \1 trafiły na czarną listę"), (r"(\S+) download didn't arrive", r"plik z \1 nie dotarł"),
    (r" wasn't in sync \((.*?)\)", " nie pasowały"),
    (r"Sonarr doesn't list an episode for this file", "Sonarr nie podaje odcinka dla tego pliku"),
    (r"Bazarr is not configured", "Bazarr nie jest połączony"), (r"Bazarr unreachable: ", "Bazarr nie odpowiada: "),
    (r"Bazarr rejected the API key", "Bazarr odrzucił klucz API"),
    (r"(Sonarr|Radarr) is not configured", r"\1 nie jest połączony"), (r"(Sonarr|Radarr) unreachable: ", r"\1 nie odpowiada: "),
    (r"(Sonarr|Radarr|Bazarr) (.*?)returned HTTP (\d+)", r"\1 \2odpowiedział błędem HTTP \3"),
    # ---- Whisper making subtitles (switched off here)
    (r"Queued for generation(?: with the (\S+) model)?\.", "Czeka na wygenerowanie."),
    (r"Queued: regenerating with the (\S+) model\.", r"Czeka na ponowne wygenerowanie (model \1)."),
    # ---- headings in Activity and notifications
    (r"^Needs review: ", "Do oceny: "), (r"^Re-timed ", "Naprawiono: "), (r"^Couldn't re-time ", "Nie udało się naprawić: "),
    (r"^Restored original subtitle$", "Cofnięto zmianę napisów"), (r"^Replaced via Bazarr: ", "Podmienione przez Bazarra: "),
    (r"^Bazarr: nothing in sync for ", "Bazarr nie znalazł zgodnych napisów: "), (r"^Bazarr: set up ", "Dodano do Bazarra: "),
    (r"^Generated ", "Wygenerowano: "), (r"^Couldn't generate ", "Nie udało się wygenerować: "),
    (r"^Queued a new subtitle for ", "Nowe napisy w kolejce: "), (r"^Tidied subtitles: ", "Uporządkowano napisy: "),
    (r"^Stopped by you$", "Zatrzymane przez Ciebie"), (r"\. Anything it had already finished is kept\.", ". To, co już skończone, zostaje."),
    (r"^Sonarr/Radarr error$", "Błąd Sonarra lub Radarra"), (r"^Internal error$", "Błąd wewnętrzny"),
    (r"^Cleaned up (\d+) subtitle file\(s\)$", r"Oczyszczone pliki napisów: \1"),
    (r"^Removed leftover formatting codes.*", "Usunięto śmieciowe kody formatowania. Da się to cofnąć."),
    (r"^Renamed (\d+) subtitle file\(s\) to the standard name$", r"Zmienione nazwy plików napisów: \1"),
    (r"^Put back Napisync's subtitle: ", "Przywrócono napisy z Napisync: "),
    (r"^(\S+) model loaded on (\S+)$", r"model \1 działa (\2)"),
    # ---- why a title counts as anime
    (r"^set to anime on this page$", "ustawione na tej stronie"), (r"^Sonarr's series type is Anime$", "typ serialu w Sonarrze"),
    (r"^tagged anime$", "tag anime"), (r"^genre Anime$", "gatunek anime"), (r"^Japanese animation$", "japońska animacja"),
    # ---- notes at the measured spots
    (r"^couldn't read audio here$", "nie dało się odczytać dźwięku"), (r"^only (\d+%) talking \(music, silence or effects\)$", r"tylko \1 mowy (muzyka, cisza, efekty)"),
    (r"^the audio is in another language \((\w*)\)$", r"dźwięk jest w innym języku (\1)"), (r"^too few clear words$", "za mało wyraźnych słów"),
    (r"^only (\d+) line\(s\) matched$", r"dopasowane linie: tylko \1"), (r"^(\d+) lines matched$", r"dopasowane linie: \1"),
    (r"^(\d+) words spoken, (\d+) subtitle lines here, none match$", r"słów: \1, linii napisów: \2, nic nie pasuje"),
    (r"^Whisper heard no speech$", "Whisper nie usłyszał mowy"), (r"^speech/subtitle pattern fit (\d+%)$", r"dopasowanie rytmu \1"),
    (r"^no clear fit between speech and subtitles$", "brak wyraźnego dopasowania"), (r"^line starts don't fall together$", "początki linii się nie pokrywają"),
    (r"^(\d+) of (\d+) line starts together$", r"\1 z \2 początków linii razem"),
    (r"\bEnglish\b(?= subtitle)", "Angielski"),
)]
_NAMES = re.compile(r"(Porównano z napisami: |porównano z napisami: |Zgadza się z napisami: |Porównanie z napisami \(|"
                    r"Według napisów \(|Brak pewnej ścieżki w języku oryginału \(|; w pliku: |w Twoim języku \(|lektor lub dubbing \()([A-Z][\w, ]*?)([.):;])")
_TWO = re.compile(r"(?<!\.)\.\.(?!\.)")
_SECONDS = re.compile(r"(?<![\w.])([+-]?)(\d+)(?:\.(\d+))?s\b")


def _seconds(m):
    return {"-": "−", "+": "+"}.get(m[1], "") + m[2] + ("," + m[3] if m[3] else "") + " s"


def tr(text):
    if not text:
        return ""
    for rx, to in RULES:
        text = rx.sub(to, text)
    return _TWO.sub(".", _SECONDS.sub(_seconds, _NAMES.sub(_langs, text)))


def secs(x, digits=2):
    """-0.5 -> '−0,50 s'"""
    return f"{x:+.{digits}f} s".replace("-", "−").replace(".", ",")


def plural(n, one, few, many):
    """1 plik, 2 pliki, 5 plików"""
    return f"{n} " + (one if n == 1 else few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many)


def size(b):
    return (f"{b / 1e9:.1f} GB" if b >= 1e9 else f"{b / 1e6:.0f} MB" if b >= 1e7 or not b else f"{b / 1e6:.1f} MB").replace(".", ",")


def ago(ts):
    if not ts:
        return "nigdy"
    d = int(time.time() - ts)
    before, after = ("za ", "") if d < 0 else ("", " temu")
    d = abs(d)
    if d < 60:
        return "za chwilę" if before else "przed chwilą"
    n = f"{d // 60} min" if d < 3600 else f"{d // 3600} godz." if d < 86400 else plural(d // 86400, "dzień", "dni", "dni")
    return before + n + after


def when(ts):
    if not ts:
        return ""
    t, today = datetime.fromtimestamp(ts), datetime.now().date()
    day = {today: "dzisiaj", today - timedelta(days=1): "wczoraj"}.get(t.date())
    return f"{day or t.strftime('%d.%m' if t.year == today.year else '%d.%m.%Y')}, {t.strftime('%H:%M')}"


_SHOWN = {True: "tak", False: "nie", "": "puste", None: "puste", "enabled": "zawsze", "disabled_for_local": "poza siecią lokalną",
          "forms": "formularz", "basic": "okno przeglądarki", "external": "reverse proxy"}


def value(key, v):
    """A setting's value, in words."""
    if key in ("subtitle_language", "second_language", "more_languages"):
        return ", ".join(languages.polish(c) for c in ([v] if isinstance(v, str) else v or []) if c) or "brak"
    if key == "check_days":
        return ", ".join(("pn", "wt", "śr", "cz", "pt", "so", "nd")[d] for d in v or [] if d in range(7)) or "brak"
    if key == "notify_events":
        return ", ".join(EVENTS.get(e, e).lower() for e in v or []) or "niczym"
    if isinstance(v, (bool, str, type(None))):
        return _SHOWN.get(v, v)
    return str(v).replace(".", ",")
