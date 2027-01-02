"""The user manual: what every button and every setting does, in English and Polish. The page /help and the files docs/MANUAL.md and
docs/INSTRUKCJA.md (tools/build_manual.py) are both made from here, so they can't say different things.

Adding a button: a Button(...) in its chapter below, with the English label exactly as in the template, _('Fix'), and where it leads (the address
in data-post or data-bulk, its #id, or its data- attribute). Adding a setting: a Setting(...) with its key, the English label and the default.
Then run tools/build_manual.py. tests/test_help.py says what is missing, and what is described but no longer there.

Every text is a pair: (English, Polish). It may use **bold**, `code`, [links](#b-fix), lists ("- " or "1. "), tables ("| ") and "### " headings
({#name} after one gives it an address). Names of buttons and pages stand in quotation marks, just as the page shows them."""
import re
from dataclasses import dataclass
from functools import lru_cache

from . import features, i18n


@dataclass(frozen=True)
class Button:
    key: str
    labels: tuple           # the keys of its texts, as in the templates; () if it only has numbers or a picture
    at: tuple               # where it leads: see actions() in tests/test_help.py. {{ ... }} in an address is *
    does: tuple
    when: tuple
    files: tuple
    disks: tuple
    undo: tuple
    title: tuple = None     # the heading, when the labels alone don't make a good one
    feature: str = None     # a name from app/features.py: shown only when that is switched on

    anchor = property(lambda self: "b-" + self.key)


@dataclass(frozen=True)
class Setting:
    key: str
    label: str              # as on the page, in English
    default: object         # what settings.DEFAULTS has; a dictionary when the entry is about several of them; None: not kept there
    does: tuple
    how: tuple = None
    advice: tuple = None
    higher: tuple = None
    lower: tuple = None
    on: tuple = None
    off: tuple = None
    empty: tuple = None
    needs: tuple = None
    starts: tuple = None
    shown: tuple = None     # the default in words
    limits: tuple = None    # (lowest, highest) that can be saved
    names: tuple = ()       # the fields this is about, when it isn't just the key
    title: tuple = None
    feature: str = None

    anchor = property(lambda self: "s-" + self.key)


@dataclass(frozen=True)
class Variable:
    key: str
    default: str            # as in .env.example
    does: tuple


@dataclass(frozen=True)
class Group:
    title: tuple
    entries: tuple
    intro: tuple = None


@dataclass(frozen=True)
class Chapter:
    key: str
    title: tuple
    intro: tuple
    groups: tuple = ()

    anchor = property(lambda self: "ch-" + self.key)


# ------------------------------------------------------------------ sentences used many times
NO = ("No.", "Nie.")
VIDEO = ("Yes. It reads the video from the disk.", "Tak. Czyta film z dysku.")
NOTHING = ("There is nothing to undo.", "Nie ma czego cofać.")
AGAIN = ("Click it again.", "Kliknij jeszcze raz.")
UNDO = ("[“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup.",
        "[„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii.")
FIXES = ("Yes, the subtitle file. The original goes to the backup first. While dry run is on, nothing is saved: the fix goes to the [“To apply”](#ch-history) list.",
         "Tak, plik napisów. Najpierw oryginał trafia do kopii. Przy włączonym dry run nic nie jest zapisywane: poprawka trafia na listę [„Do zastosowania”](#ch-history).")
DRY_OFF = ("The button works only when dry run is off.", "Przycisk działa tylko przy wyłączonym dry run.")
FOREVER = ("**This can't be undone.**", "**Tego nie da się cofnąć.**")
NEXT = ("From the next check after you press “Save”. Results that are already there stay until the file is checked again.",
        "Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.")
SAVED = ("Right after you press “Save”.", "Od razu po kliknięciu „Zapisz”.")
CLICK = ("At once. You don't need “Save”.", "Od razu. „Zapisz” nie jest potrzebne.")
LEAVE = ("Leave the default.", "Zostaw wartość domyślną.")

# ------------------------------------------------------------------ 1
START = Chapter("start", ("Where to begin, dry run and writing", "Od czego zacząć, dry run i zapis"), (
    """Napisync checks whether subtitles appear at the same moment as the words are spoken. When they don't, it can correct their times. When it isn't sure, it asks you.

### The first file

1. In “First steps” connect Sonarr or Radarr, check the folders, and choose the languages and the working hours.
2. Open “Series” or “Movies” and choose one title you know well.
3. Press [“Check”](#b-check) next to an episode or a movie. This takes a few minutes. The top of the page shows what is being done.
4. Look at the result. The chapter [What the states mean](#ch-states) says what to do with each one.
5. When you trust the results, press [“Monitor”](#b-monitor) on the titles Napisync should look after.

### Dry run: only looking {#ch-dryrun}

A new installation has **dry run** switched on. Napisync then checks subtitles and says what it would do, but it doesn't change any file in your library, and it doesn't order anything from Bazarr. You see “Dry run” at the top of every page. When it is off, the same place says “Live”.

With dry run on, [“Fix”](#b-fix) still works out the correction and tests it. Instead of saving it, Napisync puts it on the “To apply” list in “History”. Undoing earlier changes is the one thing that is allowed to write in dry run.

### Letting it save fixes {#ch-writing}

There are two locks, and both have to be open:

- **In the .env file:** `NAPISYNC_MEDIA_MODE=rw`, then `docker compose up -d`. Without it the container can't write to the library at all.
- **In Settings:** switch off [“Dry run”](#s-dry_run) and press “Save”.

Switching dry run off doesn't change any file by itself. Fixes that wait on the “To apply” list wait on until you approve them.

### Monitor, Check, Fix: what is the difference {#ch-difference}

| What | When it works | Changes files? |
|---|---|---|
| “Monitor” | All the time, in the working hours | No |
| “Check” | Once, right after the click | No |
| “Fix” | Once, right after the click | Yes, one language of one file |
| “Fix the certain ones” | Once, right after the click | Yes, many files |
| “Fix timing without asking” | By itself, after each check of a monitored title | Yes |
| “Settle doubtful ones without asking” | By itself, once Napisync has listened to the whole film | Yes |
| “Look for better subtitles in Bazarr” | By itself, when a check says “Can't be fixed” | Yes |

- **“Monitor”** says which titles Napisync looks after. It checks their files, and later every new or changed file, in the working hours. Monitoring alone only gives results. Titles without it are left alone until you click something.
- **“Check”** measures one file now and shows the result. It doesn't correct the times. You can use it on any title, monitored or not.
- **“Fix”** corrects the times in one language of one file. It works out the correction from the measurement and tests it at other spots of the video. If the test fails, nothing is saved.
- **“Fix the certain ones”** does the same for a whole season or title, but only where the measurement leaves no doubt. The rest is counted as “To look at one by one”.
- **“Fix timing without asking”** is a switch in Settings, off at first. With it on, Napisync presses “Fix” for you in monitored titles, when the case is simple. This also happens after you press “Check” there.
- **“Settle doubtful ones without asking”** is the autopilot, a switch in Settings, off at first. When the quick check is in doubt, Napisync listens to the whole film anyway. With this switch on, it also saves the correction it found, without waiting for your click. [More about it](#s-autopilot).
- **“Look for better subtitles in Bazarr”** is a switch in Settings too, also off at first. It isn't about times. When subtitles belong to another film or episode, no shift will help, so Napisync asks Bazarr for others and keeps them only if they are in sync.

**Example.** A new episode arrives at 22:00, and its subtitles are 2 seconds late. The title is monitored, the working hours are 10-19.

- With the default settings: the next day after 10:00 the episode gets the state “Out of sync”. The file stays as it was until you press “Fix”.
- With “Fix timing without asking” on and dry run off: the next day after 10:00 the subtitles are corrected, and you find the change in “History”.
- When the title isn't monitored: nothing happens until you press “Check”.

One more switch can change files without a click: [“Remove junk codes from files”](#s-clean_codes). It is off at first, too.""",
    """Napisync sprawdza, czy napisy pojawiają się w tej samej chwili, w której padają słowa. Gdy tak nie jest, może poprawić ich czasy. Gdy nie ma pewności, pyta Ciebie.

### Pierwszy plik

1. W „Pierwszych krokach” połącz Sonarra lub Radarra, sprawdź foldery, wybierz języki i godziny pracy.
2. Otwórz „Seriale” albo „Filmy” i wybierz jeden tytuł, który dobrze znasz.
3. Kliknij [„Sprawdź”](#b-check) przy odcinku lub filmie. Trwa to kilka minut. Na górze strony widać, co jest robione.
4. Obejrzyj wynik. Rozdział [Co znaczą stany](#ch-states) mówi, co zrobić z każdym z nich.
5. Gdy zaufasz wynikom, kliknij [„Monitoruj”](#b-monitor) przy tytułach, których Napisync ma pilnować.

### Dry run: samo patrzenie {#ch-dryrun}

Nowa instalacja ma włączony **dry run**, czyli pracę na sucho. Napisync sprawdza wtedy napisy i mówi, co by zrobił, ale nie zmienia żadnego pliku w bibliotece i niczego nie zamawia w Bazarrze. Na górze każdej strony widać „Dry run”. Po wyłączeniu w tym samym miejscu jest „Live”.

Przy włączonym dry run [„Napraw”](#b-fix) nadal wylicza poprawkę i ją sprawdza. Zamiast ją zapisać, Napisync wpisuje ją na listę „Do zastosowania” w „Historii”. Jedyne, co wolno zapisać w dry run, to cofnięcie wcześniejszych zmian.

### Pozwolenie na zapis {#ch-writing}

Są dwie blokady i trzeba zdjąć obie:

- **W pliku .env:** `NAPISYNC_MEDIA_MODE=rw`, a potem `docker compose up -d`. Bez tego kontener w ogóle nie może pisać w bibliotece.
- **W Ustawieniach:** wyłącz [„Dry run”](#s-dry_run) i kliknij „Zapisz”.

Samo wyłączenie dry run nie zmienia żadnego pliku. Poprawki z listy „Do zastosowania” czekają dalej, dopóki ich nie zatwierdzisz.

### Monitoruj, Sprawdź, Napraw: czym to się różni {#ch-difference}

| Co | Kiedy działa | Zmienia pliki? |
|---|---|---|
| „Monitoruj” | Cały czas, w godzinach pracy | Nie |
| „Sprawdź” | Raz, zaraz po kliknięciu | Nie |
| „Napraw” | Raz, zaraz po kliknięciu | Tak, jeden język jednego pliku |
| „Napraw pewne” | Raz, zaraz po kliknięciu | Tak, wiele plików |
| „Naprawiaj czasy bez pytania” | Samo, po każdym sprawdzeniu monitorowanego tytułu | Tak |
| „Rozstrzygaj wątpliwe bez pytania” | Samo, gdy Napisync posłucha całego filmu | Tak |
| „Szukaj lepszych napisów w Bazarrze” | Samo, gdy sprawdzenie da wynik „Nie do naprawienia” | Tak |

- **„Monitoruj”** wskazuje tytuły, których Napisync pilnuje. W godzinach pracy sprawdza ich pliki, a później każdy nowy lub zmieniony. Samo monitorowanie daje tylko wyniki. Pozostałych tytułów Napisync nie rusza, dopóki czegoś nie klikniesz.
- **„Sprawdź”** mierzy teraz jeden plik i pokazuje wynik. Nie poprawia czasów. Działa przy każdym tytule, monitorowanym czy nie.
- **„Napraw”** poprawia czasy w jednym języku jednego pliku. Wylicza poprawkę z pomiaru i sprawdza ją w innych miejscach filmu. Jeśli kontrola się nie uda, nic nie zostanie zapisane.
- **„Napraw pewne”** robi to samo dla całego sezonu lub tytułu, ale tylko tam, gdzie pomiar nie zostawia wątpliwości. Resztę podaje jako „Do obejrzenia osobno”.
- **„Naprawiaj czasy bez pytania”** to przełącznik w Ustawieniach, na początku wyłączony. Gdy go włączysz, Napisync w monitorowanych tytułach sam robi „Napraw”, jeśli przypadek jest prosty. Dzieje się tak też po kliknięciu tam „Sprawdź”.
- **„Rozstrzygaj wątpliwe bez pytania”** to autopilot, przełącznik w Ustawieniach, na początku wyłączony. Gdy szybkie sprawdzenie nie daje pewności, Napisync i tak słucha całego filmu. Z tym przełącznikiem także zapisuje znalezioną poprawkę, bez czekania na kliknięcie. [Więcej o tym](#s-autopilot).
- **„Szukaj lepszych napisów w Bazarrze”** to też przełącznik w Ustawieniach, na początku wyłączony. Nie chodzi w nim o czasy. Gdy napisy są do innego filmu lub odcinka, żadne przesunięcie nie pomoże, więc Napisync prosi Bazarra o inne i zostawia je tylko wtedy, gdy są zgodne.

**Przykład.** O 22:00 pojawia się nowy odcinek, a jego napisy są spóźnione o 2 sekundy. Tytuł jest monitorowany, godziny pracy to 10-19.

- Przy domyślnych ustawieniach: następnego dnia po 10:00 odcinek dostaje stan „Rozjechane”. Plik zostaje bez zmian, dopóki nie klikniesz „Napraw”.
- Przy włączonym „Naprawiaj czasy bez pytania” i wyłączonym dry run: następnego dnia po 10:00 napisy są poprawione, a zmianę widać w „Historii”.
- Gdy tytuł nie jest monitorowany: nic się nie dzieje, dopóki nie klikniesz „Sprawdź”.

Pliki bez kliknięcia może zmieniać jeszcze jeden przełącznik: [„Usuwaj śmieciowe kody z plików”](#s-clean_codes). Na początku też jest wyłączony."""), (
    Group(("Buttons of the first steps", "Przyciski pierwszych kroków"), (
        Button("next", ("step|Next",), ("#next",),
               ("Saves what you entered on this step and opens the next one. On the first step it tries the connections, and saves them only if they work.",
                "Zapisuje to, co wpisano w tym kroku, i otwiera następny. W pierwszym kroku próbuje się połączyć i zapisuje dane tylko wtedy, gdy połączenie działa."),
               ("On each step except the last one. You can open the first steps again at any time at the address `/welcome`.", "W każdym kroku poza ostatnim. Pierwsze kroki możesz otworzyć ponownie w dowolnej chwili pod adresem `/welcome`."),
               NO, NO, ("Go back a step, or change it in Settings.", "Wróć o krok albo zmień to w Ustawieniach.")),
        Button("back", ("Back",), ("?step=*",),
               ("Opens the step before this one. What you typed here without pressing “Next” is lost.", "Otwiera poprzedni krok. To, co wpisano tutaj bez kliknięcia „Dalej”, przepada."),
               ("From the second step on.", "Od drugiego kroku."), NO, NO, NOTHING),
        Button("folders-again", ("Check again",), ("#again",),
               ("Looks again whether Napisync can see the main folders of Sonarr and Radarr, with the paths you typed below. It doesn't save the paths: “Next” does.",
                "Sprawdza jeszcze raz, czy Napisync widzi główne foldery Sonarra i Radarra, ze ścieżkami wpisanymi poniżej. Ścieżek nie zapisuje: robi to „Dalej”."),
               ("On the “Folders” step.", "W kroku „Foldery”."), NO, ("Yes. It opens the main folders.", "Tak. Otwiera główne foldery."), NOTHING),
        Button("first-title", ("Choose a movie", "Choose a series", "Connect Sonarr or Radarr"), ("/movies", "/series", "?step=connect"),
               ("Opens the list of movies or series, so that you can choose the first title. Without a connection it leads back to the first step.",
                "Otwiera listę filmów lub seriali, żeby wybrać pierwszy tytuł. Gdy nic nie jest połączone, prowadzi do pierwszego kroku."),
               ("On the last step.", "W ostatnim kroku."), NO, NO, NOTHING),
    )),
))

# ------------------------------------------------------------------ 2
STATES = Chapter("states", ("What the states mean", "Co znaczą stany"), (
    """Each language of a file has a state of its own, so the Polish subtitles can be in sync while the English ones are off.

### How Napisync measures {#ch-measuring}

It listens to a few spots of the video, 5 to start with. When people speak the language of the subtitles, it writes down the words and compares when each was said with when the line appears. When the languages differ, it compares when somebody talks with when a line is on the screen. Subtitles in two languages are also compared with each other.

A few spots are a sample. When they leave a doubt, Napisync listens to the whole film once and compares every line. This happens in monitored titles, in the working hours, after the other checks. What was heard is kept, so other subtitles for the same film can be compared without reading it again. This is a [setting](#s-listen_whole), and it is on at first.

“In sync” means: at most 0.3 seconds late and at most 0.7 seconds early. You can change both numbers in [Settings](#s-accept_late).

### Good

- **“In sync”**: the lines appear when the words are spoken. There is nothing to do. You see the same state after you say yourself that the subtitles match, or accept them [with the slider](#ch-slider).
- **“Fixed”**: Napisync corrected the times, or you shifted them. Watch a moment with [“Before and after”](#b-before-after). After the next check the state changes to “In sync”.
- **“Replaced by Bazarr”**: other subtitles came through Bazarr, and they fit.
- **“From a disc, counted as good”**: picture subtitles from a Blu-ray or DVD. They were made for this very video, so Napisync trusts them, although it couldn't confirm their times. There is a [setting](#s-trust_disc_subs) for this.

### To do

- **“Out of sync”**: the text seems right, the times are not. Press [“Fix”](#b-fix). If there is a note that the correction didn't check out, or if you have doubts, first choose “Listen and shift” in “More”.
- **“Can't be fixed”**: a change of times won't help. The subtitles belong to another film or episode, they are pictures with wrong times, or Bazarr had nothing better. Now and then it's the video that is another film: when its length is far from what Radarr says, the page of the title tells you. Choose others: [“Look in Bazarr”](#b-bazarr) or [“Other subtitles”](#b-other). If you think it's a mistake, listen first.
- **“No subtitles”**: there are no subtitles in this language next to the video or inside it. Press “Look in Bazarr”. If the file is there, check its name: it has to begin like the name of the video, for example `Movie.mkv` and `Movie.en.srt`.
- **“Needs review”**: Napisync isn't sure. The sentence next to the state says why, for example that too little is said in the film. Press [“Review”](#b-review), watch a few clips and decide.
- **“Picture subtitles only”**: the subtitles are pictures, so there is no text to compare and nothing Napisync could correct. Watch them in your player. If they are off, look for others in Bazarr.
- **“Error”**: the check wasn't possible, for example because the file can't be read or isn't there. The sentence next to it says why. Put that right and press “Check”.

### In progress

- **“Bazarr is looking”**: the order to Bazarr waits in the queue or is being carried out.
- **“Waiting for Bazarr”**: the downloads for today are used up, or Bazarr doesn't answer. Napisync tries again by itself.
- **“Not checked”**: nobody has measured this file yet, or it has changed. A monitored title gets checked by itself, for others press “Check”.

### Left alone

- **“Ignored”**: you said so, or you undid a change. Napisync doesn't touch these subtitles until you press “Check” or “Check again from now on”.
- **“Not applicable”**: subtitles aren't needed, because the film is in your own language. Which one that is you choose under [“Audio that needs no subtitles”](#s-home_language). You also see it when hardly anything is said in the film, so there is nothing to measure by.

### Colours and the menu

Green is good, orange needs something done, blue needs a look, red is an error, grey says nothing. In the menu “Out of sync” also counts “Can't be fixed”, and “Needs review” also counts “Picture subtitles only” and “Error”. “Being replaced” is about files for which Bazarr is looking for something.""",
    """Każdy język pliku ma swój własny stan, więc polskie napisy mogą być zgodne, a angielskie nie.

### Jak Napisync mierzy {#ch-measuring}

Słucha filmu w kilku miejscach, na początek w 5. Gdy aktorzy mówią w języku napisów, zapisuje słowa i porównuje, kiedy każde padło, a kiedy pojawia się linia. Gdy języki są różne, porównuje, kiedy ktoś mówi, a kiedy na ekranie jest linia. Napisy w dwóch językach porównuje też ze sobą.

Kilka miejsc to próbka. Gdy zostawiają wątpliwość, Napisync raz słucha całego filmu i porównuje każdą linię. Robi to w monitorowanych tytułach, w godzinach pracy, po pozostałych sprawdzeniach. To, co usłyszał, zostaje zapamiętane, więc inne napisy do tego samego filmu porówna bez ponownego czytania go z dysku. Jest na to [ustawienie](#s-listen_whole), na początku włączone.

„Zgodne” oznacza: spóźnione najwyżej o 0,3 sekundy i zbyt wczesne najwyżej o 0,7 sekundy. Obie liczby możesz zmienić w [Ustawieniach](#s-accept_late).

### Dobrze

- **„Zgodne”**: linie pojawiają się wtedy, gdy padają słowa. Nic nie trzeba robić. Ten sam stan widać po Twoim potwierdzeniu, że napisy pasują, albo po akceptacji [suwakiem](#ch-slider).
- **„Naprawione”**: Napisync poprawił czasy albo zostały przesunięte ręcznie. Obejrzyj chwilę filmu przez [„Przed i po”](#b-before-after). Po następnym sprawdzeniu stan zmieni się na „Zgodne”.
- **„Podmienione przez Bazarra”**: inne napisy przyszły przez Bazarra i pasują.
- **„Z płyty, uznane za dobre”**: napisy obrazkowe z Blu-ray lub DVD. Powstały do tego właśnie filmu, więc Napisync im ufa, choć nie mógł potwierdzić ich czasów. Jest na to [ustawienie](#s-trust_disc_subs).

### Do zrobienia

- **„Rozjechane”**: tekst wygląda na właściwy, czasy nie. Kliknij [„Napraw”](#b-fix). Jeśli obok jest uwaga, że poprawka nie przeszła kontroli, albo masz wątpliwości, wybierz najpierw „Posłuchaj i przesuń” w „Więcej”.
- **„Nie do naprawienia”**: zmiana czasów nie pomoże. Napisy są do innego filmu lub odcinka, są obrazkami ze złymi czasami albo Bazarr nie miał nic lepszego. Czasem to wideo jest innym filmem: gdy jego długość mocno odbiega od tej z Radarra, mówi o tym strona tytułu. Wybierz inne: [„Poszukaj w Bazarrze”](#b-bazarr) lub [„Inne napisy”](#b-other). Jeśli myślisz, że to pomyłka, najpierw posłuchaj.
- **„Brak napisów”**: nie ma napisów w tym języku obok filmu ani w środku. Kliknij „Poszukaj w Bazarrze”. Jeśli plik jest, sprawdź jego nazwę: musi zaczynać się tak samo jak nazwa filmu, na przykład `Film.mkv` i `Film.pl.srt`.
- **„Do oceny”**: Napisync nie ma pewności. Zdanie obok stanu mówi dlaczego, na przykład że w filmie za mało mówią. Kliknij [„Oceń”](#b-review), obejrzyj kilka klipów i zdecyduj.
- **„Tylko obrazkowe”**: napisy są obrazkami, więc nie ma tekstu do porównania ani niczego, co Napisync mógłby poprawić. Obejrzyj je w odtwarzaczu. Jeśli nie pasują, poszukaj innych w Bazarrze.
- **„Błąd”**: sprawdzenie się nie udało, na przykład pliku nie da się odczytać albo go nie ma. Zdanie obok mówi dlaczego. Usuń przyczynę i kliknij „Sprawdź”.

### W toku

- **„Bazarr szuka”**: zlecenie dla Bazarra czeka w kolejce albo jest wykonywane.
- **„Czeka na Bazarra”**: dzisiejsze pobrania są zużyte albo Bazarr nie odpowiada. Napisync spróbuje ponownie sam.
- **„Niesprawdzone”**: tego pliku nikt jeszcze nie zmierzył albo się zmienił. Monitorowany tytuł zostanie sprawdzony sam, przy innych kliknij „Sprawdź”.

### Zostawione w spokoju

- **„Ignorowane”**: tak wybrano albo cofnięto zmianę. Napisync nie rusza tych napisów, dopóki nie klikniesz „Sprawdź” albo „Sprawdzaj znowu”.
- **„Nie dotyczy”**: napisy nie są potrzebne, bo film jest w Twoim języku. Który to język, wybierasz w [„Dźwięk, który nie wymaga napisów”](#s-home_language). Widać go też, gdy w filmie prawie nikt nic nie mówi i nie ma z czym porównać napisów.

### Kolory i menu

Zielony to dobrze, pomarańczowy wymaga działania, niebieski wymaga obejrzenia, czerwony to błąd, szary nic nie mówi. W menu „Rozjechane” liczą też „Nie do naprawienia”, a „Do oceny” liczą też „Tylko obrazkowe” i „Błąd”. „W trakcie podmiany” to pliki, dla których Bazarr czegoś szuka."""))

# ------------------------------------------------------------------ 3
LIBRARY = Chapter("library", ("The list of series and movies, choosing many", "Lista seriali i filmów, zaznaczanie wielu"), (
    """“Series” come from Sonarr and “Movies” from Radarr. Each cover has a line for every language: what is wrong, or for example “8 of 8” when all is well. A bookmark in the corner means that the title is monitored. “Fixed, have a look” means that Napisync changed something you haven't approved yet.

Above the list you can search, sort, and show only monitored titles or only one state. Three of the filters aren't states: “CC in the picture” ([chapter](#ch-cc)), “Good ones swapped” ([“Guard”](#b-guard)) and “Notes about the text”. A note is a hint, for example that some lines aren't translated or that the letters are broken. Nothing is changed because of it.

### Many titles at once

Press “Select”, click the covers, and a bar with buttons appears. In the “List” view there are boxes next to the titles all the time. With the buttons that check or look, a choice of up to 10 titles runs right away, and a bigger one waits for the working hours.""",
    """„Seriale” pochodzą z Sonarra, a „Filmy” z Radarra. Każda okładka ma linię dla każdego języka: co jest nie tak albo na przykład „8 z 8”, gdy wszystko jest dobrze. Zakładka w rogu oznacza, że tytuł jest monitorowany. „Naprawione, obejrzyj” oznacza, że Napisync zmienił coś, czego jeszcze nie zatwierdzono.

Nad listą możesz szukać, sortować i pokazać tylko monitorowane tytuły albo tylko jeden stan. Trzy filtry nie są stanami: „CC w obrazie” ([rozdział](#ch-cc)), „Podmienione” ([„Pilnuj”](#b-guard)) i „Uwagi do treści”. Uwaga to wskazówka, na przykład że część linii nie jest przetłumaczona albo litery są uszkodzone. Nic się z jej powodu nie zmienia.

### Wiele tytułów naraz

Kliknij „Zaznacz”, a potem okładki. Pojawi się pasek z przyciskami. W widoku „Lista” pola wyboru są przy tytułach cały czas. Przyciski, które sprawdzają lub szukają, dla najwyżej 10 tytułów działają od razu, a dla większej liczby czekają na godziny pracy."""), (
    Group(("Above the list", "Nad listą"), (
        Button("sync", ("Sync",), ("/api/scan",),
               ("Gets the current list of titles from Sonarr and Radarr at once. A scan of the files of monitored titles joins the queue. It looks for new and changed files and has them checked.",
                "Od razu pobiera aktualną listę tytułów z Sonarra i Radarra. Do kolejki trafia skan plików monitorowanych tytułów. Szuka on nowych i zmienionych plików i zleca ich sprawdzenie."),
               ("Always, above the list.", "Zawsze, nad listą."), NO,
               ("The list of titles: no. The scan: yes, so it waits for the working hours.", "Lista tytułów: nie. Skan: tak, dlatego czeka na godziny pracy."), NOTHING),
        Button("check-library", ("Check everything",), ("/api/library/check",),
               ("Has every file of every title on the list checked once, also of titles that aren't monitored. If you have searched or filtered, only the titles shown. Files that haven't changed since they were measured are left out, and so are those you ignore. The first time a big library takes days: each file needs a few minutes.",
                "Zleca jednorazowe sprawdzenie każdego pliku każdego tytułu z listy, także niemonitorowanych. Jeśli coś wyszukano lub włączono filtr, tylko pokazanych tytułów. Duża biblioteka zajmie za pierwszym razem całe dni: każdy plik to kilka minut. Ignorowane pliki są pomijane, tak samo jak te, które nie zmieniły się od ostatniego pomiaru."),
               ("Always, above the list. It is greyed out when the list is empty.", "Zawsze, nad listą. Jest szary, gdy lista jest pusta."),
               ("Checking alone: no. In monitored titles the switches from Settings still apply, for example “Fix timing without asking”.", "Samo sprawdzanie: nie. W monitorowanych tytułach nadal działają przełączniki z Ustawień, na przykład „Naprawiaj czasy bez pytania”."),
               ("Yes, but it works only in the working hours.", "Tak, ale pracuje tylko w godzinach pracy."),
               ("Remove the group from the queue on “Tasks”. Results that are there already stay.", "Usuń grupę z kolejki na stronie „Zadania”. Wyniki, które już są, zostają.")),
        Button("select", ("Select", "Done selecting"), ("data-select-mode",),
               ("Switches choosing on and off. While it's on, a click on a cover selects the title instead of opening it. On the page of a series a box shows next to every season and episode; the one of a season selects all its episodes.", "Włącza i wyłącza zaznaczanie. Gdy jest włączone, kliknięcie okładki zaznacza tytuł, zamiast go otwierać. Na stronie serialu przy każdym sezonie i odcinku pojawia się pole, a pole sezonu zaznacza wszystkie jego odcinki."),
               ("Always, above the list, and on the page of a series above the seasons. While you're choosing, the button says “Done selecting”.", "Zawsze, nad listą, a na stronie serialu nad sezonami. W trakcie zaznaczania na przycisku jest „Zakończ”."), NO, NO, NOTHING),
        Button("filter", (), ("a:library.html",),
               ("Shows only the titles with this state. The number says how many there are. A title counts when at least one of its files has the state.", "Pokazuje tylko tytuły z tym stanem. Liczba mówi, ile ich jest. Tytuł się liczy, gdy ma ten stan choć jeden jego plik."),
               ("Under the search field. On a phone it's a list to choose from.", "Pod polem wyszukiwania. Na telefonie to lista do wyboru."), NO, NO,
               ("Choose “All”.", "Wybierz „Wszystkie”."), title=("The filters, for example “Out of sync 3”", "Filtry, na przykład „Rozjechane 3”")),
    )),
    Group(("The bar for selected titles", "Pasek zaznaczonych tytułów"), (
        Button("select-all", ("Select all {items}", "Clear"), ("data-select-all", "data-select-none"),
               ("Selects all the titles shown, or none.", "Zaznacza wszystkie pokazane tytuły albo żaden."),
               ("In the bar that appears while you're choosing.", "Na pasku, który pojawia się przy zaznaczaniu."), NO, NO, NOTHING),
        Button("monitor", ("Monitor", "Monitored", "Don't monitor"), ("/api/items/enable", "/api/items/disable", "/api/items/*"),
               ("“Monitor” hands the title over to Napisync: it checks all its files in the working hours, and later every new or changed one. “Monitored” shows that this is on, and a click on it switches it off. “Don't monitor” does the same for all selected titles. The results stay.",
                "„Monitoruj” oddaje tytuł pod opiekę Napisync: w godzinach pracy sprawdzi on wszystkie pliki, a później każdy nowy lub zmieniony. „Monitorowane” pokazuje, że to jest włączone, a kliknięcie wyłącza. „Nie monitoruj” robi to samo dla wszystkich zaznaczonych tytułów. Wyniki zostają."),
               ("On the page of a title, in the bar for selected titles, and as a bookmark in the “List” view.", "Na stronie tytułu, na pasku zaznaczonych tytułów i jako zakładka w widoku „Lista”."),
               ("Not by itself. But only in monitored titles do “Fix timing without asking”, “Settle doubtful ones without asking”, “Look for better subtitles in Bazarr” and “Remove junk codes from files” work, if you have switched them on.",
                "Samo nie. Ale tylko w monitorowanych tytułach działają „Naprawiaj czasy bez pytania”, „Rozstrzygaj wątpliwe bez pytania”, „Szukaj lepszych napisów w Bazarrze” i „Usuwaj śmieciowe kody z plików”, jeśli je włączono."),
               ("“Monitor” does: it looks right away which files are there. The measuring itself waits for the working hours.", "„Monitoruj” tak: od razu sprawdza, jakie pliki są na dysku. Samo mierzenie czeka na godziny pracy."), AGAIN),
        Button("check-selected", ("Check again",), ("/api/items/check",),
               ("Checks the files of the selected titles that are new or have changed since they were measured. Files you ignored are checked again, too.", "Sprawdza te pliki zaznaczonych tytułów, które są nowe albo zmieniły się od ostatniego pomiaru. Sprawdza też pliki, które były ignorowane."),
               ("In the bar for selected titles.", "Na pasku zaznaczonych tytułów."), ("Just like [“Check”](#b-check).", "Tak samo jak [„Sprawdź”](#b-check)."),
               ("Yes. Up to 10 titles right away, more in the working hours.", "Tak. Do 10 tytułów od razu, więcej w godzinach pracy."), ("Remove the jobs on “Tasks”.", "Usuń zadania na stronie „Zadania”.")),
        Button("fix-selected", ("Fix", "All languages", "Only {lang}"), ("/api/items/fix", "summary"),
               ("Works like [“Fix the certain ones”](#b-fix-sure) for all selected titles: only files where the measurement leaves no doubt. With several languages you choose all of them or one. Afterwards a message says how many are left to look at one by one.",
                "Działa jak [„Napraw pewne”](#b-fix-sure) dla wszystkich zaznaczonych tytułów: tylko pliki, w których pomiar nie zostawia wątpliwości. Przy kilku językach wybierasz wszystkie albo jeden. Potem komunikat mówi, ile zostało do obejrzenia osobno."),
               ("In the bar for selected titles.", "Na pasku zaznaczonych tytułów."), FIXES, VIDEO, ("“Undo the whole batch” in History.", "„Cofnij całą partię” w Historii.")),
        Button("bazarr-selected", ("Look in Bazarr",), ("/api/items/bazarr",),
               ("Looks for other subtitles in the selected titles, only for the languages that have none, can't be fixed or are pictures. How the search goes: [“Look in Bazarr”](#b-bazarr).",
                "Szuka innych napisów w zaznaczonych tytułach, tylko dla języków, w których ich brakuje, nie da się ich naprawić albo są obrazkami. Jak przebiega szukanie: [„Poszukaj w Bazarrze”](#b-bazarr)."),
               ("In the bar for selected titles, when Bazarr is connected.", "Na pasku zaznaczonych tytułów, gdy Bazarr jest połączony."),
               ("Yes, when something fits. The original goes to the backup. " + DRY_OFF[0], "Tak, gdy coś pasuje. Oryginał trafia do kopii. " + DRY_OFF[1]), VIDEO,
               (UNDO[0] + " An entry on Bazarr's blacklist stays.", UNDO[1] + " Wpis na czarnej liście Bazarra zostaje.")),
    )),
))

# ------------------------------------------------------------------ 4
TITLE = Chapter("title", ("The page of a title: series, season, episode, “More”", "Strona tytułu: serial, sezon, odcinek, „Więcej”"), (
    """At the top are the buttons for the whole title. Each season has the same buttons for its own episodes. Below, every file has one “Check” button and a row for each language: the state, a sentence that explains it, and what you can do.

What you click here runs right away, also outside the working hours and while the background work is paused. One job runs at a time, so when something is already running, yours waits for it to finish.

Two or more subtitle files in one language are listed separately, because your player may pick any of them. “Another file” is the one Napisync doesn't use.

“Measurement details” shows every spot that was measured. “Difference” with a plus means that the subtitles are late there, with a minus that they are early.""",
    """Na górze są przyciski dla całego tytułu. Każdy sezon ma takie same przyciski dla swoich odcinków. Niżej każdy plik ma jeden przycisk „Sprawdź” i wiersz dla każdego języka: stan, zdanie, które go wyjaśnia, i to, co możesz zrobić.

To, co tu klikniesz, rusza od razu, także poza godzinami pracy i przy wstrzymanej pracy w tle. Naraz działa jedno zadanie, więc jeśli coś już trwa, Twoje poczeka na koniec tamtego.

Gdy w jednym języku są dwa pliki napisów lub więcej, każdy jest pokazany osobno, bo odtwarzacz może wybrać dowolny. „Kolejny plik” to ten, którego Napisync nie używa.

„Szczegóły pomiaru” pokazują każde zmierzone miejsce. „Różnica” z plusem oznacza, że napisy są tam spóźnione, a z minusem, że są za wcześnie."""), (
    Group(("Whole title and season", "Cały tytuł i sezon"), (
        Button("check-title", ("Check everything", "Check the movie", "Check the whole season"), ("/api/items/check",),
               ("""Checks the files of the title or the season one after another, but only those that need it: new ones, those whose video or subtitles have changed since the last measurement, and all of them after you change a setting of the measuring. The page then says how many were left out.

Measuring a whole season takes hours, going through one that hasn't changed takes seconds. Files you ignored are checked again, too. “Check the movie” always measures.""",
                """Sprawdza po kolei pliki tytułu lub sezonu, ale tylko te, które tego wymagają: nowe, takie, w których od ostatniego pomiaru zmienił się film albo napisy, a po zmianie ustawień pomiaru wszystkie. Strona mówi potem, ile pominięto.

Pomiar całego sezonu to kilka godzin, a przejrzenie sezonu bez zmian kilka sekund. Sprawdza też pliki, które były ignorowane. „Sprawdź film” zawsze mierzy."""),
               ("At the top of the page (“Check everything” or “Check the movie”) and in every season (“Check the whole season”).", "Na górze strony („Sprawdź wszystko” albo „Sprawdź film”) i w każdym sezonie („Sprawdź cały sezon”)."),
               ("Just like [“Check”](#b-check).", "Tak samo jak [„Sprawdź”](#b-check)."), VIDEO,
               ("Remove the jobs on “Tasks”. Results that are there already stay.", "Usuń zadania na stronie „Zadania”. Wyniki, które już są, zostają.")),
        Button("check-scratch", ("Check from scratch",), ("/api/items/check",),
               ("Measures all files of the title or the season again, also those that haven't changed. You rarely need it: when you don't trust the results, for example. Subtitles you rated yourself keep your verdict.",
                "Mierzy od nowa wszystkie pliki tytułu lub sezonu, także te bez zmian. Rzadko jest potrzebne, na przykład gdy nie ufasz wynikom. Napisy ocenione przez Ciebie zachowują tę ocenę."),
               ("On the page of a series, next to “Check everything” and “Check the whole season”.", "Na stronie serialu, obok „Sprawdź wszystko” i „Sprawdź cały sezon”."),
               ("Just like [“Check”](#b-check).", "Tak samo jak [„Sprawdź”](#b-check)."), VIDEO,
               ("Remove the jobs on “Tasks”.", "Usuń zadania na stronie „Zadania”.")),
        Button("check-episodes", ("Check the selected",), ("/api/files/check",),
               ("Checks the selected episodes that are new or have changed since they were measured. The others are left out. Episodes you ignored are checked again, too. To measure an episode in any case, press “Check” next to it.",
                "Sprawdza te zaznaczone odcinki, które są nowe albo zmieniły się od ostatniego pomiaru. Pozostałe pomija. Sprawdza też odcinki, które były ignorowane. Żeby zmierzyć odcinek mimo wszystko, kliknij przy nim „Sprawdź”."),
               ("In the bar for selected episodes.", "Na pasku zaznaczonych odcinków."), ("Just like [“Check”](#b-check).", "Tak samo jak [„Sprawdź”](#b-check)."), VIDEO,
               ("Remove the jobs on “Tasks”.", "Usuń zadania na stronie „Zadania”.")),
        Button("fix-episodes", ("Fix the selected",), ("/api/files/fix", "summary"),
               ("""Finds out which of the selected episodes need a correction, and corrects those:

- subtitles that are certainly out of sync are corrected,
- episodes that haven't been measured yet are measured first, and corrected if the result leaves no doubt,
- subtitles in sync stay as they are,
- the doubtful ones stay as they are, and a message says how many of those already measured there are.

With several languages you choose all of them or one.""",
                """Ustala, które z zaznaczonych odcinków trzeba poprawić, i poprawia je:

- napisy, które na pewno są rozjechane, są poprawiane,
- odcinki jeszcze niezmierzone są najpierw mierzone, a poprawiane, jeśli wynik nie zostawia wątpliwości,
- zgodne zostają bez zmian,
- niepewne zostają bez zmian, a komunikat podaje, ile ich jest wśród już zmierzonych.

Przy kilku językach wybierasz wszystkie albo jeden."""),
               ("In the bar for selected episodes.", "Na pasku zaznaczonych odcinków."), ("Yes, the files of subtitles that are certainly out of sync. In dry run the fixes only go to the “To apply” list.", "Tak, pliki napisów, które na pewno są rozjechane. W trybie dry run poprawki trafiają tylko na listę „Do zastosowania”."), VIDEO,
               ("“Undo” in “History”, also for all of them at once.", "„Cofnij” w „Historii”, także dla wszystkich naraz.")),
        Button("fix-sure", ("Fix the certain ones ({fix})", "All languages", "Only {lang}"), ("/api/files/fix", "summary"),
               ("""Corrects the times in all the files where the measurement leaves no doubt. The number says how many files that is. When more than one language has such files, a list opens: all languages, or only one. The languages you don't choose stay as they are.

A case is certain when words were heard (or the subtitles were compared with ones in another language whose words were heard), at least 4 spots agree, and the error is simple: the same shift of at most 30 seconds everywhere, or a known mistake in the frame rate. Subtitles made for another cut of the film, where the shift jumps, count only when Napisync has [listened to the whole film](#s-listen_whole) and its correction passed the test there.

The correction is tested at other spots, just as with “Fix”.""",
                """Poprawia czasy we wszystkich plikach, w których pomiar nie zostawia wątpliwości. Liczba mówi, ile jest takich plików. Gdy są w więcej niż jednym języku, otwiera się lista: wszystkie języki albo tylko jeden. Języki, których nie wybierzesz, zostają bez zmian.

Przypadek jest pewny, gdy usłyszano słowa (albo napisy porównano z napisami w innym języku, których słowa usłyszano), zgadzają się co najmniej 4 miejsca, a błąd jest prosty: wszędzie to samo przesunięcie, najwyżej o 30 sekund, albo znana pomyłka w liczbie klatek. Napisy do innej wersji filmu, w których przesunięcie skacze, liczą się tylko wtedy, gdy Napisync [posłuchał całego filmu](#s-listen_whole), a poprawka przeszła tam kontrolę.

Poprawka jest sprawdzana w innych miejscach, tak samo jak przy „Napraw”."""),
               ("When there is at least one such file. The others are counted next to it as “To look at one by one”: open them, listen, and use “Fix” there.", "Gdy jest choć jeden taki plik. Pozostałe są policzone obok jako „Do obejrzenia osobno”: otwórz je, posłuchaj i użyj „Napraw” przy nich."),
               FIXES, VIDEO, ("“Undo the whole batch” in History, or one file at a time.", "„Cofnij całą partię” w Historii albo pojedynczo przy każdym pliku.")),
        Button("bazarr-many", ("Look in Bazarr ({gen})",), ("/api/files/bazarr",),
               ("""Asks Bazarr for other subtitles for all files that have a language without subtitles, one that can't be fixed, or only picture subtitles. How the search goes: [“Look in Bazarr”](#b-bazarr).

Languages of these files that are “Out of sync” or “Needs review” are left as they are.""",
                """Prosi Bazarra o inne napisy dla wszystkich plików, w których jakiś język nie ma napisów, nie da się ich naprawić albo są tylko obrazkowe. Jak przebiega szukanie: [„Poszukaj w Bazarrze”](#b-bazarr).

Języki tych plików w stanie „Rozjechane” albo „Do oceny” zostają bez zmian."""),
               ("When there are such files and Bazarr is connected.", "Gdy są takie pliki, a Bazarr jest połączony."),
               ("Yes, when something fits. The original goes to the backup. " + DRY_OFF[0], "Tak, gdy coś pasuje. Oryginał trafia do kopii. " + DRY_OFF[1]), VIDEO,
               (UNDO[0] + " An entry on Bazarr's blacklist stays.", UNDO[1] + " Wpis na czarnej liście Bazarra zostaje.")),
        Button("human-many", ("Look for human translations ({n})",), ("/api/files/human",),
               ("Puts all the machine translations of this season or title on a list and looks in Bazarr for subtitles written by people. As many as today's downloads allow go first, the rest on the next days. See [“Look for a human translation”](#b-human).",
                "Wpisuje wszystkie tłumaczenia maszynowe z tego sezonu lub tytułu na listę i szuka w Bazarrze napisów przetłumaczonych przez ludzi. Najpierw tyle, na ile pozwala dzisiejszy limit pobrań, reszta w następnych dniach. Zobacz [„Szukaj ludzkiego tłumaczenia”](#b-human)."),
               ("When there are machine translations and Bazarr is connected.", "Gdy są tłumaczenia maszynowe, a Bazarr jest połączony."),
               ("Yes, where a human translation fits. Elsewhere the present subtitles stay. " + DRY_OFF[0], "Tak, tam, gdzie pasuje ludzkie tłumaczenie. Gdzie indziej zostają obecne napisy. " + DRY_OFF[1]), VIDEO,
               ("[“Delete all”](#b-human-clear) on “Tasks” stops the search. " + UNDO[0], "[„Usuń wszystkie”](#b-human-clear) na stronie „Zadania” przerywa szukanie. " + UNDO[1])),
        Button("expand", ("Expand all", "Collapse all"), ("data-toggle-all",),
               ("Opens or closes all seasons on the page. In this manual it opens all descriptions.", "Otwiera albo zamyka wszystkie sezony na stronie. W tej instrukcji otwiera wszystkie opisy."),
               ("When there is more than one season.", "Gdy jest więcej niż jeden sezon."), NO, NO, NOTHING),
    )),
    Group(("One episode or movie", "Jeden odcinek lub film"), (
        Button("check", ("Check",), ("/api/files/check",),
               ("""Measures this file now and shows the result. It always looks at all languages, because it compares them with each other. It also looks for [CC in the picture](#ch-cc).

A few minutes is normal. Subtitles you have rated yourself keep your verdict, as long as the files don't change. Ignored subtitles are checked again.""",
                """Mierzy teraz ten plik i pokazuje wynik. Zawsze sprawdza wszystkie języki, bo porównuje je ze sobą. Szuka też [CC w obrazie](#ch-cc).

Kilka minut to normalny czas. Napisy ocenione przez Ciebie zachowują tę ocenę, dopóki pliki się nie zmienią. Ignorowane napisy są sprawdzane ponownie."""),
               ("Next to every episode and movie file.", "Przy każdym odcinku i pliku filmu."),
               ("Not by itself. In a monitored title with dry run off, the switches you have turned on in Settings apply after the check: “Fix timing without asking”, “Settle doubtful ones without asking”, “Look for better subtitles in Bazarr”, “Remove junk codes from files”. In a title that isn't monitored it only reports.",
                "Samo nie. W monitorowanym tytule, przy wyłączonym dry run, po sprawdzeniu działają przełączniki włączone w Ustawieniach: „Naprawiaj czasy bez pytania”, „Rozstrzygaj wątpliwe bez pytania”, „Szukaj lepszych napisów w Bazarrze”, „Usuwaj śmieciowe kody z plików”. W tytule niemonitorowanym tylko podaje wynik."),
               VIDEO, NOTHING),
        Button("fix", ("Fix",), ("/api/files/fix",),
               ("""Corrects the times in this one language. The words stay as they are.

1. Napisync takes the last measurement. If the file or a setting has changed since then, or a correction was refused before, it measures again.
2. It works out the correction: a shift, a stretch (when the frame rate was wrong), or different shifts for different parts of the film. A wrong speed and different parts at once can be corrected when there are subtitles in another language that are in sync, or after Napisync has [listened to the whole film](#s-listen_whole).
3. It listens at other spots to see whether the corrected subtitles fit and are clearly better than before. After listening to the whole film this isn't needed: the correction was already tried on lines all over it.
4. Only then does it save them.

If step 3 fails, nothing is changed. The state stays “Out of sync”, and a sentence says why.

A file next to the video keeps its name. For subtitles inside the video a new file appears next to it, for example `Movie.Corrected by Napisync.en.srt`, and the video stays as it was.""",
                """Poprawia czasy w tym jednym języku. Słowa zostają bez zmian.

1. Napisync bierze ostatni pomiar. Gdy plik lub ustawienia się od tego czasu zmieniły albo wcześniejsza poprawka się nie sprawdziła, mierzy jeszcze raz.
2. Wylicza poprawkę: przesunięcie, rozciągnięcie (gdy pomylono liczbę klatek) albo różne przesunięcia dla różnych części filmu. Złą prędkość i różne części naraz da się poprawić, gdy są zgodne napisy w innym języku albo gdy Napisync [posłuchał całego filmu](#s-listen_whole).
3. Słucha w innych miejscach, czy poprawione napisy pasują i są wyraźnie lepsze niż przedtem. Po odsłuchu całego filmu nie jest to potrzebne: poprawka została już wypróbowana na liniach z całego filmu.
4. Dopiero wtedy je zapisuje.

Jeśli punkt 3 się nie uda, nic się nie zmienia. Zostaje stan „Rozjechane” i zdanie, które mówi dlaczego.

Plik obok filmu zachowuje nazwę. Dla napisów wbudowanych w film powstaje obok nowy plik, na przykład `Film.Poprawione Napisync.pl.srt`, a sam film zostaje bez zmian."""),
               ("Next to a language with the state “Out of sync”.", "Przy języku w stanie „Rozjechane”."), FIXES, VIDEO, UNDO),
        Button("review", ("Review",), ("a:/rate/",),
               ("Opens the page where you watch short clips with the subtitles and decide yourself. If there are no clips yet, the click has them made. [More about it](#ch-review).", "Otwiera stronę, na której oglądasz krótkie klipy z napisami i decydujesz samodzielnie. Jeśli klipów jeszcze nie ma, kliknięcie zleca ich przygotowanie. [Więcej o tym](#ch-review)."),
               ("Next to “Needs review”. On the “Out of sync” page of the menu also next to “Out of sync” and “Can't be fixed”.", "Przy stanie „Do oceny”. Na stronie „Rozjechane” z menu także przy stanach „Rozjechane” i „Nie do naprawienia”."),
               NO, ("Yes, when the clips have to be made.", "Tak, gdy trzeba przygotować klipy."), NOTHING),
        Button("before-after", ("Before and after",), ("a:/change/",),
               ("Shows the video with the subtitles as they were and as they are now, so that you can compare. If there are no clips yet, the click has them made.", "Pokazuje film z napisami sprzed zmiany i obecnymi, więc możesz je porównać. Jeśli klipów jeszcze nie ma, kliknięcie zleca ich przygotowanie."),
               ("After a fix, a shift, or new subtitles from Bazarr. The button is green until you approve the change.", "Po naprawie, przesunięciu albo nowych napisach z Bazarra. Przycisk jest zielony, dopóki nie zatwierdzisz zmiany."),
               NO, ("Yes, when the clips have to be made.", "Tak, gdy trzeba przygotować klipy."), NOTHING),
        Button("other-file", ("Use the other file, it's in sync",), ("/api/files/set-aside",),
               ("Takes the present subtitle file away from the video and uses the other one in this language, which is in sync. Then the file is checked again.", "Zabiera obecny plik napisów sprzed filmu i używa drugiego w tym języku, który jest zgodny. Potem plik jest sprawdzany ponownie."),
               ("When there are two files in one language, the one in use isn't good, and the other is in sync.", "Gdy w jednym języku są dwa pliki, używany nie jest dobry, a drugi jest zgodny."),
               ("Yes. The file moves from the library to the backup. " + DRY_OFF[0], "Tak. Plik przechodzi z biblioteki do kopii. " + DRY_OFF[1]), VIDEO, UNDO),
        Button("more", ("More",), ("summary",),
               ("Opens a menu with the less common actions. They are described in the next part.", "Otwiera menu z rzadszymi czynnościami. Opisuje je następna część."), ("Next to every language.", "Przy każdym języku."), NO, NO, NOTHING),
    )),
    Group(("The “More” menu of one language", "Menu „Więcej” przy jednym języku"), (
        Button("listen", ("Listen and shift",), ("a:/rate/",),
               ("Opens the same page as “Review”. You can check subtitles by ear and shift them by hand, whatever their state is.", "Otwiera tę samą stronę co „Oceń”. Możesz sprawdzić napisy na słuch i przesunąć je ręcznie, niezależnie od ich stanu."),
               ("For all subtitles that have text, except when “Review” is there already.", "Przy wszystkich napisach, które mają tekst, chyba że jest już przycisk „Oceń”."), NO, ("Yes, when the clips have to be made.", "Tak, gdy trzeba przygotować klipy."), NOTHING),
        Button("accept", ("Accept those on the list",), ("/api/tolerance/accept",),
               ("Choose with the slider how far off subtitles may be. The list shows only those that fit, and this button marks all of them as in sync. The files don't change.", "Suwakiem wybierasz, o ile napisy mogą się różnić. Lista pokazuje tylko te, które się mieszczą, a przycisk oznacza je wszystkie jako zgodne. Pliki się nie zmieniają."),
               ("On the lists “Needs review” and “Out of sync”, when there is something to choose from.", "Na listach „Do oceny” i „Rozjechane”, gdy jest z czego wybierać."), NO, NO, ("“Take them back”.", "„Wycofaj akceptację”.")),
        Button("accept-back", ("Take them back",), ("/api/tolerance/back",),
               ("Everything you accepted with the slider goes back to where it was.", "Wszystko, co zostało zaakceptowane suwakiem, wraca tam, gdzie było."),
               ("On the same lists, when something was accepted that way.", "Na tych samych listach, gdy coś w ten sposób zaakceptowano."), NO, NO, ("Accept them again.", "Zaakceptuj je ponownie.")),
        Button("forget", ("Withdraw your verdict",), ("/api/rate/forget",),
               ("Forgets that you said these subtitles match, and measures the file again.", "Zapomina, że te napisy uznano za pasujące, i mierzy plik od nowa."),
               ("When you have rated these subtitles as matching.", "Gdy te napisy oceniono jako pasujące."), NO, VIDEO, ("Rate them again.", "Oceń je ponownie.")),
        Button("guard", ("Guard",), ("/api/files/guard",),
               ("""Says that these subtitles are good. Napisync keeps a copy of them in its own folder and notices when another program changes or deletes the file. Then the page and a notification (“A file to review”) say so, and one click brings the good ones back. Nothing is brought back by itself.

Why it matters: Bazarr looks for better subtitles for some days after a download and can shift subtitles by itself. It doesn't ask whether somebody has corrected the file meanwhile.

- Saying in the review that subtitles match guards them, too.
- When Napisync corrects or shifts guarded subtitles, the corrected ones are guarded from then on.
- When you have them replaced or translated, or another video takes the place of this one, guarding ends.
- Titles that aren't monitored are watched, too. Napisync looks with every scan, in the working hours, and only at sizes and times as long as nothing has changed.

In the bar for selected episodes the button guards those that are in sync and in a file next to the video.""",
                """Mówi, że te napisy są dobre. Napisync trzyma ich kopię we własnym folderze i zauważa, gdy inny program zmieni albo usunie plik. Wtedy strona i powiadomienie („Plik do oceny”) o tym mówią, a jedno kliknięcie przywraca dobre. Nic nie wraca samo.

Po co to: Bazarr przez kilka dni po pobraniu szuka lepszych napisów i umie sam przesuwać napisy. Nie pyta, czy ktoś w tym czasie poprawił plik.

- Ocena, że napisy pasują, też włącza pilnowanie.
- Gdy Napisync poprawi albo przesunie pilnowane napisy, od tej chwili pilnuje poprawionych.
- Gdy zlecisz ich podmianę albo tłumaczenie lub w tym miejscu pojawi się inny film, pilnowanie się kończy.
- Pilnowane są też tytuły niemonitorowane. Napisync zagląda przy każdym skanie, w godzinach pracy, i dopóki nic się nie zmieniło, patrzy tylko na rozmiary i daty.

Na pasku zaznaczonych odcinków przycisk obejmuje napisy zgodne, które są w pliku obok filmu."""),
               ("In “More”, when the subtitles are good and in a file next to the video, and in the bar for selected episodes.", "W „Więcej”, gdy napisy są dobre i są w pliku obok filmu, oraz na pasku zaznaczonych odcinków."),
               ("No, it only makes a copy for itself.", "Nie, robi tylko kopię dla siebie."), ("Yes, it reads the subtitle file.", "Tak, czyta plik napisów."), ("“Don't guard”.", "„Nie pilnuj”.")),
        Button("guard-off", ("Don't guard",), ("/api/files/guard-off",),
               ("Napisync stops watching over these subtitles. The file stays as it is.", "Napisync przestaje pilnować tych napisów. Plik zostaje taki, jaki jest."),
               ("In “More”, while the subtitles are guarded.", "W „Więcej”, dopóki napisy są pilnowane."), NO, NO, ("“Guard”.", "„Pilnuj”.")),
        Button("guard-restore", ("Bring back the good ones",), ("/api/files/guard-restore",),
               ("Puts the guarded version back, byte for byte, with the result it had. If the other program swaps them again and again, switch off upgrading in Bazarr, or shorten it: Settings > Subtitles.",
                "Przywraca pilnowaną wersję bajt po bajcie, razem z jej wynikiem. Jeśli inny program podmienia napisy raz po raz, wyłącz albo skróć ulepszanie w Bazarrze: Settings > Subtitles."),
               ("When another program has changed guarded subtitles.", "Gdy inny program zmienił pilnowane napisy."),
               ("Yes. What is there now goes to the backup. " + DRY_OFF[0], "Tak. Obecna wersja trafia do kopii. " + DRY_OFF[1]), VIDEO, UNDO),
        Button("guard-new", ("Keep the new ones",), ("/api/files/guard",),
               ("The version from the other program is the good one now: Napisync guards that one and forgets the old copy.", "Dobra jest teraz wersja z innego programu: Napisync pilnuje jej, a starą kopię usuwa."),
               ("When another program has changed guarded subtitles.", "Gdy inny program zmienił pilnowane napisy."), ("No.", "Nie."), ("Yes, it reads the subtitle file.", "Tak, czyta plik napisów."), ("The old version may still be in the backups in “History”.", "Stara wersja może jeszcze być w kopiach w „Historii”.")),
        Button("back-version", ("Go back to the previous version", "Go back to the previous version despite the changes", "Bring back the undone version"), ("/api/changes/*/restore",),
               ("""Undoes the last change of these subtitles. A window first shows what is there now and what would come back. After you have undone something, the same place says “Bring back the undone version”, which takes the undoing back.

“… despite the changes” appears when somebody changed the file outside Napisync after the fix. Their version goes to the backup.""",
                """Cofa ostatnią zmianę tych napisów. Okno najpierw pokazuje, co jest teraz i co by wróciło. Po cofnięciu w tym samym miejscu jest „Przywróć cofniętą wersję”, która odwraca cofnięcie.

„… mimo zmian” pojawia się, gdy po naprawie ktoś zmienił plik poza Napisync. Tamta wersja trafia do kopii."""),
               ("When Napisync has changed these subtitles and the backup is still there.", "Gdy Napisync zmienił te napisy, a kopia nadal istnieje."),
               ("Yes, also in dry run. Afterwards the state is “Ignored”, so that nobody corrects the file again. Press “Check” to have it looked after once more.", "Tak, także w dry run. Potem stan to „Ignorowane”, żeby nikt nie poprawił pliku ponownie. Kliknij „Sprawdź”, żeby Napisync znów się nim zajął."),
               ("Yes. It writes to the library.", "Tak. Zapisuje w bibliotece."), ("“Bring back the undone version”.", "„Przywróć cofniętą wersję”."),
               title=("Go back to the previous version / Bring back the undone version", "Wróć do poprzedniej wersji / Przywróć cofniętą wersję")),
        Button("bazarr", ("Look in Bazarr", "Find other subtitles"), ("/api/files/bazarr",),
               ("""Looks for other subtitles in this language and tries them, one after another, until some fit.

1. If Bazarr downloaded the present ones, they go on its blacklist. Bazarr deletes them, never picks them again, and looks for others.
2. Napisync measures what came. If only the times are off, it corrects them.
3. The first ones that fit stay. If none do, the previous ones come back.

It tries at most [3 per file](#s-bazarr_candidates) and keeps to the [daily limit](#s-bazarr_daily_limit). When nothing fits, the state is “Can't be fixed”, even if it was “Out of sync” before. Press “Check” to get the measurement and the “Fix” button back.

When the daily limit is used up or a provider is resting, the search waits, usually until the next day. Meanwhile the state stays as it was, and you can still press “Fix”. For several episodes at once: “Select” on the page of a series, then “Look in Bazarr”. Then only languages without subtitles or with ones that can't be fixed are looked for.""",
                """Szuka innych napisów w tym języku i próbuje ich po kolei, aż któreś będą pasować.

1. Jeśli obecne pobrał Bazarr, trafiają na jego czarną listę. Bazarr je usuwa, nigdy więcej ich nie wybierze i szuka innych.
2. Napisync mierzy to, co przyszło. Jeśli nie zgadzają się tylko czasy, poprawia je.
3. Pierwsze pasujące zostają. Jeśli nie ma żadnych, wracają poprzednie.

Próbuje najwyżej [3 na plik](#s-bazarr_candidates) i trzyma się [dziennego limitu](#s-bazarr_daily_limit). Gdy nic nie pasuje, stan to „Nie do naprawienia”, nawet jeśli wcześniej było „Rozjechane”. Kliknij „Sprawdź”, żeby odzyskać wynik pomiaru i przycisk „Napraw”.

Gdy dzienny limit się skończył albo dostawca odpoczywa, szukanie czeka, zwykle do następnego dnia. Stan zostaje wtedy taki, jaki był, i nadal możesz kliknąć „Napraw”. Dla kilku odcinków naraz: „Zaznacz” na stronie serialu, potem „Poszukaj w Bazarrze”. Szuka wtedy tylko w językach, w których napisów brakuje albo nie da się ich naprawić."""),
               ("In “More”, when the state isn't good. On the review page as “Find other subtitles”, after “These subtitles are not for this movie”.", "W „Więcej”, gdy stan nie jest dobry. Na stronie oceny jako „Znajdź inne napisy”, po kliknięciu „To nie są napisy do tego filmu”."),
               ("Yes, when something fits. The original goes to the backup. " + DRY_OFF[0], "Tak, gdy coś pasuje. Oryginał trafia do kopii. " + DRY_OFF[1]), VIDEO,
               (UNDO[0] + " The entry on the blacklist stays. You can remove it in Bazarr.", UNDO[1] + " Wpis na czarnej liście zostaje. Możesz go usunąć w Bazarrze.")),
        Button("ask-again", ("Ask again now",), ("/api/files/ask-again",),
               ("""Shown when Bazarr couldn't ask one of its subtitle providers, because the provider is resting. Without a click Napisync tries again the next day.

The click asks Bazarr whether the provider still rests. If it's back, the search starts at once. If not, a message says who is resting and what Bazarr says about when it will be back, and the file waits on. Asking doesn't use up any downloads and doesn't touch the disks.""",
                """Widoczne, gdy Bazarr nie mógł zapytać któregoś dostawcy napisów, bo ten odpoczywa. Bez kliknięcia Napisync próbuje ponownie następnego dnia.

Kliknięcie pyta Bazarra, czy dostawca nadal odpoczywa. Jeśli wrócił, szukanie rusza od razu. Jeśli nie, komunikat mówi, kto odpoczywa i co Bazarr podaje o jego powrocie, a plik czeka dalej. Samo pytanie nie zużywa limitu pobrań i nie rusza dysków."""),
               ("Next to a language that waits for a provider, and in the bar for selected episodes when there are such files.", "Przy języku, który czeka na dostawcę, i na pasku zaznaczonych odcinków, gdy są takie pliki."),
               ("Yes, when the provider is back and something fits. " + DRY_OFF[0], "Tak, gdy dostawca wrócił i coś pasuje. " + DRY_OFF[1]), ("Only when a search starts.", "Tylko gdy ruszy szukanie."), UNDO),
        Button("keep-asking", ("Keep asking", "Start asking"), ("/api/files/ask-again", "summary"),
               ("""The same as [“Ask again now”](#b-ask-again), but several times: you choose how many times (1 to 15) and how often (every 5 minutes to every 2 hours). It goes on outside the working hours and after midnight, because you wanted it, and it survives a restart. When a provider is back, the search starts. After the last time the file waits for the next day.

However many files wait, Bazarr gets one short question for all of them.""",
                """To samo co [„Sprawdź teraz ponownie”](#b-ask-again), ale kilka razy: wybierasz, ile razy (od 1 do 15) i co ile (od 5 minut do 2 godzin). Działa też poza godzinami pracy i po północy, bo tak wybierasz, i przetrwa restart. Gdy dostawca wróci, rusza szukanie. Po ostatniej próbie plik czeka do następnego dnia.

Niezależnie od liczby czekających plików Bazarr dostaje jedno krótkie pytanie za wszystkie."""),
               ("Next to a language that waits for a provider, and in the bar for selected episodes when there are such files.", "Przy języku, który czeka na dostawcę, i na pasku zaznaczonych odcinków, gdy są takie pliki."),
               ("Yes, when a provider is back and something fits. " + DRY_OFF[0], "Tak, gdy dostawca wróci i coś pasuje. " + DRY_OFF[1]), ("Only when a search starts, which may be at night.", "Tylko gdy ruszy szukanie, a to może wypaść w nocy."), ("“Stop asking”.", "„Przestań ponawiać”.")),
        Button("stop-asking", ("Stop asking",), ("/api/files/ask-again-stop",),
               ("Ends “Keep asking”. The files wait for the next day again.", "Kończy „Ponawiaj”. Pliki znów czekają do następnego dnia."),
               ("Next to a language that is asked about again, and in the menu “Keep asking” in the bar for selected episodes.", "Przy języku, przy którym trwa ponawianie, i w menu „Ponawiaj” na pasku zaznaczonych odcinków."), NO, NO, ("“Keep asking”.", "„Ponawiaj”.")),
        Button("search-off", ("Don't look any more",), ("/api/files/search-off",),
               ("Takes back a search in Bazarr that waits. The present subtitles stay.", "Odwołuje czekające szukanie w Bazarrze. Obecne napisy zostają."),
               ("Next to a language that waits for Bazarr. A fix that succeeds takes the search back by itself.", "Przy języku, który czeka na Bazarra. Udana naprawa sama odwołuje szukanie."), NO, NO, ("“Look in Bazarr”.", "„Poszukaj w Bazarrze”.")),
        Button("other", ("Other subtitles", "Choose from a list"), ("a:/offers/",),
               ("Opens a page with a list of what Bazarr can find. You choose the subtitles yourself. For languages other than English there is also a translation from English. [More about it](#ch-bazarr).", "Otwiera stronę z listą tego, co może znaleźć Bazarr. Napisy wybierasz samodzielnie. Dla języków innych niż angielski jest tam też tłumaczenie z angielskiego. [Więcej o tym](#ch-bazarr)."),
               ("In “More”, when Bazarr is connected. On the review page as “Choose from a list”.", "W „Więcej”, gdy Bazarr jest połączony. Na stronie oceny jako „Wybierz z listy”."), NO, NO, NOTHING),
        Button("human", ("Look for a human translation",), ("/api/files/human",),
               ("Looks in Bazarr for subtitles written by a person, to replace this machine translation. Each one is measured, and corrected if needed. Other machine translations are left out. If nothing fits, the present subtitles stay. Nothing goes on the blacklist.",
                "Szuka w Bazarrze napisów przetłumaczonych przez człowieka, żeby zastąpić to tłumaczenie maszynowe. Każde są mierzone i w razie potrzeby poprawiane. Inne tłumaczenia maszynowe są pomijane. Jeśli nic nie pasuje, obecne napisy zostają. Na czarną listę nic nie trafia."),
               ("In “More”, when the subtitles are a machine translation and Bazarr is connected.", "W „Więcej”, gdy napisy są tłumaczeniem maszynowym, a Bazarr jest połączony."),
               ("Yes, when something fits. " + DRY_OFF[0], "Tak, gdy coś pasuje. " + DRY_OFF[1]), VIDEO, UNDO),
        Button("human-off", ("Remove from the list",), ("/api/files/human-off",),
               ("Napisync stops looking for a human translation of these subtitles. The present ones stay.", "Napisync przestaje szukać ludzkiego tłumaczenia tych napisów. Obecne zostają."),
               ("In “More”, while these subtitles wait on the list.", "W „Więcej”, dopóki te napisy czekają na liście."), NO, NO, ("“Look for a human translation”.", "„Szukaj ludzkiego tłumaczenia”."),
               title=("Remove from the list (human translations)", "Usuń z listy (ludzkie tłumaczenia)")),
        Button("translate", ("Translate from English", "Translate"), ("/api/bazarr/translate",),
               ("Has Bazarr translate the English subtitles of this video. The new ones take over the times of the English ones, so those have to be in sync first. It's a machine translation and may have mistakes. Which translator does the work you choose in Bazarr: Google Translate needs no key, Gemini needs an API key, Lingarr is a program of its own. The window names the translator before you agree. If the key or the address is missing in Bazarr, it says where to put it. Whether a key works shows only during the translation. It can take up to an hour.",
                "Zleca Bazarrowi przetłumaczenie angielskich napisów tego filmu. Nowe przejmują czasy angielskich, dlatego tamte muszą najpierw być zgodne. To tłumaczenie maszynowe i może zawierać błędy. Tłumacza wybierasz w Bazarrze: Google Translate działa bez klucza, Gemini wymaga klucza API, a Lingarr to osobny program. Okno podaje nazwę tłumacza, zanim się zgodzisz. Gdy w Bazarrze brakuje klucza lub adresu, mówi, gdzie go wpisać. Czy klucz działa, okaże się dopiero przy tłumaczeniu. Może to potrwać nawet godzinę."),
               ("In “More” for languages other than English, and on the page “Other subtitles”. Bazarr has to be connected.", "W „Więcej” przy językach innych niż angielski i na stronie „Inne napisy”. Bazarr musi być połączony."),
               ("Yes. The previous subtitles go to the backup. " + DRY_OFF[0], "Tak. Poprzednie napisy trafiają do kopii. " + DRY_OFF[1]), VIDEO, UNDO),
        Button("aside", ("Put this file aside",), ("/api/files/set-aside",),
               ("Moves one of several subtitle files in the same language out of the library, so that the player can't pick it. The last file in a language can't be put aside. Then the file is checked again.",
                "Przenosi jeden z kilku plików napisów w tym samym języku poza bibliotekę, żeby odtwarzacz nie mógł go wybrać. Ostatniego pliku w języku nie da się odłożyć. Potem plik jest sprawdzany ponownie."),
               ("When there is more than one file in a language: in “More”, and next to “Another file”.", "Gdy w języku jest więcej niż jeden plik: w „Więcej” i przy „Kolejny plik”."),
               ("Yes. The file moves to the backup. " + DRY_OFF[0], "Tak. Plik przechodzi do kopii. " + DRY_OFF[1]), VIDEO, ("[“Undo”](#b-undo) in History puts it back.", "[„Cofnij”](#b-undo) w Historii odkłada go z powrotem.")),
        Button("ignore", ("Ignore", "Leave it as it is"), ("/api/files/ignore",),
               ("Tells Napisync to leave these subtitles alone. Checks skip them, also in monitored titles, and a fix that waits on “To apply” is dropped.", "Mówi Napisync, żeby zostawił te napisy w spokoju. Sprawdzenia je pomijają, także w monitorowanych tytułach, a poprawka czekająca na liście „Do zastosowania” znika."),
               ("In “More”. On the review page as “Leave it as it is”.", "W „Więcej”. Na stronie oceny jako „Zostaw jak jest”."), NO, NO, ("“Check again from now on” in “More”.", "„Sprawdzaj znowu” w „Więcej”.")),
        Button("unignore", ("Check again from now on",), ("/api/files/check",),
               ("Ends the ignoring and checks the file right away.", "Kończy ignorowanie i od razu sprawdza plik."), ("In “More”, when the state is “Ignored”.", "W „Więcej”, gdy stan to „Ignorowane”."),
               ("Just like [“Check”](#b-check).", "Tak samo jak [„Sprawdź”](#b-check)."), VIDEO, ("“Ignore”.", "„Ignoruj”.")),
        Button("generate", ("Generate", "Generate again", "Generate again (", "Generate all (", "Default model", "(recommended)", "(used last)"), ("/api/items/generate", "*", "summary"),
               ("Has Whisper write new subtitles from what is said in the video. The menu lets you choose the model: a bigger one makes fewer mistakes but is slower.", "Zleca Whisperowi napisanie nowych napisów z tego, co mówią w filmie. W menu wybierasz model: większy robi mniej błędów, ale jest wolniejszy."),
               ("When there are no subtitles, or they can't be fixed.", "Gdy napisów nie ma albo nie da się ich naprawić."), ("Yes. The previous subtitles go to the backup.", "Tak. Poprzednie napisy trafiają do kopii."), VIDEO, UNDO, feature="GENERATE"),
        Button("cleanup", ("Remove other subtitles",), ("/api/files/cleanup",),
               ("Takes away all the other subtitles of the file: files next to the video and tracks inside it. Subtitles that checked out stay.", "Zabiera wszystkie inne napisy pliku: pliki obok filmu i ścieżki w środku. Zostają te, które przeszły sprawdzenie."),
               ("When there are other subtitles and the ones in use are in sync.", "Gdy są inne napisy, a używane są zgodne."), ("Yes, also the video.", "Tak, także film."), VIDEO, UNDO, feature="REMOVE_TRACKS"),
    )),
    Group(("At the bottom of the page", "Na dole strony"), (
        Button("anime", (), ("/api/items/*/*/anime",),
               ("Says whether this title is treated as anime: “Automatic”, “Always anime” or “Never”. Anime subtitles are usually translated from the Japanese, so for them Napisync compares the times with the original audio, without songs and on-screen text. The change works from the next check.",
                "Ustala, czy ten tytuł jest traktowany jak anime: „Automatycznie”, „Zawsze anime” lub „Nigdy”. Napisy do anime są zwykle tłumaczone z japońskiego, więc Napisync porównuje ich czasy z oryginalnym dźwiękiem, bez piosenek i napisów na ekranie. Zmiana działa od następnego sprawdzenia."),
               ("For animated and Japanese titles, and those recognised as anime.", "Przy animacjach, tytułach japońskich i rozpoznanych jako anime."), NO, NO, AGAIN, title=("Anime: Automatic / Always anime / Never", "Anime: Automatycznie / Zawsze anime / Nigdy")),
        Button("words", ("Save the words",), ("#save-words",),
               ("Saves names and words that help Whisper to write subtitles.", "Zapisuje nazwy i słowa, które pomagają Whisperowi pisać napisy."), ("At the bottom of the page.", "Na dole strony."), NO, NO, ("Change the list and save again.", "Zmień listę i zapisz ponownie."), feature="GENERATE"),
    )),
))

# ------------------------------------------------------------------ 5
REVIEW = Chapter("review", ("Reviewing with clips, and shifting", "Ocena na klipach i przesuwanie"), (
    """When Napisync isn't sure, you decide. The review page has up to five 10-second clips from the whole film, and draws the subtitles over the picture.

1. Press “Play” and watch the person who speaks. The line should appear when they begin.
2. Go through a few clips: one from the start, one from the middle, one from the end. An error often grows towards the end.
3. If the lines come late, move them with the minus buttons. If they come too early, use the plus buttons. You see the change at once.
4. When it fits, press the big green button.

Under the picture there are bars: “Speech” shows when somebody talks, the others show when the lines are on the screen. When the bars lie under each other, the subtitles fit. Click a bar to jump to that place.

When two languages wait for you, a link says which one to rate first: the one in the film's own language, else English. Napisync then compares the other one with it, and often you needn't rate that one any more.

The clips are only copies in Napisync's own data. The video isn't changed, and nothing on this page is saved until you press the green button.

### Many small differences at once {#ch-slider}

Not every small difference is worth a look. The pages “Needs review” and “Out of sync” in the menu have a slider, “Small differences”. Choose how far off subtitles may be for you, from 0.3 to 1.5 seconds. The list shortens to those that fit, and [“Accept those on the list”](#b-accept) marks them all as in sync. The files don't change, and [“Take them back”](#b-accept-back) returns them to the list.""",
    """Gdy Napisync nie ma pewności, decyzja należy do Ciebie. Na stronie oceny jest do pięciu 10-sekundowych klipów z całego filmu, a napisy są rysowane na obrazie.

1. Kliknij „Odtwórz” i patrz na osobę, która mówi. Linia powinna pojawić się, gdy zaczyna mówić.
2. Przejdź przez kilka klipów: z początku, ze środka i z końca. Błąd często rośnie w stronę końca.
3. Jeśli linie się spóźniają, przesuń je przyciskami z minusem. Jeśli są za wcześnie, użyj przycisków z plusem. Zmianę widać od razu.
4. Gdy pasuje, kliknij duży zielony przycisk.

Pod obrazem są paski: „Mowa” pokazuje, kiedy ktoś mówi, a pozostałe, kiedy linie są na ekranie. Gdy paski leżą jeden pod drugim, napisy pasują. Kliknięcie paska przenosi w to miejsce.

Gdy na ocenę czekają dwa języki, link podpowiada, który ocenić najpierw: ten, w którym nakręcono film, a jeśli go nie ma, angielski. Napisync porówna z nim drugi i często nie trzeba go już oceniać.

Klipy to tylko kopie w danych Napisync. Film zostaje bez zmian, a z tej strony nic nie jest zapisywane, dopóki nie klikniesz zielonego przycisku.

### Wiele drobnych różnic naraz {#ch-slider}

Nie każdą drobną różnicę warto oglądać. Strony „Do oceny” i „Rozjechane” z menu mają suwak „Małe różnice”. Wybierz, o ile napisy mogą się dla Ciebie różnić, od 0,3 do 1,5 sekundy. Lista skróci się do tych, które się mieszczą, a [„Zaakceptuj te z listy”](#b-accept) oznaczy je wszystkie jako zgodne. Pliki się nie zmieniają, a [„Wycofaj akceptację”](#b-accept-back) przywraca je na listę."""), (
    Group(("Clips and player", "Klipy i odtwarzacz"), (
        Button("clips-make", ("Make the clips", "Refresh the clips"), ("#make",),
               ("Cuts short pieces out of the video and gets the subtitle lines around them. “Refresh the clips” does it again after the subtitles have changed.", "Wycina z filmu krótkie fragmenty i pobiera linie napisów wokół nich. „Odśwież klipy” robi to ponownie, gdy napisy się zmieniły."),
               ("On the page of a review or a change, when there are no clips or they are out of date.", "Na stronie oceny lub zmiany, gdy klipów nie ma albo są nieaktualne."), NO, VIDEO, ("[“Delete the clips”](#b-clips-clear) in Settings.", "[„Usuń klipy”](#b-clips-clear) w Ustawieniach.")),
        Button("play", ("Play", "Stop"), ("#play",), ("Starts or stops the clip. A click on the picture does the same.", "Uruchamia lub zatrzymuje klip. Tak samo działa kliknięcie obrazu."),
               ("On the picture.", "Na obrazie."), NO, ("No. The clip comes from Napisync's data.", "Nie. Klip pochodzi z danych Napisync."), NOTHING),
        Button("clip", ("Clip {index}, {x} {x2}",), ("data-clip",), ("Opens this clip. The time says where in the film it is.", "Otwiera ten klip. Czas mówi, z którego miejsca filmu pochodzi."),
               ("Under “10-second clips”.", "Pod nagłówkiem „Klipy po 10 s”."), NO, NO, NOTHING, title=("The clips, for example “1. 5:20”", "Klipy, na przykład „1. 5:20”")),
    )),
    Group(("Shifting", "Przesuwanie"), (
        Button("part", (), ("data-part",),
               ("Chooses what the shift buttons move. “Whole movie”: all lines by the same amount. “Start” or “End”: only that end, and the lines in between move gradually. Use this when the subtitles fit at the start and get worse and worse.",
                "Wybiera, co przesuwają przyciski. „Cały film”: wszystkie linie o tyle samo. „Początek” albo „Koniec”: tylko ten koniec, a linie pomiędzy przesuwają się stopniowo. Użyj tego, gdy napisy pasują na początku, a potem coraz mniej."),
               ("On the review page, when there is more than one clip.", "Na stronie oceny, gdy jest więcej niż jeden klip."), NO, NO, NOTHING, title=("Whole movie / Start / End", "Cały film / Początek / Koniec")),
        Button("nudge", (), ("data-n",),
               ("Moves the lines on this page by half a second or a tenth of a second: minus is earlier, plus is later. At most 30 seconds. Nothing is saved yet.", "Przesuwa linie na tej stronie o pół sekundy albo o jedną dziesiątą: minus to wcześniej, plus to później. Najwyżej o 30 sekund. Nic nie jest jeszcze zapisywane."),
               ("On the review page.", "Na stronie oceny."), NO, NO, ("“Reset”.", "„Wyzeruj”."), title=("−0.5 s, −0.1 s, +0.1 s, +0.5 s", "−0,5 s, −0,1 s, +0,1 s, +0,5 s")),
        Button("reset", ("Reset",), ("#zero",), ("Takes back your shift on this page.", "Usuwa Twoje przesunięcie na tej stronie."), ("After you have moved the lines.", "Po przesunięciu linii."), NO, NO, NOTHING),
    )),
    Group(("Your decision", "Twoja decyzja"), (
        Button("rate-ok", ("The subtitles match", "Save this shift"), ("#okb",),
               ("""Without a shift the button says “The subtitles match”. The state becomes “In sync”, and later checks don't change your verdict until the files change. The other languages may then be compared with these.

After you have moved the lines it says “Save this shift” and saves the corrected subtitles. Napisync doesn't measure them again: here your eyes decide.""",
                """Bez przesunięcia na przycisku jest „Napisy pasują”. Stan zmienia się na „Zgodne”, a późniejsze sprawdzenia nie ruszają Twojej oceny, dopóki pliki się nie zmienią. Z tymi napisami można potem porównać inne języki.

Po przesunięciu linii jest na nim „Zapisz to przesunięcie”, a kliknięcie zapisuje poprawione napisy. Napisync nie mierzy ich ponownie: tu decydują Twoje oczy."""),
               ("On the review page, when the clips are ready.", "Na stronie oceny, gdy klipy są gotowe."),
               ("“The subtitles match”: no. “Save this shift”: yes, and the original goes to the backup. In dry run the shift goes to the “To apply” list.", "„Napisy pasują”: nie. „Zapisz to przesunięcie”: tak, a oryginał trafia do kopii. W dry run przesunięcie trafia na listę „Do zastosowania”."),
               ("When a shift is saved, yes. After a verdict the other languages may be measured again.", "Przy zapisie przesunięcia tak. Po ocenie inne języki mogą zostać zmierzone ponownie."),
               ("“Withdraw your verdict” in “More”, or “Undo” in History for a shift.", "„Cofnij ocenę” w „Więcej”, a przy przesunięciu „Cofnij” w Historii.")),
        Button("rate-wrong", ("These subtitles are not for this movie",), ("#wrongb",),
               ("Shows what you can do when people say something else than the subtitles: “Find other subtitles”, “Choose from a list”, “Leave it as it is”. The click itself does nothing yet.", "Pokazuje, co można zrobić, gdy w filmie mówią co innego, niż jest w napisach: „Znajdź inne napisy”, „Wybierz z listy”, „Zostaw jak jest”. Samo kliknięcie jeszcze nic nie robi."),
               ("On the review page.", "Na stronie oceny."), NO, NO, NOTHING),
        Button("later", ("I'll decide later",), ("a:rate.html",), ("Changes nothing and opens the next file that waits for a review.", "Nic nie zmienia i otwiera następny plik czekający na ocenę."), ("On the review page.", "Na stronie oceny."), NO, NO, NOTHING),
    )),
))

# ------------------------------------------------------------------ 6
HISTORY = Chapter("history", ("Before and after, History, undoing, the “To apply” list", "Przed i po, Historia, cofanie, lista „Do zastosowania”"), (
    """Before every change Napisync copies the original to its own data, outside the library. “History” lists all the changes, newest first, and almost every one can be undone. Changes of settings are there, too.

### The “To apply” list

While dry run is on, “Fix” doesn't save anything. It puts the finished correction on this list, at the top of “History”. When you have looked at it and switched dry run off, press “Apply”. Napisync then measures the file once more, in case it has changed.

### After undoing

Undone subtitles get the state “Ignored”. Otherwise Napisync might correct them again in the next check. If you want them checked, press “Check”.

Undoing works in dry run, too. The library has to be writable for it.""",
    """Przed każdą zmianą Napisync kopiuje oryginał do swoich danych, poza bibliotekę. „Historia” pokazuje wszystkie zmiany, od najnowszej, i prawie każdą można cofnąć. Są tam też zmiany ustawień.

### Lista „Do zastosowania”

Przy włączonym dry run „Napraw” niczego nie zapisuje. Gotowa poprawka trafia na tę listę, na górze „Historii”. Gdy ją obejrzysz i wyłączysz dry run, kliknij „Zastosuj”. Napisync zmierzy wtedy plik jeszcze raz, na wypadek gdyby się zmienił.

### Po cofnięciu

Cofnięte napisy dostają stan „Ignorowane”. Inaczej Napisync mógłby je poprawić przy następnym sprawdzeniu. Jeśli mają być sprawdzane, kliknij „Sprawdź”.

Cofanie działa też w dry run. Biblioteka musi być wtedy otwarta do zapisu."""), (
    Group(("The “To apply” list", "Lista „Do zastosowania”"), (
        Button("apply", ("Apply", "Apply all"), ("/api/planned/apply",),
               ("Corrects the file and tests the correction, as “Fix” does. If the file has changed, it is measured again first. A shift you made by hand is saved as it is, if the subtitles haven't changed. “Apply all” does this for the whole list.",
                "Poprawia plik i sprawdza poprawkę, tak jak „Napraw”. Jeśli plik się zmienił, najpierw mierzy go jeszcze raz. Przesunięcie zrobione ręcznie zapisuje takie, jakie jest, jeśli napisy się nie zmieniły. „Zastosuj wszystkie” robi to dla całej listy."),
               ("Next to fixes on the list, when dry run is off.", "Przy poprawkach na liście, gdy dry run jest wyłączony."), ("Yes, the subtitle file. The original goes to the backup first.", "Tak, plik napisów. Najpierw oryginał trafia do kopii."), VIDEO, UNDO),
        Button("drop", ("Remove from the list", "Clear the list"), ("/api/planned/drop",),
               ("Takes one fix, or all of them, off the list. The subtitles stay as they are, with the state “Out of sync”.", "Usuwa z listy jedną poprawkę albo wszystkie. Napisy zostają bez zmian, w stanie „Rozjechane”."),
               ("Next to fixes on the list.", "Przy poprawkach na liście."), NO, NO, ("Press “Fix” again at the file.", "Kliknij ponownie „Napraw” przy pliku."), title=("Remove from the list / Clear the list (fixes)", "Usuń z listy / Wyczyść listę (poprawki)")),
    )),
    Group(("Changes", "Zmiany"), (
        Button("undo", ("Undo", "Undo despite the changes", "Bring back what was undone"), ("/api/changes/*/restore",),
               ("""Brings back the file exactly as it was before this change. A window first shows both versions. If a file has several changes, undo the newest one first.

“Undo despite the changes” means that somebody changed the file outside Napisync since then. Their version goes to the backup. “Bring back what was undone” takes an undoing back, and the file is then checked again.""",
                """Przywraca plik dokładnie taki, jaki był przed tą zmianą. Okno najpierw pokazuje obie wersje. Jeśli plik ma kilka zmian, cofaj od najnowszej.

„Cofnij mimo zmian” oznacza, że ktoś od tamtej pory zmienił plik poza Napisync. Tamta wersja trafia do kopii. „Przywróć cofnięte” odwraca cofnięcie, a plik jest potem sprawdzany ponownie."""),
               ("In “History” and on the page “Before and after”, as long as the backup exists.", "W „Historii” i na stronie „Przed i po”, dopóki istnieje kopia."),
               ("Yes, also in dry run. The state becomes “Ignored”.", "Tak, także w dry run. Stan zmienia się na „Ignorowane”."), ("Yes. It writes to the library.", "Tak. Zapisuje w bibliotece."), ("“Bring back what was undone”.", "„Przywróć cofnięte”.")),
        Button("undo-batch", ("Undo the whole batch",), ("/api/batches/*/restore",),
               ("Undoes everything that was changed with one click, for example a whole season after “Fix the certain ones”.", "Cofa wszystko, co zmieniono jednym kliknięciem, na przykład cały sezon po „Napraw pewne”."),
               ("Above changes that belong together.", "Nad zmianami, które należą do siebie."), ("Yes, also in dry run.", "Tak, także w dry run."), ("Yes. It writes to the library.", "Tak. Zapisuje w bibliotece."), ("The undoing has a button like this, too.", "Cofnięcie też ma taki przycisk.")),
        Button("undo-setting", ("Undo",), ("/api/settings/changes/*/restore",),
               ("Brings back the settings from before this change. Keys, tokens and notification addresses aren't kept, so they can't come back this way.", "Przywraca ustawienia sprzed tej zmiany. Klucze, tokeny i adresy powiadomień nie są zapamiętywane, więc tak nie wrócą."),
               ("Next to changes of settings. If the same setting was changed again later, undo the later change first.", "Przy zmianach ustawień. Jeśli to samo ustawienie zmieniono później jeszcze raz, najpierw cofnij późniejszą zmianę."),
               ("No. But if it switches dry run off, Napisync may write again. The window warns you.", "Nie. Ale jeśli wyłącza dry run, Napisync znów może zapisywać. Okno o tym uprzedza."), NO, ("Undo it too, or change the setting.", "Cofnij także to albo zmień ustawienie."),
               title=("Undo (a change of settings)", "Cofnij (zmianę ustawień)")),
        Button("approve", ("Approve",), ("/api/changes/seen",),
               ("Notes that you have looked at this change. The title is no longer marked “Fixed, have a look”. The files stay as they are.", "Zapamiętuje, że ta zmiana jest obejrzana. Tytuł nie ma już znacznika „Naprawione, obejrzyj”. Pliki zostają bez zmian."),
               ("On the page “Before and after”, until you press it.", "Na stronie „Przed i po”, dopóki nie klikniesz."), NO, NO, ("Not needed. You can still undo the change itself.", "Nie trzeba. Samą zmianę nadal możesz cofnąć.")),
        Button("edit", ("Edit",), ("a:/rate/",), ("Opens the review page, where you can shift the corrected subtitles a little more.", "Otwiera stronę oceny, na której możesz jeszcze trochę przesunąć poprawione napisy."),
               ("On the page “Before and after”.", "Na stronie „Przed i po”."), NO, ("Yes, when the clips have to be made.", "Tak, gdy trzeba przygotować klipy."), NOTHING),
        Button("versions", ("Before", "After"), ("data-b",), ("Shows the video with the old or with the new subtitles.", "Pokazuje film ze starymi albo z nowymi napisami."), ("Above the picture on the page “Before and after”.", "Nad obrazem na stronie „Przed i po”."), NO, NO, NOTHING),
    )),
))

# ------------------------------------------------------------------ 7
TASKS = Chapter("tasks", ("Tasks: order, pausing, stopping", "Zadania: kolejność, pauza, zatrzymanie"), (
    """Napisync does one job at a time. The rest waits in a queue, in this order:

1. **“Clicked by you”**: single files. They run at any hour.
2. **“Many files at once”**: a season, a title or a selection you clicked. They run at any hour, too.
3. **“Syncing”**: reading lists and looking for new files. Only in the working hours.
4. **“Checking and fixing”**: monitored titles. Only in the working hours.

A new click never interrupts the job that is running. “How long it will take” is a guess based on how long such jobs took lately.

**After a restart** the checks that were waiting go on. Fixes, downloads, translations and cutting CC don't start again by themselves, so that nothing is done twice. Click them again.""",
    """Napisync robi jedno zadanie naraz. Reszta czeka w kolejce, w tej kolejności:

1. **„Kliknięte przez Ciebie”**: pojedyncze pliki. Działają o każdej porze.
2. **„Dużo plików naraz”**: sezon, tytuł lub zaznaczenie, które kliknięto. Też działają o każdej porze.
3. **„Synchronizacja”**: czytanie list i szukanie nowych plików. Tylko w godzinach pracy.
4. **„Sprawdzanie i naprawy”**: monitorowane tytuły. Tylko w godzinach pracy.

Nowe kliknięcie nigdy nie przerywa zadania, które trwa. „Ile to jeszcze potrwa” to szacunek na podstawie tego, ile takie zadania trwały ostatnio.

**Po restarcie** sprawdzenia, które czekały, ruszają dalej. Naprawy, pobrania, tłumaczenia i wycinanie CC nie zaczynają się same, żeby nic nie wykonało się dwa razy. Kliknij je ponownie."""), (
    Group(("Buttons", "Przyciski"), (
        Button("pause", ("{x} background work", "Pause", "Resume"), ("/api/pause",),
               ("Holds the scans and the scheduled queue until you press “Resume”. The job that is running finishes. What you click yourself still works. A restart ends the pause.", "Wstrzymuje skany i kolejkę z harmonogramu, dopóki nie klikniesz „Wznów”. Zadanie, które trwa, dokończy się. To, co klikniesz, nadal działa. Restart kończy pauzę."),
               ("On “Tasks” and at the bottom of the menu.", "Na stronie „Zadania” i na dole menu."), NO, NO, AGAIN, title=("Pause / Resume background work", "Wstrzymaj / Wznów pracę w tle")),
        Button("stop", ("Stop",), ("/api/tasks/stop",),
               ("Ends the running job at its next step. Nothing unfinished is saved, and files that are done stay done.", "Kończy trwające zadanie przy najbliższym kroku. Nic niedokończonego nie zostanie zapisane, a gotowe pliki zostają gotowe."),
               ("On “Tasks”, while something is running.", "Na stronie „Zadania”, gdy coś trwa."), NO, NO, ("Start the job again.", "Uruchom zadanie ponownie.")),
        Button("clear-queue", ("Clear the queue",), ("/api/tasks/cancel",),
               ("Removes everything that waits, also the list of human translations to look for. The running job goes on. Scheduled checks of monitored titles come back with the next scan, but what you clicked has to be clicked again.", "Usuwa wszystko, co czeka, także listę ludzkich tłumaczeń do znalezienia. Trwające zadanie działa dalej. Sprawdzenia monitorowanych tytułów wrócą z następnym skanem, ale to, co kliknięto, trzeba kliknąć jeszcze raz."),
               ("On “Tasks”. It is greyed out when nothing waits.", "Na stronie „Zadania”. Jest szary, gdy nic nie czeka."), NO, NO, ("Click the jobs again.", "Kliknij zadania ponownie.")),
        Button("clear-lane", ("Delete all", "Remove these jobs"), ("/api/tasks/cancel",),
               ("“Delete all” removes one whole group from the queue. The buttons with a name and a number, for example “Checking: 12 ✕”, remove only the jobs of that kind.", "„Usuń wszystkie” usuwa z kolejki całą grupę. Przyciski z nazwą i liczbą, na przykład „Sprawdzenie: 12 ✕”, usuwają tylko zadania tego rodzaju."),
               ("On “Tasks”, next to every group.", "Na stronie „Zadania”, przy każdej grupie."), NO, NO, ("Click the jobs again.", "Kliknij zadania ponownie."), title=("Delete all (a group of jobs)", "Usuń wszystkie (grupę zadań)")),
        Button("human-clear", ("Delete all",), ("/api/tasks/human-off",),
               ("Napisync stops looking for human translations, for all files. The present subtitles stay.", "Napisync przestaje szukać ludzkich tłumaczeń, przy wszystkich plikach. Obecne napisy zostają."),
               ("On “Tasks”, next to “Human translations to look for”.", "Na stronie „Zadania”, przy „Ludzkie tłumaczenia do znalezienia”."), NO, NO, ("“Look for human translations” at a season or a title.", "„Szukaj ludzkich tłumaczeń” przy sezonie lub tytule."),
               title=("Delete all (human translations)", "Usuń wszystkie (ludzkie tłumaczenia)")),
        Button("search-clear", ("Delete all",), ("/api/tasks/search-off",),
               ("Takes back all searches in Bazarr that wait for a provider or for the next day's downloads. The present subtitles stay.", "Odwołuje wszystkie szukania w Bazarrze, które czekają na dostawcę albo na limit pobrań następnego dnia. Obecne napisy zostają."),
               ("On “Tasks”, next to “Searches in Bazarr that wait”.", "Na stronie „Zadania”, przy „Szukania w Bazarrze, które czekają”."), NO, NO, ("“Look in Bazarr” at the file, a season or a title.", "„Poszukaj w Bazarrze” przy pliku, sezonie lub tytule."),
               title=("Delete all (searches in Bazarr)", "Usuń wszystkie (szukania w Bazarrze)")),
        Button("job-next", ("Next",), ("/api/tasks/next",),
               ("Moves this job to the very front. It runs next, whatever the working hours and the pause say.", "Przesuwa to zadanie na sam początek. Ruszy jako następne, bez względu na godziny pracy i pauzę."),
               ("On “Tasks”, next to every job that isn't first already.", "Na stronie „Zadania”, przy każdym zadaniu, które nie jest już pierwsze."), ("Only if the job itself does.", "Tylko jeśli robi to samo zadanie."), ("When the job runs, it may.", "Gdy zadanie ruszy, może."), ("Move another job to the front.", "Przesuń na początek inne zadanie.")),
        Button("first", ("First",), ("/api/tasks/first",),
               ("Puts everything that waits for this title or season before the other big orders. Single files you click still go ahead of it. The working hours don't hold it any more.", "Ustawia wszystko, co czeka przy tym tytule lub sezonie, przed innymi dużymi zleceniami. Pojedyncze pliki, które klikniesz, nadal idą przodem. Godziny pracy już go nie wstrzymują."),
               ("Under “How long it will take”, on “Tasks” and on the page of a title, when something else would go before it.", "Pod nagłówkiem „Ile to jeszcze potrwa”, na stronie „Zadania” i na stronie tytułu, gdy coś innego poszłoby przed nim."), ("Only if the jobs themselves do.", "Tylko jeśli robią to same zadania."), ("When the jobs run, they may.", "Gdy zadania ruszą, mogą."), ("Press “First” at another title.", "Kliknij „Najpierw” przy innym tytule.")),
        Button("job-remove", ("Remove",), ("/api/tasks/cancel",),
               ("Takes this one job off the queue. The file goes back to the state it had.", "Usuwa z kolejki to jedno zadanie. Plik wraca do stanu, który miał."), ("On “Tasks”, next to every job.", "Na stronie „Zadania”, przy każdym zadaniu."), NO, NO, ("Click the job again.", "Kliknij zadanie ponownie."), title=("Remove (a job)", "Usuń (zadanie)")),
        Button("job-model", ("Default", "(chosen)", "Model"), ("/api/tasks/model", "summary"),
               ("Changes the Whisper model of a job that waits to generate subtitles.", "Zmienia model Whispera dla zadania, które czeka na generowanie napisów."), ("Next to such jobs.", "Przy takich zadaniach."), NO, NO, AGAIN, title=("Model", "Model"), feature="GENERATE"),
    )),
))

# ------------------------------------------------------------------ 8
BAZARR = Chapter("bazarr", ("Bazarr: other subtitles, human and machine translations", "Bazarr: inne napisy, ludzkie i maszynowe tłumaczenia"), (
    """Bazarr is a separate program that downloads subtitles. Napisync can use it, when you [connect it](#s-bazarr_url), and measures what it brings.

| You want | Use |
|---|---|
| Any subtitles that fit, without choosing | “Look in Bazarr” |
| To choose yourself | “Other subtitles” |
| A person's translation in place of a machine's | “Look for a human translation” |
| Something, when there is nothing | “Translate from English” |

### What the list says

Under a name on the list you may see:

- **“Napisync has already tried these”** or **“Bazarr has already downloaded these”**. Bazarr's list seldom allows recognising its own earlier downloads, so a missing note doesn't mean that they're new.
- **“The same source as the video”** or **“Another source”**: BluRay, WEB, TV or DVD, by the names of the releases. Subtitles made for the same source fit more often, because the cut is the same. The resolution, 4K and HDR don't change the times. It's a hint, not a promise: two WEB releases can differ, too.
- **“Another version of the film”**, for example Extended. Such subtitles rarely fit.

After a download Napisync compares the words with those of the previous subtitles and tells you when it's the same text. Then only the times are different, or not even those. The file is measured all the same.

### Limits

The services Bazarr asks allow only so many downloads a day. Napisync counts its own and stops at [20](#s-bazarr_daily_limit), if you don't change that. Orders for “Look in Bazarr” and for human translations then wait and go on the next day by themselves. A choice from the list has to be clicked again.

### Human or machine

A machine translation is made by a program such as Google Translate. Napisync recognises it by a note in the file or by Bazarr's history, and says so next to the state. The times are usually right, the words may not be. When many lines are still in English, you see “Part of these subtitles isn't translated”.

### The blacklist

“Look in Bazarr” puts bad subtitles on Bazarr's blacklist, if Bazarr had downloaded them. Napisync can't take them off again; you can do that in Bazarr. Searches that Napisync starts by itself never use the blacklist.""",
    """Bazarr to osobny program, który pobiera napisy. Napisync może z niego korzystać, gdy go [połączysz](#s-bazarr_url), i mierzy to, co przyjdzie.

| Chcesz | Użyj |
|---|---|
| Dowolnych pasujących napisów, bez wybierania | „Poszukaj w Bazarrze” |
| Wybrać samodzielnie | „Inne napisy” |
| Tłumaczenia człowieka zamiast maszyny | „Szukaj ludzkiego tłumaczenia” |
| Czegokolwiek, gdy nic nie ma | „Przetłumacz z angielskiego” |

### Co mówi lista

Pod nazwą na liście możesz zobaczyć:

- **„Napisync już ich próbował”** albo **„Bazarr już je pobierał”**. Lista z Bazarra rzadko pozwala rozpoznać jego wcześniejsze pobrania, więc brak dopisku nie znaczy, że to coś nowego.
- **„To samo źródło co film”** albo **„Inne źródło”**: BluRay, WEB, TV lub DVD, według nazw wydań. Napisy do tego samego źródła pasują częściej, bo montaż jest ten sam. Rozdzielczość, 4K i HDR nie zmieniają czasów. To wskazówka, nie gwarancja: dwa wydania WEB też mogą się różnić.
- **„Inna wersja filmu”**, na przykład Extended. Takie napisy rzadko pasują.

Po pobraniu Napisync porównuje słowa z poprzednimi napisami i mówi, gdy to ten sam tekst. Zmieniły się wtedy tylko czasy albo nawet one nie. Plik i tak jest mierzony.

### Limity

Serwisy, które pyta Bazarr, pozwalają na określoną liczbę pobrań dziennie. Napisync liczy swoje i kończy na [20](#s-bazarr_daily_limit), jeśli tego nie zmienisz. Zlecenia „Poszukaj w Bazarrze” i ludzkie tłumaczenia czekają wtedy i ruszają same następnego dnia. Wybór z listy trzeba kliknąć jeszcze raz.

### Człowiek czy maszyna

Tłumaczenie maszynowe robi program, na przykład Google Translate. Napisync rozpoznaje je po dopisku w pliku albo po historii Bazarra i pisze o tym obok stanu. Czasy zwykle są dobre, słowa nie zawsze. Gdy wiele linii jest nadal po angielsku, widać „Część tych napisów nie jest przetłumaczona”.

### Czarna lista

„Poszukaj w Bazarrze” wpisuje złe napisy na czarną listę Bazarra, jeśli pobrał je Bazarr. Napisync nie umie ich z niej zdjąć; możesz to zrobić w Bazarrze. Szukanie, które Napisync zaczyna sam, nigdy nie używa czarnej listy."""), (
    Group(("The page “Other subtitles”", "Strona „Inne napisy”"), (
        Button("offers", ("Get the list", "Get the list again"), ("/api/bazarr/offers",),
               ("Has Bazarr ask all its services what they have for this video. This can take a few minutes, and the list appears by itself. It is forgotten after a restart.", "Zleca Bazarrowi zapytanie wszystkich serwisów, co mają do tego filmu. Może to potrwać kilka minut, a lista pojawi się sama. Po restarcie przepada."),
               ("On the page “Other subtitles”.", "Na stronie „Inne napisy”."), NO, ("It may: Bazarr can read the video.", "Może: Bazarr czasem czyta film."), NOTHING),
        Button("pick", ("Choose",), ("/api/bazarr/pick",),
               ("Downloads these subtitles and uses them. Napisync measures them and corrects the times if needed. They stay even when the measurement gives no clear answer; the state is then “Needs review”. This is one of the downloads of the day.", "Pobiera te napisy i zaczyna ich używać. Napisync je mierzy i w razie potrzeby poprawia czasy. Zostają nawet wtedy, gdy pomiar nie da jasnej odpowiedzi; stan to wtedy „Do oceny”. Liczy się to jako jedno z dziennych pobrań."),
               ("Next to every item on the list.", "Przy każdej pozycji na liście."), ("Yes. The previous subtitles go to the backup. " + DRY_OFF[0], "Tak. Poprzednie napisy trafiają do kopii. " + DRY_OFF[1]), VIDEO, UNDO),
        Button("offers-lang", (), ("a:/offers/",), ("Opens the same page for another language.", "Otwiera tę samą stronę dla innego języka."), ("When you have more than one language checked.", "Gdy sprawdzany jest więcej niż jeden język."), NO, NO, NOTHING, title=("The languages at the top", "Języki na górze")),
    )),
))

# ------------------------------------------------------------------ 9
CC = Chapter("cc", ("CC in the picture", "CC w obrazie"), (
    """Some videos, mostly recorded from American television, carry a second set of subtitles hidden in the picture data. They are called closed captions, CC for short. They aren't on the list of subtitles, and some players, for example Jellyfin in a browser, show them on top of the ones you choose. The result is two lines of text over each other.

Napisync looks for them in every check. It reads a few seconds at four places of the video. If there are any, the page of the title says “CC in the picture” and names their language.

Napisync tells the language by the words, because CC have no label that can be relied on. For this it reads up to four minutes of the video. If it says “unknown”, there was too little text, the language isn't one the program knows, or it can't read this kind of CC.

### Cutting them out

**This is the only function that changes a video, and it never starts by itself.** It works for H.264 video in MKV files. It makes a copy without the CC next to the video, checks that everything else is the same, and only then swaps the files. Picture, sound and other subtitles stay as they were.

- It needs as much free space as the video takes, plus 2 GB.
- The original stays in the hidden folder `.subarr-backup` next to the video until you delete it. So one film takes twice the space for a while.
- A video with a second link to the same file (a hardlink, as torrent programs use) is left alone.

Start with a video you could replace. Afterwards watch it and jump around in it. Then choose: “Looks good, delete the original” or “Bring back the original”.""",
    """Niektóre filmy, głównie nagrane z amerykańskiej telewizji, mają drugie napisy ukryte w danych obrazu. To closed captions, w skrócie CC. Nie ma ich na liście napisów, a niektóre odtwarzacze, na przykład Jellyfin w przeglądarce, pokazują je na tych, które wybierzesz. Wtedy dwa teksty nakładają się na siebie.

Napisync szuka ich przy każdym sprawdzeniu. Czyta po kilka sekund w czterech miejscach filmu. Jeśli są, na stronie tytułu widać „CC w obrazie” i ich język.

Język Napisync rozpoznaje po słowach, bo CC nie mają pewnej etykiety. Czyta w tym celu do czterech minut filmu. Jeśli widać „nieznany”, tekstu było za mało, program nie zna tego języka albo nie umie odczytać tego rodzaju CC.

### Wycinanie

**To jedyna funkcja, która zmienia film, i nigdy nie rusza sama.** Działa dla obrazu H.264 w plikach MKV. Tworzy obok filmu kopię bez CC, sprawdza, czy reszta jest taka sama, i dopiero wtedy podmienia plik. Obraz, dźwięk i inne napisy zostają bez zmian.

- Potrzebuje tyle wolnego miejsca, ile zajmuje film, i jeszcze 2 GB.
- Oryginał zostaje w ukrytym folderze `.subarr-backup` obok filmu, dopóki go nie usuniesz. Jeden film zajmuje więc przez jakiś czas dwa razy więcej miejsca.
- Filmu z drugim dowiązaniem do tego samego pliku (hardlink, używają ich programy do torrentów) Napisync nie rusza.

Zacznij od filmu, który w razie czego możesz zdobyć ponownie. Potem obejrzyj go i przewiń w kilku miejscach. Wtedy wybierz: „Wygląda dobrze, usuń oryginał” albo „Przywróć oryginał”."""), (
    Group(("Buttons", "Przyciski"), (
        Button("cc-look", ("Look for CC in the picture",), ("/api/items/cc",),
               ("Looks for CC in all files of the selected titles, without measuring the subtitles.", "Szuka CC we wszystkich plikach zaznaczonych tytułów, bez mierzenia napisów."), ("In the bar for selected titles.", "Na pasku zaznaczonych tytułów."), NO,
               ("Yes. Up to 10 titles right away, more in the working hours.", "Tak. Do 10 tytułów od razu, więcej w godzinach pracy."), NOTHING),
        Button("cc-cut", ("Cut CC", "Cut CC ({cc})"), ("/api/files/cut-cc", "/api/items/cut-cc"),
               ("Takes the CC out of the video, as described above. With a number: out of all such files of the season or title, one after another.", "Wycina CC z filmu, tak jak opisano wyżej. Z liczbą: ze wszystkich takich plików sezonu lub tytułu, po kolei."),
               ("Next to a file with “CC in the picture”, when it can be cut. For seasons and titles when there are at least two. In the bar for selected titles only while the list is filtered by “CC in the picture”.", "Przy pliku z „CC w obrazie”, gdy da się wyciąć. Przy sezonie i tytule, gdy takich plików jest co najmniej dwa. Na pasku zaznaczonych tytułów tylko wtedy, gdy lista jest przefiltrowana po „CC w obrazie”."),
               ("Yes, **the video**. The original stays next to it. " + DRY_OFF[0], "Tak, **film**. Oryginał zostaje obok. " + DRY_OFF[1]), ("Yes. It reads and writes the whole video.", "Tak. Czyta i zapisuje cały film."), ("“Bring back the original”, as long as you haven't deleted it.", "„Przywróć oryginał”, dopóki go nie usuniesz.")),
        Button("cc-ignore", ("Ignore the CC",), ("/api/files/cc-ignore",),
               ("Napisync stops pointing out the CC in this video. The file leaves the filter “CC in the picture”, the weekly report and “Cut CC” for many files. The CC stay in the video, so a player may still show them. When another video takes its place, Napisync looks again.",
                "Napisync przestaje przypominać o CC w tym filmie. Plik znika z filtra „CC w obrazie”, z raportu tygodniowego i ze zbiorczego „Wytnij CC”. CC zostają w filmie, więc odtwarzacz nadal może je pokazywać. Gdy w jego miejscu pojawi się inny film, Napisync sprawdzi go od nowa."),
               ("Next to a file with “CC in the picture”.", "Przy pliku z „CC w obrazie”."), NO, NO, ("“Stop ignoring”, in the same place.", "„Przestań ignorować”, w tym samym miejscu.")),
        Button("cc-heed", ("Stop ignoring",), ("/api/files/cc-heed",),
               ("Points out the CC of this video again.", "Znowu przypomina o CC w tym filmie."), ("Next to a file with “CC in the picture, ignored”.", "Przy pliku z „CC w obrazie, ignorowane”."), NO, NO, ("Press “Ignore the CC” again.", "Kliknij ponownie „Ignoruj CC”.")),
        Button("cc-keep", ("Looks good, delete the original",), ("/api/changes/*/drop-original",),
               ("Deletes the original video that was kept after cutting out the CC, and frees the space. Napisync first looks whether the new video is in its place.", "Usuwa oryginalny film zachowany po wycięciu CC i zwalnia miejsce. Napisync najpierw sprawdza, czy nowy film jest na swoim miejscu."),
               ("After cutting, on the page of the title and in “History”.", "Po wycięciu, na stronie tytułu i w „Historii”."), ("Yes, it deletes the kept original. " + DRY_OFF[0], "Tak, usuwa zachowany oryginał. " + DRY_OFF[1]), ("Yes.", "Tak."), FOREVER),
        Button("cc-back", ("Bring back the original",), ("/api/changes/*/restore",),
               ("Puts the original video back. The CC are in the picture again.", "Przywraca oryginalny film. CC znów są w obrazie."), ("After cutting, on the page of the title. In “History” the button is “Undo”.", "Po wycięciu, na stronie tytułu. W „Historii” ten przycisk to „Cofnij”."), ("Yes, the video.", "Tak, film."), ("Yes.", "Tak."), ("Cut the CC out again.", "Wytnij CC ponownie.")),
    )),
))

# ------------------------------------------------------------------ 10
KEYS = ("The address and the key belong together: a new address needs its key again, so that a saved key never goes to another server.",
        "Adres i klucz należą do siebie: nowy adres wymaga ponownego podania klucza, żeby zapisany klucz nigdy nie trafił na inny serwer.")
SETTINGS = Chapter("settings", ("Settings, section by section", "Ustawienia, dział po dziale"), (
    """Changes on the “Settings” page count only after you press “Save”. The exceptions are the theme and the animations, and buttons that create or delete something. Every saved change is in “History”, where you can undo it.

A field with the note “Set in the .env file.” can't be changed here. How to change it: [variables in the .env file](#ch-env).

If you aren't sure, leave the defaults. The ones worth looking at in the beginning are the languages, the working hours and, later, “Dry run”.""",
    """Zmiany na stronie „Ustawienia” liczą się dopiero po kliknięciu „Zapisz”. Wyjątki to motyw i animacje oraz przyciski, które coś tworzą lub usuwają. Każda zapisana zmiana jest w „Historii” i tam możesz ją cofnąć.

Pola z dopiskiem „Ustawione w pliku .env.” nie da się zmienić tutaj. Jak je zmienić: [zmienne w pliku .env](#ch-env).

Jeśli nie masz pewności, zostaw wartości domyślne. Na początku warto zajrzeć do języków i godzin pracy, a później do „Dry run”."""), (
    Group(("Buttons used in many places", "Przyciski z wielu miejsc"), (
        Button("save", ("Save",), ("#save-settings",),
               ("Saves all sections of the page at once. If a value isn't allowed, nothing is saved, and a message names the field. A number that is too big or too small is changed to the nearest allowed one.", "Zapisuje naraz wszystkie działy strony. Jeśli któraś wartość jest niedozwolona, nic się nie zapisze, a komunikat wskaże pole. Za duża lub za mała liczba zmienia się na najbliższą dozwoloną."),
               ("Always, at the top of “Settings”.", "Zawsze, na górze strony „Ustawienia”."), ("No, but what you allow here decides what Napisync may change later.", "Nie, ale to, na co tu pozwolisz, decyduje, co Napisync może później zmieniać."), NO, ("“Undo” next to the change in “History”.", "„Cofnij” przy tej zmianie w „Historii”.")),
        Button("copy", ("Copy",), ("data-copy", "#copy-key", "data-copy-text"), ("Copies the text next to it, or on the “Logs” page all the lines shown.", "Kopiuje tekst obok, a na stronie „Logi” wszystkie pokazane linie."), ("Next to addresses, new keys and tokens, and on “Logs”.", "Przy adresach, nowych kluczach i tokenach oraz na stronie „Logi”."), NO, NO, NOTHING),
        Button("window", ("Cancel", "Close"), ("js",), ("Closes the window and does nothing. Napisync asks before anything big or permanent. The other button in the window carries it out. The Esc key does the same as “Cancel”.", "Zamyka okno i nic nie robi. Napisync pyta przed wszystkim, co duże lub nieodwracalne. Drugi przycisk w oknie wykonuje czynność. Klawisz Esc działa jak „Anuluj”."),
               ("In every window with a question.", "W każdym oknie z pytaniem."), NO, NO, NOTHING),
    )),
    Group(("Appearance and language", "Wygląd i język"), (
        Setting("ui_language", "Language of the pages", "en", ("The language of the pages, the notifications and the weekly report. The languages of the subtitles are a separate setting.", "Język stron, powiadomień i raportu tygodniowego. Języki napisów to osobne ustawienie."),
                advice=("The language you read most easily.", "Język, w którym najwygodniej Ci czytać."), starts=SAVED, shown=("English", "angielski")),
        Setting("theme", "Theme", None, ("Light or dark pages. “System” does what your phone or computer does.", "Jasne lub ciemne strony. „Systemowy” robi to samo co telefon lub komputer."), starts=("At once. It is remembered in this browser only.", "Od razu. Zapamiętuje to tylko ta przeglądarka."), shown=("System", "Systemowy")),
        Setting("moves", "Animations", None, ("Smooth transitions and moving buttons.", "Płynne przejścia i ruch przycisków."), off=("The pages change without movement. Try this when an old phone is slow.", "Strony zmieniają się bez ruchu. Przydatne, gdy stary telefon działa wolno."),
                needs=("When your system asks for less motion, there are no animations, whatever you choose here.", "Gdy system prosi o mniej ruchu, animacji nie ma bez względu na ten wybór."), starts=("At once. It is remembered in this browser only.", "Od razu. Zapamiętuje to tylko ta przeglądarka."), shown=("on", "włączone")),
    )),
    Group(("Fixing: writing", "Naprawianie: zapis"), (
        Setting("dry_run", "Dry run", True, ("The main lock. While it's on, Napisync changes no file in the library and orders nothing from Bazarr.", "Główna blokada. Dopóki jest włączona, Napisync nie zmienia żadnego pliku w bibliotece i niczego nie zamawia w Bazarrze."),
                how=("Every place that writes asks this lock right before writing, so jobs that were already in the queue stop at it, too. Only undoing is allowed.", "Każde miejsce, które zapisuje, pyta o tę blokadę tuż przed zapisem, więc zatrzymuje ona także zadania, które już były w kolejce. Wolno tylko cofać."),
                advice=("On, until you have looked at the results of a few titles and trust them.", "Włączone, dopóki nie obejrzysz wyników kilku tytułów i im nie zaufasz."),
                on=("“Fix” only puts the correction on the “To apply” list. Buttons for Bazarr and for CC are greyed out.", "„Napraw” tylko wpisuje poprawkę na listę „Do zastosowania”. Przyciski Bazarra i CC są szare."),
                off=("Napisync may save. Nothing changes at that moment: fixes on the list wait for your “Apply”.", "Napisync może zapisywać. W tej chwili nic się nie zmienia: poprawki z listy czekają na „Zastosuj”."),
                needs=("For saving, `NAPISYNC_MEDIA_MODE=rw` in the .env file is needed as well.", "Do zapisu potrzebne jest też `NAPISYNC_MEDIA_MODE=rw` w pliku .env."), starts=SAVED),
        Setting("auto_fix", "Fix timing without asking", False, ("Napisync corrects simple cases in monitored titles by itself, after the check that found them.", "Napisync sam poprawia proste przypadki w monitorowanych tytułach, po sprawdzeniu, które je znalazło."),
                how=("""Simple means:

- the same shift everywhere, at most 30 seconds, or a known mistake in the frame rate
- measured in at least 4 spots, by the sound itself and not by comparing with another language
- the corrected subtitles pass the test at other spots

Everything else gets “Out of sync” and waits for you, unless [“Settle doubtful ones without asking”](#s-autopilot) is on, too. The original is kept, just as with “Fix”.""",
                     """Proste znaczy:

- wszędzie to samo przesunięcie, najwyżej o 30 sekund, albo znana pomyłka w liczbie klatek
- zmierzone w co najmniej 4 miejscach, z samego dźwięku, a nie z porównania z innym językiem
- poprawione napisy przechodzą kontrolę w innych miejscach

Cała reszta dostaje stan „Rozjechane” i czeka na Ciebie, chyba że włączone jest też [„Rozstrzygaj wątpliwe bez pytania”](#s-autopilot). Oryginał zostaje w kopii, tak jak przy „Napraw”."""),
                advice=("Off. Turn it on when you have fixed a dozen files by hand and were happy with every one.", "Wyłączone. Włącz, gdy naprawisz ręcznie kilkanaście plików i każdy wynik będzie dobry."),
                on=("Subtitles are corrected without a click, also after you press “Check” in a monitored title.", "Napisy są poprawiane bez kliknięcia, także po „Sprawdź” w monitorowanym tytule."), off=("Napisync only reports. You press “Fix”.", "Napisync tylko podaje wynik. „Napraw” klikasz samodzielnie."),
                needs=("Dry run off, and the title has to be monitored. In dry run nothing goes on the “To apply” list by itself, either.", "Wyłączony dry run i monitorowany tytuł. W dry run nic też samo nie trafia na listę „Do zastosowania”."), starts=NEXT),
        Setting("listen_whole", "Listen to the whole video when in doubt", True, ("When a check ends with “Needs review”, “Out of sync” or “Can't be fixed” in a monitored title, Napisync listens to the whole film and compares every line, instead of a few short clips.", "Gdy sprawdzenie w monitorowanym tytule kończy się stanem „Do oceny”, „Rozjechane” lub „Nie do naprawienia”, Napisync słucha całego filmu i porównuje każdą linię, a nie kilka krótkich fragmentów."),
                how=("""It finds things a few clips can't tell:

- any number of parts, when the subtitles were made for another cut
- a different speed and a different cut at the same time
- subtitles in which every line is off by its own amount
- translations, by the corrected subtitles in the language of the film or by the rhythm of speech

The correction is worked out from every other line and tried on the rest. It counts only when enough of those land in their place. Good results are never touched, and nothing is measured again because of it.""",
                     """Znajduje to, czego nie widać po kilku fragmentach:

- dowolną liczbę części, gdy napisy są do innego montażu
- inną prędkość i inny montaż naraz
- napisy, w których każda linia jest przesunięta inaczej
- przesunięcia w tłumaczeniach, na podstawie poprawionych napisów w języku filmu albo rytmu mowy

Poprawkę liczy z co drugiej linii i sprawdza na pozostałych. Liczy się tylko wtedy, gdy dość wiele z nich trafia na miejsce. Dobrych wyników nigdy nie rusza i nic nie jest przez to mierzone ponownie."""),
                advice=("On.", "Włączone."),
                on=("Doubtful files get one more job, after all checks. The film is read from the disk once, in one go. What was heard is kept, so other subtitles for the same film cost no more reading.", "Wątpliwe pliki dostają jeszcze jedno zadanie, po wszystkich sprawdzeniach. Film jest czytany z dysku raz, jednym ciągiem. To, co program usłyszał, zostaje, więc kolejne napisy do tego filmu nie wymagają czytania."),
                off=("Doubtful files wait for you after the usual check.", "Wątpliwe pliki czekają na Ciebie po zwykłym sprawdzeniu."),
                needs=("The working hours. Anime is left out.", "Godziny pracy. Anime jest pomijane."), starts=("Within a minute after “Save”, once the queue of checks is empty.", "W ciągu minuty po „Zapisz”, gdy kolejka sprawdzeń będzie pusta.")),
        Setting("autopilot", "Settle doubtful ones without asking", False, ("Saves what “Listen to the whole video when in doubt” has found, without a click.", "Zapisuje bez kliknięcia to, co znalazło „Przy wątpliwościach słuchaj całego filmu”."),
                how=("""For every doubtful file, in this order:

1. a shift or another speed
2. any number of parts
3. every line on its own
4. other subtitles from Bazarr, when “Look for better subtitles in Bazarr” is on

All corrections are worked out first, and only the one that passes the test is written. What is left goes to “Needs review” with the reason. The same attempt isn't repeated until the files change.""",
                     """Dla każdego wątpliwego pliku, w tej kolejności:

1. przesunięcie albo inna prędkość
2. dowolna liczba części
3. każda linia osobno
4. inne napisy z Bazarra, gdy włączone jest „Szukaj lepszych napisów w Bazarrze”

Wszystkie poprawki są najpierw liczone, a zapisywana jest tylko ta, która przejdzie kontrolę. Reszta trafia „Do oceny” z podanym powodem. Ta sama próba nie powtarza się, dopóki pliki się nie zmienią."""),
                advice=("Off, until you have fixed a few of these by hand and liked them. Then on.", "Wyłączone, dopóki kilku takich napraw nie sprawdzisz ręcznie. Potem włączone."),
                on=("Corrections that are ready already are saved, too, without listening again. When an update of Napisync brings a better way of correcting, files corrected this way are refined once more from what was heard, without reading the films.", "Zapisywane są też poprawki, które już są gotowe, bez ponownego słuchania. Gdy aktualizacja Napisync przyniesie lepszy sposób poprawiania, pliki poprawione w ten sposób są dopracowywane z zapisanego odsłuchu, bez czytania filmów."), off=("The correction waits: you press “Fix”.", "Poprawka czeka: klikasz „Napraw”."),
                needs=("Dry run off, a monitored title.", "Wyłączony dry run, monitorowany tytuł."), starts=("Within a minute after “Save”, once the queue of checks is empty.", "W ciągu minuty po „Zapisz”, gdy kolejka sprawdzeń będzie pusta.")),
        Setting("monitor_new", "Monitor new series and movies", False, ("Titles that you add to Sonarr or Radarr from now on are monitored from the beginning.", "Tytuły, które od teraz dodasz do Sonarra lub Radarra, są od początku monitorowane."),
                how=("When a sync finds a title for the first time, it switches monitoring on. The files are checked in the working hours, not at once.", "Gdy synchronizacja pierwszy raz znajdzie tytuł, włącza przy nim monitorowanie. Pliki są sprawdzane w godzinach pracy, nie natychmiast."),
                advice=("Off at first. On, when you want the whole library looked after.", "Na początku wyłączone. Włącz, jeśli Napisync ma pilnować całej biblioteki."),
                on=("Every new title is checked by itself.", "Każdy nowy tytuł jest sprawdzany sam."), off=("You press “Monitor” on the titles you want.", "„Monitoruj” klikasz przy wybranych tytułach."),
                needs=("Titles that are on the list already don't change. For those use “Select” and “Monitor”.", "Tytuły, które już są na liście, się nie zmieniają. Do nich użyj „Zaznacz” i „Monitoruj”."), starts=("From the next sync after you press “Save”.", "Od następnej synchronizacji po kliknięciu „Zapisz”.")),
        Setting("auto_generate_bad", "Generate new subtitles when the old ones can't be fixed", False, ("Whisper writes new subtitles for files that can't be fixed.", "Whisper pisze nowe napisy dla plików, których nie da się naprawić."), starts=NEXT, feature="GENERATE"),
        Setting("auto_generate_missing", "Generate subtitles when there are none", False, ("Whisper writes subtitles for files that have none.", "Whisper pisze napisy dla plików, które ich nie mają."), starts=NEXT, feature="GENERATE"),
        Setting("dubbarr_nodub", "Look after files without a dub (needs Dubbarr)", True, ("Files without sound in your language are checked first, even when the title isn't monitored.", "Pliki bez dźwięku w Twoim języku są sprawdzane w pierwszej kolejności, nawet gdy tytuł nie jest monitorowany."), starts=NEXT, feature="DUBBARR"),
        Setting("subs_only_mine", "Keep only subtitles in my language", False, ("Removes subtitles in other languages from monitored titles.", "Usuwa napisy w innych językach z monitorowanych tytułów."), starts=NEXT, feature="REMOVE_TRACKS"),
        Setting("subs_also_keep", "Also keep subtitles in", "", ("Languages that stay as well.", "Języki, które też mają zostać."), starts=NEXT, feature="REMOVE_TRACKS"),
        Setting("keep_sdh_forced", "Keep subtitles for the hearing impaired and forced ones", True, ("One of each kind in your language stays.", "Po jednych z każdego rodzaju w Twoim języku zostaje."), starts=NEXT, feature="REMOVE_TRACKS"),
        Setting("remove_bad_embedded", "Remove bad subtitle tracks from videos", False, ("Takes a bad subtitle track out of the video when Napisync has saved better ones.", "Usuwa z filmu złą ścieżkę napisów, gdy Napisync zapisał lepsze."), starts=NEXT, feature="REMOVE_TRACKS"),
    )),
    Group(("Fixing: Bazarr", "Naprawianie: Bazarr"), (
        Setting("bazarr_replace", "Look for better subtitles in Bazarr", False, ("When a check of a monitored title ends with “Can't be fixed”, Napisync asks Bazarr for other subtitles by itself.", "Gdy sprawdzenie monitorowanego tytułu kończy się wynikiem „Nie do naprawienia”, Napisync sam prosi Bazarra o inne napisy."),
                how=("It measures what Bazarr brings and keeps the first ones that fit. Otherwise the old ones stay. It never uses the blacklist. Files with “No subtitles” aren't part of this: Bazarr looks for those itself, or you press “Look in Bazarr”. “Out of sync” isn't, either, unless “Settle doubtful ones without asking” is on.",
                     "Mierzy to, co przyniesie Bazarr, i zostawia pierwsze, które pasują. W przeciwnym razie zostają stare. Nigdy nie używa czarnej listy. Nie dotyczy to plików w stanie „Brak napisów”: ich Bazarr szuka sam albo klikasz „Poszukaj w Bazarrze”. Nie dotyczy też stanu „Rozjechane”, chyba że włączone jest „Rozstrzygaj wątpliwe bez pytania”."),
                advice=("Off at first. On, when Bazarr is connected and you trust the results.", "Na początku wyłączone. Włącz, gdy Bazarr jest połączony i ufasz wynikom."),
                on=("Wrong subtitles are replaced without a click, within the daily limit.", "Złe napisy są podmieniane bez kliknięcia, w ramach dziennego limitu."), off=("You press “Look in Bazarr” yourself.", "„Poszukaj w Bazarrze” klikasz samodzielnie."),
                needs=("A connection to Bazarr, dry run off, a monitored title.", "Połączenie z Bazarrem, wyłączony dry run, monitorowany tytuł."), starts=NEXT),
        Setting("bazarr_set_profile", "Add titles to Bazarr when it doesn't have them", True, ("Before a search Napisync makes sure that Bazarr knows the title and has a language profile for it. Without a profile Bazarr can't look for anything.", "Przed szukaniem Napisync pilnuje, żeby Bazarr znał tytuł i miał dla niego profil językowy. Bez profilu Bazarr niczego nie znajdzie."),
                advice=("On.", "Włączone."), on=("A title without a profile gets one. From then on Bazarr also looks for its subtitles by itself. Napisync doesn't take the profile away again.", "Tytuł bez profilu go dostaje. Od tej pory Bazarr sam też szuka do niego napisów. Napisync nie zabiera potem tego profilu."),
                off=("For titles without a profile the search ends without a result.", "Dla tytułów bez profilu szukanie kończy się niczym."), needs=("Works for “Look in Bazarr” and human translations. “Other subtitles” doesn't set a profile.", "Działa dla „Poszukaj w Bazarrze” i ludzkich tłumaczeń. „Inne napisy” nie ustawiają profilu."), starts=("From the next search after you press “Save”.", "Od następnego szukania po kliknięciu „Zapisz”.")),
        Setting("bazarr_profile", "Language profile in Bazarr", "", ("Which profile such titles get: its name or its number in Bazarr.", "Który profil dostają takie tytuły: jego nazwa albo numer w Bazarrze."),
                empty=("Napisync takes a profile with only your language, or else the smallest one that includes it. The same happens when there is no profile of the name you entered.", "Napisync bierze profil tylko z Twoim językiem, a jeśli takiego nie ma, najmniejszy, który go zawiera. Tak samo robi, gdy nie ma profilu o podanej nazwie."),
                advice=("Empty, if you have one profile.", "Puste, jeśli masz jeden profil."), needs=("“Add titles to Bazarr when it doesn't have them”.", "„Dodawaj tytuły do Bazarra, gdy ich tam nie ma”."), starts=("From the next search after you press “Save”.", "Od następnego szukania po kliknięciu „Zapisz”.")),
        Setting("bazarr_candidates", "How many subtitles to try per file", 3, ("How many subtitles one search downloads and measures before it gives up.", "Ile napisów jedno szukanie pobiera i mierzy, zanim się podda."), limits=(1, 10), advice=("3.", "3."),
                higher=("A better chance, but each try is one of the downloads of the day and takes a few minutes of measuring.", "Większa szansa, ale każda próba zużywa jedno z dziennych pobrań i kilka minut na pomiar."), lower=("Quicker, but it gives up sooner.", "Szybciej, ale wcześniej się poddaje."),
                needs=("“Downloads per day”.", "„Ile pobrań dziennie”."), starts=("From the next search after you press “Save”.", "Od następnego szukania po kliknięciu „Zapisz”.")),
        Setting("bazarr_daily_limit", "Downloads per day", 20, ("How many subtitles Napisync orders through Bazarr in one day, for all files together. What Bazarr downloads by itself isn't counted here.", "Ile napisów Napisync zamawia przez Bazarra w ciągu jednego dnia, dla wszystkich plików razem. Tego, co Bazarr pobiera sam, tu się nie liczy."),
                how=("The day begins at midnight in your time zone. Orders beyond the limit wait for the next day. Translations don't count.", "Dzień zaczyna się o północy w Twojej strefie czasowej. Zlecenia ponad limit czekają na następny dzień. Tłumaczenia się nie liczą."), limits=(1, 1000),
                advice=("No more than your subtitle services allow. OpenSubtitles gives about 20 a day without a paid account.", "Nie więcej, niż pozwalają Twoje serwisy z napisami. OpenSubtitles daje bez płatnego konta około 20 dziennie."),
                higher=("More in one day, but the services may refuse, and then Bazarr itself goes without, too.", "Więcej w ciągu dnia, ale serwisy mogą odmówić, a wtedy zabraknie też samemu Bazarrowi."), lower=("Leaves downloads for Bazarr's own searches.", "Zostawia pobrania na własne szukanie Bazarra."), starts=SAVED),
    )),
    Group(("Subtitle languages", "Języki i napisy"), (
        Setting("languages", "Checked languages", {"subtitle_language": "eng", "second_language": "", "more_languages": []}, ("The languages whose subtitles are checked, the most important first. In the first steps the first two are called “First language” and “Second language”.", "Języki, w których sprawdzane są napisy, od najważniejszego. W pierwszych krokach dwa pierwsze to „Pierwszy język” i „Drugi język”."),
                how=("The first two are always measured with the sound. Further ones are first compared with those that are already in sync, which is quick, and measured with the sound only if that gives no clear yes.", "Dwa pierwsze zawsze są mierzone z dźwiękiem. Kolejne są najpierw porównywane z tymi, które już są zgodne, co trwa krótko, a z dźwiękiem mierzone tylko wtedy, gdy to nie da wyraźnego „tak”."),
                advice=("The languages you really use. If you have English subtitles for most films, English as the second language makes the results for others more certain.", "Języki, których naprawdę używasz. Jeśli do większości filmów masz napisy angielskie, angielski jako drugi język daje pewniejsze wyniki dla pozostałych."),
                higher=("Each language makes a check longer. Files that were already checked get the state “Not checked” in the new language, and monitored titles are checked again.", "Każdy język wydłuża sprawdzanie. Pliki już sprawdzone dostają w nowym języku stan „Niesprawdzone”, a monitorowane tytuły są sprawdzane ponownie."),
                lower=("The results of a removed language are hidden, not deleted. The subtitle files stay.", "Wyniki usuniętego języka są ukryte, nie skasowane. Pliki napisów zostają."), starts=SAVED, shown=("English only", "tylko angielski"),
                names=("languages", "subtitle_language", "second_language", "add-lang")),
        Button("lang-up", ("Move up: {x}",), ("data-up",), ("Moves the language one place up. The order decides which ones are measured with the sound.", "Przesuwa język o jedno miejsce w górę. Kolejność decyduje, które są mierzone z dźwiękiem."), ("Next to every language in “Checked languages”.", "Przy każdym języku na liście „Sprawdzane języki”."), NO, NO, ("Move another one up. Nothing counts before “Save”.", "Przesuń inny w górę. Nic się nie liczy przed „Zapisz”."), title=("Move up (arrow)", "Wyżej (strzałka)")),
        Button("lang-remove", ("Remove",), ("data-del",), ("Takes the language off the list. The subtitle files stay on the disk.", "Usuwa język z listy. Pliki napisów zostają na dysku."), ("Next to every language in “Checked languages”. The last one can't be removed.", "Przy każdym języku na liście „Sprawdzane języki”. Ostatniego nie da się usunąć."), NO, NO, ("“Add a language”. Its results come back.", "„Dodaj język”. Jego wyniki wracają."), title=("Remove (a language)", "Usuń (język)")),
        Button("lang-add", ("Add a language",), ("#add",), ("Adds the language chosen next to it at the end of the list.", "Dodaje na koniec listy język wybrany obok."), ("Under “Checked languages”.", "Pod listą „Sprawdzane języki”."), NO, NO, ("Remove it from the list.", "Usuń go z listy.")),
        Setting("home_language", "Audio that needs no subtitles", "", ("Your own language. A film in which everybody speaks it needs no subtitles, so it gets the state “Not applicable”.", "Twój własny język. Film, w którym wszyscy w nim mówią, nie potrzebuje napisów, więc dostaje stan „Nie dotyczy”."),
                how=("The state is given when the title was made in this language, when the video has sound only in it, or when subtitles in it are missing but there is a dub or a voice-over.", "Ten stan dostaje tytuł nakręcony w tym języku, film z dźwiękiem tylko w nim, a także film bez napisów w tym języku, ale z dubbingiem lub lektorem."),
                advice=("Your language, if it is also on the list of checked ones.", "Twój język, jeśli jest też na liście sprawdzanych."), empty=("Every film is checked, and missing subtitles are always reported.", "Sprawdzany jest każdy film, a brak napisów zawsze jest zgłaszany."),
                needs=("It works only for a language that is on the list of checked ones.", "Działa tylko dla języka, który jest na liście sprawdzanych."), starts=NEXT, shown=("None: always check", "Brak: zawsze sprawdzaj")),
        Setting("assume_untagged_sidecar", "A file with no language in its name is in the first language on the list", True, ("What to do with a file such as `Movie.srt`, whose name doesn't say which language it is.", "Co zrobić z plikiem takim jak `Film.srt`, którego nazwa nie mówi, jaki to język."),
                on=("The file is used when a checked language has no file of its own. It counts only for the first language on the list. The others don't use it.", "Plik jest używany, gdy sprawdzany język nie ma własnego pliku. Liczy się tylko dla pierwszego języka z listy. Pozostałe go nie używają."),
                off=("Such files are left out, and the language counts as “No subtitles” if there is nothing else.", "Takie pliki są pomijane, a język ma stan „Brak napisów”, jeśli nie ma nic innego."), advice=("On, if such files really are in your first language. Otherwise give them names such as `Movie.en.srt`.", "Włączone, jeśli takie pliki naprawdę są w pierwszym języku. W innym razie lepiej nadać im nazwy takie jak `Film.pl.srt`."), starts=NEXT),
        Setting("trust_disc_subs", "Trust subtitles from discs (PGS, VobSub)", True, ("How to treat picture subtitles from Blu-ray and DVD. They have no text, so only the rhythm of the lines can be compared with the speech.", "Jak traktować napisy obrazkowe z Blu-ray i DVD. Nie mają tekstu, więc da się porównać z mową tylko rytm linii."),
                on=("They count as good, unless a quick test shows a clear difference.", "Są uznawane za dobre, chyba że szybki test pokaże wyraźną różnicę."), off=("Whatever the test can't confirm gets “Picture subtitles only” and waits for you.", "To, czego test nie potwierdzi, dostaje stan „Tylko obrazkowe” i czeka na Ciebie."), advice=("On. Such subtitles are nearly always right.", "Włączone. Takie napisy prawie zawsze są dobre."), starts=NEXT),
        Setting("check_forced", "Check forced subtitles too", False, ("Forced subtitles translate only signs and lines in a foreign language. The word “forced” is in their name.", "Napisy wymuszone tłumaczą tylko tabliczki i kwestie w obcym języku. W ich nazwie jest słowo „forced”."),
                on=("They can be chosen for checking. Usually they have too few lines, so the result is often “Needs review”.", "Mogą zostać wybrane do sprawdzenia. Zwykle mają za mało linii, więc wynik to często „Do oceny”."), off=("They are left out. If a film has only these, it counts as “No subtitles”.", "Są pomijane. Jeśli film ma tylko takie, liczy się jako „Brak napisów”."), advice=("Off.", "Wyłączone."), starts=NEXT),
        Setting("clean_codes", "Remove junk codes from files", False, ("Some subtitle files contain codes such as `\\h` or `{\\i1}` that players show as text. This removes them after a check.", "Niektóre pliki napisów zawierają kody takie jak `\\h` albo `{\\i1}`, które odtwarzacze pokazują jako tekst. To ustawienie usuwa je po sprawdzeniu."),
                how=("Only in SRT and VTT files next to the video, in monitored titles. Words and times stay. The original goes to the backup.", "Tylko w plikach SRT i VTT obok filmu, w monitorowanych tytułach. Słowa i czasy zostają. Oryginał trafia do kopii."), advice=("Off. On, if you see such codes on the screen.", "Wyłączone. Włącz, jeśli widzisz takie kody na ekranie."),
                on=("**Files change without a click**, also those that are in sync. You can undo it in “History”.", "**Pliki zmieniają się bez kliknięcia**, także te zgodne. Możesz to cofnąć w „Historii”."), off=("The codes stay in the files.", "Kody zostają w plikach."), needs=("Dry run off.", "Wyłączony dry run."), starts=NEXT),
        Setting("anime_detect", "Treat anime differently", True, ("Subtitles for anime are usually translated from the Japanese, so the words of an English dub don't match them. For anime Napisync compares only times, with the original sound, and leaves out songs and on-screen text.", "Napisy do anime są zwykle tłumaczone z japońskiego, więc słowa angielskiego dubbingu do nich nie pasują. Przy anime Napisync porównuje tylko czasy, z oryginalnym dźwiękiem, i pomija piosenki oraz napisy na ekranie."),
                how=("A title counts as anime when Sonarr has it as “Anime”, when it has the tag or genre anime, or when it is a Japanese animation.", "Tytuł jest uznawany za anime, gdy Sonarr ma go jako „Anime”, ma tag lub gatunek anime albo jest japońską animacją."), advice=("On.", "Włączone."), off=("Anime is measured like everything else. Titles you set to “Always anime” stay anime.", "Anime jest mierzone jak wszystko inne. Tytuły ustawione na „Zawsze anime” zostają anime."), starts=NEXT),
        Setting("anime_auto_generate", "Generate anime subtitles without asking", False, ("Whisper may also write subtitles for anime by itself.", "Whisper może sam pisać napisy także do anime."), starts=NEXT, feature="GENERATE"),
        Setting("anime_dub_tolerance", "Allowed difference when there is only a dub (seconds)", 0.75, ("How far the subtitles of an anime may be off when the video has only a dub to compare with.", "O ile mogą się różnić napisy do anime, gdy w filmie jest tylko dubbing do porównania."), how=("The lines of a dub fit the mouths, not the original text, so they differ a little even from good subtitles.", "Kwestie dubbingu pasują do ruchu ust, a nie do oryginalnego tekstu, więc różnią się trochę nawet od dobrych napisów."),
                limits=(0.1, 2.0), advice=LEAVE, higher=("More files count as in sync, also some that are a little off.", "Więcej plików jest zgodnych, także takie, które trochę się różnią."), lower=("Good subtitles may be called out of sync.", "Dobre napisy mogą zostać uznane za rozjechane."), needs=("Only for titles treated as anime.", "Tylko dla tytułów traktowanych jak anime."), starts=NEXT),
    )),
    Group(("Connections", "Połączenia"), (
        Setting("sonarr_url", "Address", {"sonarr_url": "", "sonarr_api_key": ""}, ("Where Napisync finds Sonarr, for example `http://192.168.1.10:8989`, and the key to it. You find the key in Sonarr: Settings → General. Napisync only reads from Sonarr.", "Pod jakim adresem Napisync znajdzie Sonarra, na przykład `http://192.168.1.10:8989`, i klucz do niego. Klucz jest w Sonarrze: Settings → General. Napisync tylko czyta z Sonarra."),
                how=KEYS, empty=("“Series” stays empty or keeps the old list.", "„Seriale” są puste albo zostaje stara lista."), needs=("Use the address of the server, not `localhost`: inside the container that means Napisync itself.", "Podaj adres serwera, nie `localhost`: w kontenerze to sam Napisync."), starts=("Right after “Save”: Napisync gets the list of titles.", "Od razu po „Zapisz”: Napisync pobiera listę tytułów."), names=("sonarr_url", "sonarr_api_key"), title=("Sonarr: address and API key", "Sonarr: adres i klucz API")),
        Setting("radarr_url", "Address", {"radarr_url": "", "radarr_api_key": ""}, ("The same for Radarr, which has the movies, for example `http://192.168.1.10:7878`.", "To samo dla Radarra, w którym są filmy, na przykład `http://192.168.1.10:7878`."),
                how=KEYS, empty=("“Movies” stays empty or keeps the old list. One of the two programs is enough.", "„Filmy” są puste albo zostaje stara lista. Wystarczy jeden z tych dwóch programów."), starts=("Right after “Save”: Napisync gets the list of titles.", "Od razu po „Zapisz”: Napisync pobiera listę tytułów."), names=("radarr_url", "radarr_api_key"), title=("Radarr: address and API key", "Radarr: adres i klucz API")),
        Setting("bazarr_url", "Address", {"bazarr_url": "", "bazarr_api_key": ""}, ("The connection to Bazarr, for example `http://192.168.1.10:6767`. You find the key in Bazarr: Settings → General → Security.", "Połączenie z Bazarrem, na przykład `http://192.168.1.10:6767`. Klucz jest w Bazarrze: Settings → General → Security."),
                how=KEYS, empty=("Checking and fixing times work as usual. There is no search for other subtitles and no translation.", "Sprawdzanie i poprawianie czasów działają normalnie. Nie ma szukania innych napisów ani tłumaczenia."), starts=SAVED, names=("bazarr_url", "bazarr_api_key"), title=("Bazarr: address and API key", "Bazarr: adres i klucz API")),
        Setting("dubbarr_url", "Address", {"dubbarr_url": "", "dubbarr_api_key": ""}, ("The connection to Dubbarr.", "Połączenie z Dubbarr."), starts=SAVED, names=("dubbarr_url", "dubbarr_api_key"), title=("Dubbarr: address and API key", "Dubbarr: adres i klucz API"), feature="DUBBARR"),
        Setting("jellyfin_url", "Jellyfin address", {"jellyfin_url": "", "jellyfin_api_key": ""}, ("With this Jellyfin hears about new and corrected subtitles, and shows them after about a minute. Descriptions of titles come from Jellyfin, in the language used there.", "Dzięki temu Jellyfin dowiaduje się o nowych i poprawionych napisach i pokazuje je po około minucie. Opisy tytułów pochodzą z Jellyfina, w języku, który tam jest ustawiony."),
                how=("The key you create in Jellyfin: Dashboard → API Keys. " + KEYS[0], "Klucz tworzysz w Jellyfinie: Panel sterowania → Klucze API. " + KEYS[1]), empty=("Jellyfin finds the subtitles only when it scans the library.", "Jellyfin znajdzie napisy dopiero przy skanowaniu biblioteki."),
                needs=("If Jellyfin sees the files under other paths, fill in the paths for “Jellyfin and Plex”.", "Jeśli Jellyfin widzi pliki pod innymi ścieżkami, wypełnij ścieżki dla „Jellyfin i Plex”."), starts=SAVED, names=("jellyfin_url", "jellyfin_api_key"), title=("Jellyfin: address and API key", "Jellyfin: adres i klucz API")),
        Setting("plex_url", "Plex address", {"plex_url": "", "plex_token": ""}, ("Has Plex scan the folder of a video after its subtitles have changed. The author hasn't tried this with a real Plex.", "Zleca Plexowi przejrzenie folderu filmu po zmianie napisów. Autor nie próbował tego z prawdziwym Plexem."),
                empty=("Plex finds the subtitles when it scans the library.", "Plex znajdzie napisy przy skanowaniu biblioteki."), needs=("The paths for “Jellyfin and Plex”, when Plex sees the files elsewhere.", "Ścieżki dla „Jellyfin i Plex”, gdy Plex widzi pliki gdzie indziej."), starts=SAVED, names=("plex_url", "plex_token"), title=("Plex: address and token", "Plex: adres i token")),
        Button("test", ("Test",), ("data-test",), ("Tries the connection with what is in the fields now, before you save it. For Jellyfin it also compares the paths of the files. It saves nothing.", "Próbuje się połączyć z tym, co jest teraz w polach, zanim to zapiszesz. Przy Jellyfinie porównuje też ścieżki plików. Niczego nie zapisuje."),
               ("Next to the keys of Sonarr, Radarr, Bazarr and Jellyfin.", "Przy kluczach Sonarra, Radarra, Bazarra i Jellyfina."), NO, NO, NOTHING),
        Setting("path_mappings", "Sonarr and Radarr", "", ("Translates paths, when Sonarr or Radarr sees the library in another place than Napisync. One line for each folder: path in Sonarr, `=`, path in Napisync. In the first steps this field is called “Different paths”.", "Tłumaczy ścieżki, gdy Sonarr lub Radarr widzi bibliotekę w innym miejscu niż Napisync. Jedna linia na folder: ścieżka w Sonarrze, `=`, ścieżka w Napisync. W pierwszych krokach to pole nazywa się „Inne ścieżki”."),
                how=("Example: Sonarr says `/tv/Harbour`, and Napisync has the same folder at `/data/tv/Harbour`. The line is `/tv=/data/tv`. A scan also looks for missing folders by itself and adds a line when it is sure; you then find a note in “Activity”.", "Przykład: Sonarr podaje `/tv/Harbour`, a Napisync ma ten sam folder w `/data/tv/Harbour`. Linia to `/tv=/data/tv`. Skan sam też szuka brakujących folderów i dopisuje linię, gdy ma pewność; wpis o tym jest w „Aktywności”."),
                advice=("Empty. It's best when all programs see the library under the same path.", "Puste. Najlepiej, gdy wszystkie programy widzą bibliotekę pod tą samą ścieżką."), empty=("Paths are used as Sonarr and Radarr give them.", "Ścieżki są używane tak, jak podają je Sonarr i Radarr."), starts=SAVED, title=("Paths: Sonarr and Radarr", "Ścieżki: Sonarr i Radarr")),
        Setting("plex_path_mappings", "Jellyfin and Plex", "", ("The same for Jellyfin and Plex: path in Sonarr or Radarr, `=`, path in Jellyfin.", "To samo dla Jellyfina i Plexa: ścieżka w Sonarrze lub Radarrze, `=`, ścieżka w Jellyfinie."), advice=("Press “Test” at Jellyfin: it says whether the paths agree and what they should be.", "Kliknij „Test” przy Jellyfinie: powie, czy ścieżki się zgadzają i jakie powinny być."),
                empty=("Jellyfin and Plex get the paths of Sonarr and Radarr.", "Jellyfin i Plex dostają ścieżki z Sonarra i Radarra."), needs=("Only used when Jellyfin or Plex is connected.", "Używane tylko, gdy Jellyfin lub Plex jest połączony."), starts=SAVED, title=("Paths: Jellyfin and Plex", "Ścieżki: Jellyfin i Plex")),
        Setting("webhook_token", "Webhook token", "", ("With a webhook Sonarr and Radarr tell Napisync about a new file, so it needn't wait for the next scan. The addresses for this are shown here, and the token is the password they have to send.", "Dzięki webhookowi Sonarr i Radarr mówią Napisync o nowym pliku, więc nie trzeba czekać na następny skan. Tu są adresy do tego, a token to hasło, które muszą wysłać."),
                how=("In Sonarr and Radarr: Settings → Connect → Webhook. Enter the address, tick On File Import and On File Upgrade, switch on Show Advanced, and add the header `X-Webhook-Token` with the token.", "W Sonarrze i Radarrze: Settings → Connect → Webhook. Wpisz adres, zaznacz On File Import i On File Upgrade, włącz Show Advanced i dodaj nagłówek `X-Webhook-Token` z tokenem."),
                empty=("Webhooks are refused. New files are found by the scan.", "Webhooki są odrzucane. Nowe pliki znajduje skan."), needs=("New files are still checked only in monitored titles and in the working hours.", "Nowe pliki i tak są sprawdzane tylko w monitorowanych tytułach i w godzinach pracy."), starts=CLICK, names=("hook-token",), title=("Webhooks: addresses and token", "Webhooki: adresy i token"), shown=("no token", "brak tokenu")),
        Button("hook", ("Create a token", "Create a new token"), ("#new-hook",), ("Creates the token for webhooks and shows it once. Copy it right away. A new token replaces the old one, which stops working: enter the new one in Sonarr and in Radarr.", "Tworzy token do webhooków i pokazuje go jeden raz. Skopiuj go od razu. Nowy token zastępuje stary, który przestaje działać: wpisz nowy w Sonarrze i w Radarrze."),
               ("In “Connections”, under “Webhooks”.", "W dziale „Połączenia”, pod nagłówkiem „Webhooki”."), NO, NO, ("The old token doesn't come back. Create another one.", "Stary token nie wróci. Utwórz kolejny.")),
    )),
    Group(("Schedule", "Harmonogram"), (
        Setting("check_days", "Days", [0, 1, 2, 3, 4, 5, 6], ("On which days Napisync may work by itself.", "W które dni Napisync może pracować sam."), advice=("All days.", "Wszystkie dni."), off=("On the other days only what you click is done. At least one day has to stay chosen.", "W pozostałe dni robione jest tylko to, co klikniesz. Co najmniej jeden dzień musi zostać wybrany."),
                needs=("“Hours”.", "„Godziny”."), starts=SAVED, shown=("every day", "codziennie")),
        Setting("check_hours", "Hours", "10-19", ("The working hours: when Napisync may scan and check by itself. For example `10-19`, or `22-6` through the night.", "Godziny pracy: kiedy Napisync może sam skanować i sprawdzać. Na przykład `10-19` albo `22-6` przez noc."),
                how=("Measuring uses the processor and wakes the disks, so it stays in these hours. A job that isn't finished when they end stops and starts again in the next window. What you click runs at any hour.", "Pomiar zajmuje procesor i budzi dyski, więc mieści się w tych godzinach. Zadanie, które nie zdąży się skończyć, przerywa i zaczyna od nowa w następnym oknie. To, co klikniesz, działa o każdej porze."),
                advice=("Hours when the disks are awake anyway and nobody needs the full power of the server.", "Godziny, w których dyski i tak pracują, a nikt nie potrzebuje pełnej mocy serwera."),
                higher=("A longer window: the library is done sooner.", "Dłuższe okno: biblioteka będzie gotowa szybciej."), lower=("A shorter window: a big library takes longer.", "Krótsze okno: duża biblioteka potrwa dłużej."), empty=("Napisync may work all day and night.", "Napisync może pracować całą dobę."), needs=("“Days” and “Time zone”.", "„Dni” i „Strefa czasowa”."), starts=SAVED),
        Setting("quiet_hours", "Hours for generating subtitles", "10-19", ("When Whisper may write subtitles by itself.", "Kiedy Whisper może sam pisać napisy."), starts=SAVED, feature="GENERATE"),
        Setting("time_zone", "Time zone", "", ("The zone for the working hours, all times on the pages, the weekly report and the daily limit of downloads.", "Strefa dla godzin pracy, wszystkich godzin na stronach, raportu tygodniowego i dziennego limitu pobrań."), advice=("The zone you live in. Next to the field you see what time Napisync thinks it is.", "Strefa, w której mieszkasz. Obok pola widać, która jest godzina według Napisync."),
                empty=("The zone from `TZ` in the .env file.", "Strefa z `TZ` w pliku .env."), starts=SAVED, shown=("as on the server", "jak na serwerze")),
        Setting("scan_interval_min", "Library scan every (minutes)", 360, ("How often Napisync looks for new and changed files in monitored titles.", "Jak często Napisync szuka nowych i zmienionych plików w monitorowanych tytułach."), how=("A scan looks at the names, sizes and dates of files, which wakes the disks. Only files that are new or changed are then measured.", "Skan sprawdza nazwy, rozmiary i daty plików, co budzi dyski. Mierzone są potem tylko pliki nowe lub zmienione."),
                limits=(15, 10080), advice=("360, which is 6 hours. With webhooks even once a day (1440) is enough.", "360, czyli 6 godzin. Z webhookami wystarczy nawet raz dziennie (1440)."), higher=("The disks are woken less often, but changes are noticed later.", "Dyski budzą się rzadziej, ale zmiany są zauważane później."), lower=("Changes are noticed sooner, and the disks are woken more often.", "Zmiany są zauważane szybciej, a dyski budzą się częściej."),
                needs=("The scan waits for the working hours.", "Skan czeka na godziny pracy."), starts=("A shorter time within a minute after “Save”, a longer one after the next scan.", "Krótszy czas w ciągu minuty po „Zapisz”, dłuższy po następnym skanie.")),
    )),
    Group(("Measuring: when subtitles are in sync", "Pomiar: kiedy napisy są zgodne"), (
        Setting("accept_late", "At most this late (seconds)", 0.3, ("Subtitles that appear at most this long after the words still count as in sync.", "Napisy, które pojawiają się najwyżej o tyle po słowach, nadal są zgodne."), limits=(0.1, 2.0), advice=LEAVE,
                higher=("Fewer files are “Out of sync”, but some lines will visibly lag. A correction is also approved more easily.", "Mniej plików ma stan „Rozjechane”, ale część linii będzie widocznie spóźniona. Łatwiej też przechodzi kontrola poprawki."), lower=("More files need fixing. The measurement at one spot is only exact to about 0.2 s, so very low values report errors that aren't there.", "Więcej plików wymaga naprawy. Pomiar w jednym miejscu ma dokładność około 0,2 s, więc bardzo małe wartości zgłaszają błędy, których nie ma."), starts=NEXT),
        Setting("accept_early", "At most this early (seconds)", 0.7, ("Subtitles that appear at most this long before the words still count as in sync.", "Napisy, które pojawiają się najwyżej o tyle przed słowami, nadal są zgodne."), how=("The limit is wider than for late ones, because lines that come a little early are read without trouble. Many good subtitles are made that way.", "Granica jest szersza niż dla spóźnionych, bo linie trochę zbyt wczesne czyta się bez kłopotu. Tak robi się wiele dobrych napisów."), limits=(0.1, 2.0), advice=LEAVE,
                higher=("Fewer files are “Out of sync”, but the subtitles may give a joke away.", "Mniej plików ma stan „Rozjechane”, ale napisy mogą zdradzić puentę."), lower=("Good subtitles that start a little early may be reported.", "Dobre napisy, które zaczynają się trochę wcześniej, mogą zostać zgłoszone."), starts=NEXT),
        Setting("sync_tolerance", "Agreement of the measured spots (seconds)", 0.35, ("How close the measured spots have to be to each other before Napisync believes that it knows what is wrong.", "Jak blisko siebie muszą być zmierzone miejsca, żeby Napisync uznał, że wie, co jest nie tak."),
                how=("Example: 2.0, 2.1 and 1.9 seconds late at three spots agree, so it's a shift of 2 seconds. 2.0, 0.5 and 3.5 don't, so it isn't one. When only the rhythm of speech is compared, the value is at least 0.5.", "Przykład: spóźnienie 2,0, 2,1 i 1,9 sekundy w trzech miejscach się zgadza, więc to przesunięcie o 2 sekundy. 2,0, 0,5 i 3,5 się nie zgadza, więc nim nie jest. Gdy porównywany jest tylko rytm mowy, wartość wynosi co najmniej 0,5."),
                limits=(0.1, 2.0), advice=LEAVE, higher=("More results and fewer reviews, but they are less certain.", "Więcej wyników i mniej ocen, ale są mniej pewne."), lower=("More files go to “Needs review”.", "Więcej plików trafia do stanu „Do oceny”."), starts=NEXT),
    )),
    Group(("Measuring: samples", "Pomiar: próbki"), (
        Setting("check_clips", "Spots checked in a file", 5, ("At how many places of the video Napisync listens.", "W ilu miejscach filmu Napisync słucha."), how=("They are spread evenly over the film, where the subtitles have a lot of text. When a place has no speech, it tries another nearby. If the first spots don't show that all is well, it listens at more, up to about three times as many.", "Są rozłożone równo po całym filmie, tam, gdzie napisy mają dużo tekstu. Gdy w jakimś miejscu nikt nie mówi, próbuje obok. Jeśli pierwsze miejsca nie pokażą, że wszystko jest dobrze, słucha w kolejnych, nawet około trzy razy tylu."),
                limits=(3, 10), advice=("5.", "5."), higher=("A more certain result, but each check takes longer.", "Pewniejszy wynik, ale każde sprawdzenie trwa dłużej."), lower=("Quicker, but an error in one part of the film is easier to miss. With fewer than 4 good spots nothing counts as certain, so “Fix the certain ones” finds less.", "Szybciej, ale łatwiej przeoczyć błąd w jednej części filmu. Przy mniej niż 4 dobrych miejscach nic nie jest pewne, więc „Napraw pewne” znajdzie mniej."),
                needs=("“Fewest good spots for a result” can't be higher than this.", "„Najmniej dobrych miejsc do wyniku” nie może być większe."), starts=NEXT),
        Setting("min_clips", "Fewest good spots for a result", 3, ("A spot is good when it could really be measured. With fewer good ones than this the state is “Needs review”.", "Miejsce jest dobre, gdy naprawdę dało się je zmierzyć. Gdy dobrych jest mniej, stan to „Do oceny”."), limits=(2, 8), advice=("3.", "3."), higher=("Results are more certain, but more files go to review, above all films with little talking.", "Wyniki są pewniejsze, ale więcej plików trafia do oceny, głównie filmy, w których mało mówią."), lower=("Fewer reviews, but two spots are little to go by.", "Mniej ocen, ale dwa miejsca to mało."),
                needs=("If it's higher than “Spots checked in a file”, it's lowered when you save.", "Jeśli jest większe niż „Miejsca sprawdzane w pliku”, zmniejszy się przy zapisie."), starts=NEXT),
        Setting("clip_seconds", "Length of a sample (seconds)", 30, ("How long Napisync listens at one spot when it compares words.", "Jak długo Napisync słucha w jednym miejscu, gdy porównuje słowa."), limits=(15, 60), advice=("30.", "30."), higher=("More words at each spot, so fewer spots fail, but checks take longer.", "Więcej słów w każdym miejscu, więc mniej z nich odpada, ale sprawdzanie trwa dłużej."), lower=("Quicker, but there may be too few words to compare.", "Szybciej, ale słów do porównania może być za mało."),
                needs=("When the sound and the subtitles are in different languages, a sample always has 120 seconds, whatever you enter here.", "Gdy dźwięk i napisy są w różnych językach, próbka ma zawsze 120 sekund, bez względu na to ustawienie."), starts=NEXT),
        Setting("skip_edges_sec", "Skip the start and the end (seconds)", 120, ("How much at the beginning and at the end is left out when Napisync chooses its spots. There is mostly music and credits there.", "Jaka część na początku i na końcu jest pomijana przy wyborze miejsc. Zwykle jest tam muzyka i napisy końcowe."), how=("It's never more than a tenth of the film. In an episode of 20 minutes that is 120 seconds.", "Nigdy nie jest to więcej niż jedna dziesiąta filmu. W odcinku trwającym 20 minut to 120 sekund."),
                limits=(0, 600), advice=LEAVE, higher=("Useful for films with long openings. Errors near the ends are easier to miss.", "Przydatne przy filmach z długą czołówką. Łatwiej przeoczyć błędy przy końcach."), lower=("Napisync also listens close to the ends. 0 leaves nothing out.", "Napisync słucha też blisko końców. 0 niczego nie pomija."), starts=NEXT),
    )),
    Group(("Measuring: clips for review", "Pomiar: klipy do oceny"), (
        Setting("clips_auto", "Make the clips ahead of time", False, ("Makes the clips for the review page right after a check that ends with “Needs review”.", "Przygotowuje klipy na stronę oceny zaraz po sprawdzeniu, które kończy się stanem „Do oceny”."), advice=("On, if you review many files in a row. Otherwise off.", "Włączone, jeśli oceniasz wiele plików z rzędu. W innym razie wyłączone."),
                on=("“Review” opens at once, but clips are also made for files you never look at.", "„Oceń” otwiera się od razu, ale klipy powstają też dla plików, do których nigdy nie zajrzysz."), off=("The clips are made when you press “Review”. You wait a moment, and the disks may wake.", "Klipy powstają po kliknięciu „Oceń”. Trzeba chwilę poczekać, a dyski mogą się obudzić."), needs=("The working hours. In titles that aren't monitored it doesn't happen after “Check”.", "Godziny pracy. W tytułach niemonitorowanych nie dzieje się to po „Sprawdź”."), starts=NEXT),
        Setting("clip_max_mb", "Use at most (MB)", 1024, ("How much space all clips together may take in Napisync's data.", "Ile miejsca mogą zająć wszystkie klipy razem w danych Napisync."), limits=(50, 50000), advice=LEAVE, higher=("Older clips stay longer.", "Starsze klipy zostają dłużej."), lower=("Older clips go sooner, the oldest first. They can be made again.", "Starsze klipy znikają szybciej, od najstarszych. Można je przygotować ponownie."), starts=("When the next clips are made, or at the daily tidying up.", "Przy następnych klipach albo przy codziennym porządkowaniu.")),
        Setting("clip_max_days", "Keep for (days)", 14, ("After so many days clips are deleted. The same goes for saved texts of subtitles from inside videos, which make repeated checks quicker.", "Po tylu dniach klipy są usuwane. Tak samo zapamiętane teksty napisów wbudowanych w filmy, które przyspieszają ponowne sprawdzanie."), limits=(1, 365), advice=LEAVE, higher=("They stay longer and take more space.", "Zostają dłużej i zajmują więcej miejsca."), lower=("They go sooner. They can be made again.", "Znikają szybciej. Można je przygotować ponownie."), starts=("At the daily tidying up.", "Przy codziennym porządkowaniu.")),
        Button("clips-clear", ("Delete the clips",), ("/api/clips/clear",), ("Deletes all clips from Napisync's data. The videos in the library aren't touched.", "Usuwa wszystkie klipy z danych Napisync. Filmów w bibliotece nie rusza."), ("In “Measuring and clips”.", "W dziale „Pomiar i klipy”."), ("Only the clips.", "Tylko klipy."), NO, ("“Make the clips” makes them again.", "„Przygotuj klipy” robi je ponownie.")),
    )),
    Group(("Measuring: Whisper", "Pomiar: Whisper"), (
        Setting("whisper_device", "Device", "auto", ("Whisper is the program that turns speech into words. It can run on the processor (`cpu`) or on an NVIDIA graphics card (`cuda`).", "Whisper to program, który zamienia mowę na słowa. Może działać na procesorze (`cpu`) albo na karcie graficznej NVIDIA (`cuda`)."), how=("`auto` takes the card if it finds one, and the processor otherwise.", "`auto` bierze kartę, jeśli ją znajdzie, a w innym razie procesor."),
                advice=("auto.", "auto."), needs=("`cuda` needs a card and an image built for it. Without them checks end with an error.", "`cuda` wymaga karty i obrazu zbudowanego pod nią. Bez tego sprawdzanie kończy się błędem."), starts=NEXT),
        Setting("speech_engine", "Engine for checking", "whisper", (
                    "Which program listens to the samples and to whole films when subtitles are checked: Whisper or TinyASR (from Telegram).",
                    "Który program słucha próbek i całych filmów, gdy sprawdzane są napisy: Whisper czy TinyASR (od Telegrama)."),
                how=("TinyASR knows English, Spanish, Italian, Portuguese, Polish, Czech and Slovak. Other languages, and all writing of subtitles, go to Whisper. When it hears too few words in a part of a film, Whisper `small` listens to that part again.",
                     "TinyASR zna angielski, hiszpański, włoski, portugalski, polski, czeski i słowacki. Inne języki i całe pisanie napisów idą do Whispera. Gdy w części filmu usłyszy za mało słów, tę część jeszcze raz słucha Whisper `small`."),
                advice=("TinyASR on a processor. On 50 films it was several times faster than Whisper `small`, used about 125 MB of memory instead of about 1 GB, and more lines fell into place. Whisper with a graphics card.",
                        "TinyASR na procesorze. Na 50 filmach był kilka razy szybszy od Whispera `small`, zużywał około 125 MB pamięci zamiast około 1 GB, a więcej linii trafiało na swoje miejsce. Whisper z kartą graficzną."),
                needs=("TinyASR is in the image for processors, not in the one for NVIDIA cards. Changing it doesn't make Napisync check the library again.",
                       "TinyASR jest w obrazie na procesor, a nie w tym na karty NVIDIA. Zmiana nie sprawia, że Napisync sprawdza bibliotekę od nowa."),
                shown=("Whisper", "Whisper"), starts=NEXT),
        Setting("check_model", "Model for checking", "small", ("Which version of Whisper listens to the samples.", "Która wersja Whispera słucha próbek."), limits=None, advice=("small. It is already in the image.", "small. Jest już w obrazie."),
                higher=("`medium` and the `large` ones recognise more words, but on a processor they are several times slower and need more memory.", "`medium` i modele `large` rozpoznają więcej słów, ale na procesorze są kilka razy wolniejsze i potrzebują więcej pamięci."), lower=("`base` and `tiny` are quicker but hear fewer words, so more files go to review.", "`base` i `tiny` są szybsze, ale słyszą mniej słów, więc więcej plików trafia do oceny."),
                needs=("Any model other than `small` and `base` is downloaded from the internet once, when it is first used.", "Każdy model poza `small` i `base` jest raz pobierany z internetu, przy pierwszym użyciu."), starts=NEXT),
        Setting("generate_model", "Model for generating", "auto", ("Which version of Whisper writes new subtitles.", "Która wersja Whispera pisze nowe napisy."), starts=NEXT, feature="GENERATE"),
        Setting("max_line_chars", "Characters per subtitle line", 42, ("How long a line of generated subtitles may be.", "Jak długa może być linia wygenerowanych napisów."), limits=(20, 80), starts=NEXT, feature="GENERATE"),
        Setting("cpu_threads", "CPU threads", 0, ("How many parts of the work Whisper does at the same time.", "Ile części pracy Whisper robi jednocześnie."), limits=(0, 64), advice=("0. Then the number from `NAPISYNC_THREADS` in the .env file counts.", "0. Wtedy liczy się liczba z `NAPISYNC_THREADS` w pliku .env."),
                higher=("It helps only up to the number of cores the container may use. More than that makes it slower.", "Pomaga tylko do liczby rdzeni, których może używać kontener. Więcej spowalnia."), lower=("With 1 checking is slower, and other programs have more power.", "Przy 1 sprawdzanie jest wolniejsze, a inne programy mają więcej mocy."), needs=("`NAPISYNC_CPUS` in the .env file.", "`NAPISYNC_CPUS` w pliku .env."), starts=("When Whisper starts the next time, after it has been idle.", "Przy następnym uruchomieniu Whispera, po okresie bezczynności.")),
        Setting("whisper_idle_minutes", "Free the memory after (idle minutes)", 5, ("Whisper keeps its model in memory. When there has been nothing to do for so long, it is closed and the memory is free again.", "Whisper trzyma swój model w pamięci. Gdy przez tyle czasu nie ma nic do roboty, jest zamykany, a pamięć się zwalnia."), limits=(1, 240), advice=("5.", "5."), higher=("The next check starts a few seconds sooner, but the memory stays taken.", "Następne sprawdzenie rusza o kilka sekund szybciej, ale pamięć jest zajęta."), lower=("Memory is free sooner.", "Pamięć zwalnia się szybciej."), starts=SAVED),
    )),
    Group(("Backups", "Kopie"), (
        Setting("video_backup_days", "Keep video backups for (days)", 7, ("How long the original of a video is kept after a track was removed from it.", "Jak długo zostaje oryginał filmu po usunięciu z niego ścieżki."), limits=(1, 365), starts=SAVED, feature="REMOVE_TRACKS"),
        Button("backups-videos", ("Remove",), ("/api/backups/clear",), ("Deletes the originals of videos, for example after “Cut CC”. An original stays when its new video is missing or damaged.", "Usuwa oryginały filmów, na przykład po „Wytnij CC”. Oryginał zostaje, gdy brakuje nowego filmu albo jest on uszkodzony."),
               ("In “Backups”, next to “Delete the video backups”.", "W dziale „Kopie”, przy „Usuń kopie filmów”."), ("Yes, it deletes the kept originals. " + DRY_OFF[0], "Tak, usuwa zachowane oryginały. " + DRY_OFF[1]), ("Yes.", "Tak."), FOREVER, title=("Delete the video backups: Remove", "Usuń kopie filmów: Usuń")),
        Button("backups-all", ("Delete all",), ("/api/backups/clear",), ("Deletes the originals of all changes: subtitles and videos. After this none of the changes made so far can be undone. The files in the library stay as they are now.", "Usuwa oryginały wszystkich zmian: napisów i filmów. Potem nie da się cofnąć żadnej dotychczasowej zmiany. Pliki w bibliotece zostają takie, jakie są teraz."),
               ("In “Backups”, next to “Delete all backups”.", "W dziale „Kopie”, przy „Usuń wszystkie kopie”."), ("Yes, it deletes the kept originals. " + DRY_OFF[0], "Tak, usuwa zachowane oryginały. " + DRY_OFF[1]), ("Yes.", "Tak."), FOREVER, title=("Delete all backups: Delete all", "Usuń wszystkie kopie: Usuń wszystkie")),
    ), ("Originals of subtitles lie in the folder `originals` in Napisync's data and are kept until you delete them. “Access to the library” says whether Napisync may write there; it is looked at during scans of monitored titles.",
        "Oryginały napisów leżą w folderze `originals` w danych Napisync i zostają, dopóki ich nie usuniesz. „Dostęp do biblioteki” mówi, czy Napisync może tam pisać; sprawdza się to przy skanach monitorowanych tytułów.")),
    Group(("Notifications", "Powiadomienia"), (
        Setting("notify_urls", "Apprise addresses", "", ("Where to send messages: Discord, Telegram, ntfy, e-mail and others. One address per line, in the form of the Apprise program, for example `discord://…`.", "Dokąd wysyłać wiadomości: Discord, Telegram, ntfy, e-mail i inne. Jeden adres na linię, w zapisie programu Apprise, na przykład `discord://…`."),
                how=("Such an address contains a secret, so after saving you see only its end. Leave such lines as they are. To replace one, delete the line and enter the new address.", "Taki adres zawiera tajny token, więc po zapisaniu widać tylko jego koniec. Tych linii nie zmieniaj. Żeby wymienić adres, usuń linię i wpisz nowy."), empty=("Nothing is sent, and there is no weekly report.", "Nic nie jest wysyłane i nie ma raportu tygodniowego."), starts=SAVED),
        Button("notify-test", ("Send",), ("#test-notify",), ("Saves the settings and sends a test message to all addresses.", "Zapisuje ustawienia i wysyła próbną wiadomość na wszystkie adresy."), ("Next to “Test message”.", "Przy „Próbna wiadomość”."), NO, NO, ("A message that has been sent can't be taken back.", "Wysłanej wiadomości nie da się cofnąć.")),
        Setting("weekly_report", "Send the report", True, ("On Saturday at 19:00 you get a summary: what was fixed, what waits for you, what is missing. If the server was off then, it comes later, on Sunday at the latest.", "W sobotę o 19:00 przychodzi podsumowanie: co naprawiono, co czeka na Ciebie, czego brakuje. Jeśli serwer był wtedy wyłączony, przyjdzie później, najpóźniej w niedzielę."), advice=("On.", "Włączone."), off=("No report. You can still send one by hand.", "Bez raportu. Nadal możesz wysłać go ręcznie."), needs=("An address in “Apprise addresses”. It wakes no disks.", "Adres w „Adresy Apprise”. Nie budzi dysków."), starts=SAVED),
        Button("report-now", ("Send the report now",), ("/api/settings/send-report",), ("Sends the report with the present numbers to the saved addresses.", "Wysyła raport z obecnymi liczbami na zapisane adresy."), ("Next to “Report right now”.", "Przy „Raport na teraz”."), NO, NO, ("A message that has been sent can't be taken back.", "Wysłanej wiadomości nie da się cofnąć.")),
        Setting("notify_events", "Messages about single files", [], ("Messages that come right away: “Fixed subtitles”, “A file to review”, “A fix that failed”. Each has a switch of its own.", "Wiadomości, które przychodzą od razu: „Naprawione napisy”, „Plik do oceny”, „Nie udało się naprawić”. Każda ma osobny przełącznik."), advice=("Off, or only “A fix that failed”. The weekly report says the rest.", "Wyłączone albo tylko „Nie udało się naprawić”. Resztę powie raport tygodniowy."),
                on=("One message for each file. While a big library is being checked there can be many.", "Jedna wiadomość na każdy plik. Przy sprawdzaniu dużej biblioteki może ich być dużo."), needs=("An address in “Apprise addresses”.", "Adres w „Adresy Apprise”."), starts=SAVED, names=("notify_events",), shown=("none", "żadne")),
    )),
    Group(("Security", "Bezpieczeństwo"), (
        Setting("auth_method", "Login method", "forms", ("How you log in. “Form” is the login page of Napisync. “Browser window (Basic)” is the small window of the browser. “External (reverse proxy)” switches Napisync's own login off.", "Jak się logujesz. „Formularz” to strona logowania Napisync. „Okno przeglądarki (Basic)” to małe okno przeglądarki. „Zewnętrzne (reverse proxy)” wyłącza własne logowanie Napisync."),
                advice=("Form.", "Formularz."), needs=("Choose “External (reverse proxy)” only when another program in front of Napisync checks who comes in and nobody can reach the port directly. Otherwise **anybody in the network gets in**.", "„Zewnętrzne (reverse proxy)” wybierz tylko wtedy, gdy inny program przed Napisync sprawdza, kto wchodzi, i nikt nie dostanie się bezpośrednio do portu. W innym razie **wejdzie każdy z sieci**."), starts=SAVED, shown=("Form", "Formularz")),
        Setting("auth_required", "Require login", "enabled", ("Whether a login is needed on your home network, too.", "Czy logowanie jest potrzebne także w Twojej sieci domowej."), how=("With “Outside the local network” devices at home get in without a password, when they open Napisync by its IP address, a local name such as `nas.lan`, or one of the “Names of the server”.", "Przy „Poza siecią lokalną” urządzenia w domu wchodzą bez hasła, gdy otwierają Napisync przez adres IP, lokalną nazwę taką jak `nas.lan` albo jedną z nazw w „Nazwy serwera”."),
                advice=("Always. Otherwise every device at home, also a guest's phone, can change your subtitles and settings.", "Zawsze. W innym razie każde urządzenie w domu, także telefon gościa, może zmieniać napisy i ustawienia."), needs=("Through a reverse proxy a login is always needed. Without a login, a change of these settings needs the present password under “Change the account”.", "Przez reverse proxy logowanie jest potrzebne zawsze. Bez logowania zmiana tych ustawień wymaga obecnego hasła w „Zmiana konta”."), starts=SAVED, shown=("Always", "Zawsze")),
        Setting("local_names", "Names of the server", "", ("Your own names under which you open Napisync at home, separated by commas, for example `napisync.example.com`.", "Własne nazwy, pod którymi otwierasz Napisync w domu, oddzielone przecinkami, na przykład `napisync.example.com`."), how=("This protects you from foreign web pages that pretend to be at home. IP addresses and names such as `nas` or `nas.lan` are known without it.", "Chroni to przed obcymi stronami, które udają, że są w domu. Adresy IP i nazwy takie jak `nas` czy `nas.lan` są znane bez tego."),
                empty=("Fine for nearly everybody.", "Dobre prawie dla każdego."), needs=("Only matters with “Outside the local network”.", "Ma znaczenie tylko przy „Poza siecią lokalną”."), starts=SAVED),
        Setting("account", "Change the account", None, ("The name and the password you log in with. The present password is needed for every change here.", "Nazwa i hasło, którymi się logujesz. Do każdej zmiany potrzebne jest obecne hasło."), how=("The password is stored in a form from which it can't be read. If you forget it, it can't be shown to you.", "Hasło jest zapisane w postaci, z której nie da się go odczytać. Jeśli je zapomnisz, nie da się go pokazać."), advice=("A long password you don't use anywhere else. At least 8 characters.", "Długie hasło, którego nie używasz nigdzie indziej. Co najmniej 8 znaków."),
                starts=("With the button “Change account”, not with “Save”.", "Po kliknięciu „Zmień konto”, nie „Zapisz”."), names=("cred-user", "cred-current", "cred-pass")),
        Button("account-change", ("Change account",), ("#save-cred",), ("Saves the new name and password. All other browsers have to log in again.", "Zapisuje nową nazwę i hasło. Wszystkie inne przeglądarki muszą zalogować się ponownie."), ("In “Security”.", "W dziale „Bezpieczeństwo”."), NO, NO, ("Change it once more. The old password isn't kept.", "Zmień jeszcze raz. Stare hasło nie jest pamiętane.")),
        Setting("api_key", "API key", "", ("The key for your own scripts, sent in the header `X-Api-Key`. Whoever has it can do everything in Napisync, without a password.", "Klucz dla własnych skryptów, wysyłany w nagłówku `X-Api-Key`. Kto go ma, może w Napisync wszystko, bez hasła."), how=("Napisync makes a key at the first start. The page shows only its end.", "Napisync tworzy klucz przy pierwszym starcie. Strona pokazuje tylko jego koniec."), advice=("If you have no scripts, you don't need it.", "Jeśli nie masz skryptów, nie jest Ci potrzebny."), starts=CLICK, names=("api-key",), shown=("made by itself", "tworzy się sam")),
        Button("api-key-new", ("Create a new one",), ("#regen-key",), ("Makes a new API key and shows it once. The old one stops working at once.", "Tworzy nowy klucz API i pokazuje go jeden raz. Stary od razu przestaje działać."), ("In “Security”, next to “API key”.", "W dziale „Bezpieczeństwo”, przy „Klucz API”."), NO, NO, ("The old key doesn't come back.", "Stary klucz nie wróci.")),
    )),
    Group(("Diagnostics", "Diagnostyka"), (
        Button("diagnostics", ("Run the tests",), ("#run-diag",), ("Tests whether everything Napisync needs works: ffmpeg, Whisper, the graphics card and the folders of up to three titles. Start here when something doesn't work.", "Sprawdza, czy działa wszystko, czego potrzebuje Napisync: ffmpeg, Whisper, karta graficzna i foldery najwyżej trzech tytułów. Zacznij tutaj, gdy coś nie działa."), ("In “Diagnostics”.", "W dziale „Diagnostyka”."), NO, ("Yes. It looks at the folders.", "Tak. Zagląda do folderów."), NOTHING),
    )),
))

ENVIRONMENT = (
    Variable("NAPISYNC_DATA", "/opt/napisync/data", ("Required. The folder for Napisync's own data: the database, the originals of changed subtitles, the clips. Put it into your own backups.", "Wymagana. Folder na dane Napisync: bazę, oryginały zmienionych napisów, klipy. Uwzględnij go w swoich kopiach zapasowych.")),
    Variable("NAPISYNC_MEDIA", "/mnt/media", ("Required. The folder with your films and series on the server. Napisync sees it as `/data`.", "Wymagana. Folder z filmami i serialami na serwerze. Napisync widzi go jako `/data`.")),
    Variable("NAPISYNC_MEDIA_MODE", "ro", ("`ro`: Napisync can only read the library. `rw`: it may also write, when dry run is off.", "`ro`: Napisync może tylko czytać bibliotekę. `rw`: może też zapisywać, gdy dry run jest wyłączony.")),
    Variable("NAPISYNC_UID", "1000", ("The number of the user Napisync works as. That user has to be able to read the library, and to write there for fixes.", "Numer użytkownika, na którym działa Napisync. Musi on móc czytać bibliotekę, a do napraw także w niej pisać.")),
    Variable("NAPISYNC_GID", "1000", ("The same for the group.", "To samo dla grupy.")),
    Variable("TZ", "Etc/UTC", ("The time zone, for example `Europe/London`. The one in Settings comes first.", "Strefa czasowa, na przykład `Europe/Warsaw`. Pierwszeństwo ma ta z Ustawień.")),
    Variable("NAPISYNC_BIND", "0.0.0.0", ("The address of the server Napisync answers at. `0.0.0.0` means all of them, `127.0.0.1` only the server itself, for example behind a reverse proxy.", "Adres serwera, pod którym odpowiada Napisync. `0.0.0.0` oznacza wszystkie, `127.0.0.1` tylko sam serwer, na przykład za reverse proxy.")),
    Variable("NAPISYNC_PORT", "6465", ("The number after the colon in the address of the page. Change it when something else already uses it.", "Liczba po dwukropku w adresie strony. Zmień ją, gdy używa jej już coś innego.")),
    Variable("NAPISYNC_CPUS", "2", ("How many processor cores Napisync may use at most. More than 2 make it hardly any faster. More than the computer has, and Docker refuses to start it.", "Ilu rdzeni procesora Napisync może najwyżej używać. Więcej niż 2 prawie nie przyspiesza. Jeśli podasz więcej, niż ma komputer, Docker go nie uruchomi.")),
    Variable("NAPISYNC_MEMORY", "3g", ("How much memory it may use at most. 2 GB is the minimum: with less Whisper may break off.", "Ile pamięci może najwyżej zająć. Minimum to 2 GB: przy mniejszej Whisper może się przerywać.")),
    Variable("NAPISYNC_THREADS", "2", ("How many threads Whisper uses, as long as “CPU threads” in Settings is 0. Not more than cores.", "Ilu wątków używa Whisper, dopóki „Wątki procesora” w Ustawieniach to 0. Nie więcej niż rdzeni.")),
    Variable("FORWARDED_ALLOW_IPS", "127.0.0.1", ("The address of your reverse proxy, if you have one. Napisync believes only this address about who is visiting. Never enter `*`.", "Adres Twojego reverse proxy, jeśli go masz. Tylko temu adresowi Napisync wierzy, kto odwiedza stronę. Nigdy nie wpisuj `*`.")),
    Variable("NAPISYNC_LOCAL_NAMES", "", ("The same as [“Names of the server”](#s-local_names) in Settings. Needed here only when you want to create the account under such a name.", "To samo co [„Nazwy serwera”](#s-local_names) w Ustawieniach. Tutaj potrzebne tylko wtedy, gdy chcesz pod taką nazwą założyć konto.")),
    Variable("SONARR_URL", "", ("The address of Sonarr, instead of the field in Settings.", "Adres Sonarra, zamiast pola w Ustawieniach.")),
    Variable("SONARR_API_KEY", "", ("The key of Sonarr.", "Klucz Sonarra.")),
    Variable("RADARR_URL", "", ("The address of Radarr.", "Adres Radarra.")),
    Variable("RADARR_API_KEY", "", ("The key of Radarr.", "Klucz Radarra.")),
    Variable("BAZARR_URL", "", ("The address of Bazarr.", "Adres Bazarra.")),
    Variable("BAZARR_API_KEY", "", ("The key of Bazarr.", "Klucz Bazarra.")),
    Variable("JELLYFIN_URL", "", ("The address of Jellyfin.", "Adres Jellyfina.")),
    Variable("JELLYFIN_API_KEY", "", ("The key of Jellyfin.", "Klucz Jellyfina.")),
)
ENV_INTRO = ("""Some things have to be known before Napisync starts, so they aren't on the “Settings” page. They are in the file `.env` next to `docker-compose.yml` on the server.

After a change run `docker compose up -d` in that folder. `docker compose restart` isn't enough: it starts Napisync with the old values. A value from here comes before the one in Settings.""",
             """Niektóre rzeczy muszą być znane, zanim Napisync wystartuje, więc nie ma ich na stronie „Ustawienia”. Są w pliku `.env` obok `docker-compose.yml` na serwerze.

Po zmianie uruchom w tym folderze `docker compose up -d`. `docker compose restart` nie wystarczy: uruchamia Napisync ze starymi wartościami. Wartość stąd ma pierwszeństwo przed tą z Ustawień.""")
ENV_TITLE = ("Variables in the .env file", "Zmienne w pliku .env")

# ------------------------------------------------------------------ 11
ACCOUNT = Chapter("account", ("Account, messages and warnings", "Konto, komunikaty i ostrzeżenia"), (
    """Napisync has one account. You create it at the first start. After 5 wrong passwords in 5 minutes it asks you to wait. A login lasts 30 days in one browser.

### Where to look when something is wrong

- **“Activity”** says in plain sentences what Napisync has done and what failed.
- **“Logs”** has the technical details since the last start. Keys and passwords are hidden there.
- **“Diagnostics”** in Settings tests the most important parts.

### Warnings at the top of the page

- **“Library unavailable: the folder”**: the disk or the network share isn't there. Jobs wait, the results stay, and nothing counts as deleted. Napisync goes on by itself when the folder answers again.
- **“no longer lists”**: Sonarr or Radarr suddenly knows far fewer titles. That is mostly a fault there, so Napisync removes nothing until you confirm.
- **“has other titles under the numbers”**: Sonarr or Radarr was probably installed anew, or the address is wrong.

### Messages you may meet

- **“Switch dry run off first”**: the button would change files, and [dry run](#ch-dryrun) is on.
- **“The page is out of date. Reload it and try again.”**: the page has been open for long. Reload it.
- **“The present password is wrong.”**: enter it under “Change the account” in Settings.
- **“can't write next to the video”**: the library is read-only. See [Letting it save fixes](#ch-writing).""",
    """Napisync ma jedno konto. Zakładasz je przy pierwszym uruchomieniu. Po 5 błędnych hasłach w ciągu 5 minut prosi o odczekanie. Logowanie w jednej przeglądarce działa 30 dni.

### Gdzie szukać, gdy coś jest nie tak

- **„Aktywność”** mówi zwykłymi zdaniami, co Napisync zrobił i co się nie udało.
- **„Logi”** mają szczegóły techniczne od ostatniego startu. Klucze i hasła są w nich ukryte.
- **„Diagnostyka”** w Ustawieniach sprawdza najważniejsze części.

### Ostrzeżenia na górze strony

- **„Biblioteka niedostępna: folder”**: dysku albo folderu sieciowego nie ma. Zadania czekają, wyniki zostają i nic nie jest uznawane za usunięte. Napisync rusza dalej sam, gdy folder znów odpowie.
- **„nie podaje”**: Sonarr lub Radarr nagle zna dużo mniej tytułów. Zwykle to awaria po tamtej stronie, więc Napisync niczego nie usuwa, dopóki tego nie potwierdzisz.
- **„ma inne tytuły pod numerami”**: Sonarr lub Radarr był prawdopodobnie instalowany od nowa albo adres jest zły.

### Komunikaty, które możesz zobaczyć

- **„Najpierw wyłącz dry run”**: przycisk zmieniłby pliki, a [dry run](#ch-dryrun) jest włączony.
- **„Strona jest nieaktualna. Odśwież ją i spróbuj jeszcze raz.”**: strona była długo otwarta. Odśwież ją.
- **„Obecne hasło jest nieprawidłowe.”**: wpisz je w Ustawieniach, w „Zmiana konta”.
- **„nie może zapisać pliku obok filmu”**: biblioteka jest tylko do odczytu. Zobacz [Pozwolenie na zapis](#ch-writing)."""), (
    Group(("Buttons", "Przyciski"), (
        Button("setup", ("Save and continue",), ("setup.html",), ("Creates the account, logs you in and opens the first steps.", "Zakłada konto, loguje i otwiera pierwsze kroki."), ("Only once, at the first start.", "Tylko raz, przy pierwszym uruchomieniu."), NO, NO, ("You can change the account in Settings.", "Konto możesz zmienić w Ustawieniach.")),
        Button("login", ("Log in",), ("login.html",), ("Opens Napisync for this browser.", "Otwiera Napisync w tej przeglądarce."), ("On the login page.", "Na stronie logowania."), NO, NO, ("“Log out”.", "„Wyloguj”.")),
        Button("logout", ("Log out",), ("base.html",), ("Logs you out, in all browsers at once.", "Wylogowuje, od razu we wszystkich przeglądarkach."), ("At the bottom of the menu, when you log in with the form.", "Na dole menu, gdy logujesz się formularzem."), NO, NO, ("Log in again.", "Zaloguj się ponownie.")),
        Button("menu", ("Menu",), ("#menu-btn", "data-menu"), ("Shows or hides the menu.", "Pokazuje lub chowa menu."), ("At the top left, and on a phone also at the bottom right.", "Na górze po lewej, a na telefonie także na dole po prawej."), NO, NO, AGAIN),
        Button("tab", (), ("a:queue.html",), ("Switches between the lists: “Out of sync”, “No subtitles”, “Needs review”, “Being replaced”, “Fixed”. The numbers say how many subtitles are on each.", "Przełącza między listami: „Rozjechane”, „Brak napisów”, „Do oceny”, „W trakcie podmiany”, „Naprawione”. Liczby mówią, ile napisów jest na każdej."), ("At the top of these lists.", "Na górze tych list."), NO, NO, NOTHING, title=("The lists by state", "Listy według stanu")),
        Button("confirm-gone", ("Remove them from Napisync",), ("/api/library/confirm-removal",), ("Confirms that the missing titles are really gone from Sonarr or Radarr. Napisync forgets them and their results.", "Potwierdza, że brakujących tytułów naprawdę nie ma już w Sonarrze lub Radarrze. Napisync zapomina je razem z wynikami."), ("In the warning “no longer lists”.", "W ostrzeżeniu „nie podaje”."), ("No. The files on the disk stay.", "Nie. Pliki na dysku zostają."), NO, ("The results can't be brought back. If the titles return to Sonarr or Radarr, they have to be checked again.", "Wyników nie da się przywrócić. Jeśli tytuły wrócą do Sonarra lub Radarra, trzeba je sprawdzić ponownie.")),
        Button("confirm-new", ("Read the list anew",), ("/api/library/confirm-removal",), ("Takes the new list from Sonarr or Radarr. Napisync forgets the results of the titles whose numbers changed, and which of them it monitored.", "Bierze nową listę z Sonarra lub Radarra. Napisync zapomina wyniki tytułów, których numery się zmieniły, i to, które z nich były monitorowane."), ("In the warning “has other titles under the numbers”.", "W ostrzeżeniu „ma inne tytuły pod numerami”."), ("No. Earlier changes can still be undone.", "Nie. Wcześniejsze zmiany nadal można cofnąć."), NO, ("The results can't be brought back. First make sure that the address in Settings is right.", "Wyników nie da się przywrócić. Najpierw upewnij się, że adres w Ustawieniach jest dobry.")),
        Button("error-back", ("Back to Napisync",), ("a:error.html",), ("Leaves the page with an error and opens the list of series.", "Opuszcza stronę z błędem i otwiera listę seriali."), ("When something went wrong on a page.", "Gdy na stronie coś poszło nie tak."), NO, NO, NOTHING),
    )),
))

# ------------------------------------------------------------------ 12
FINAL = Chapter("final", ("What can't be undone", "Czego nie da się cofnąć"), (
    """Nearly everything can be undone in “History”. These things can't:

- **Deleting the original of a video**, with “Looks good, delete the original” or “Delete the video backups”.
- **Deleting all backups** in Settings. After that no earlier change can be undone.
- **An entry on Bazarr's blacklist** after “Look in Bazarr”. Napisync can't remove it, but you can do it in Bazarr.
- **A language profile** that Napisync gave to a title in Bazarr. You can change it in Bazarr.
- **Downloads of the day** that have been used up.
- **Notifications** that have been sent.
- **Old keys, tokens and passwords** after you have made new ones. Create new ones again.
- **Results of titles** you removed with “Remove them from Napisync” or “Read the list anew”. The files stay, and you can check them again.

Napisync's backups are no protection against a broken disk. Make your own copy of the library and of the folder from `NAPISYNC_DATA`.""",
    """Prawie wszystko da się cofnąć w „Historii”. Tych rzeczy nie:

- **Usunięcie oryginału filmu** przez „Wygląda dobrze, usuń oryginał” albo „Usuń kopie filmów”.
- **Usunięcie wszystkich kopii** w Ustawieniach. Potem nie da się cofnąć żadnej wcześniejszej zmiany.
- **Wpis na czarnej liście Bazarra** po „Poszukaj w Bazarrze”. Napisync go nie zdejmie, ale możesz to zrobić w Bazarrze.
- **Profil językowy**, który Napisync nadał tytułowi w Bazarrze. Możesz go zmienić w Bazarrze.
- **Dzienne pobrania**, które już zużyto.
- **Powiadomienia**, które już wysłano.
- **Stare klucze, tokeny i hasła** po utworzeniu nowych. Trzeba utworzyć kolejne.
- **Wyniki tytułów** usuniętych przez „Usuń je z Napisync” albo „Odczytaj listę od nowa”. Pliki zostają i możesz je sprawdzić ponownie.

Kopie Napisync nie chronią przed awarią dysku. Rób własną kopię biblioteki i folderu z `NAPISYNC_DATA`."""))

CHAPTERS = (START, STATES, LIBRARY, TITLE, REVIEW, HISTORY, TASKS, BAZARR, CC, SETTINGS, ACCOUNT, FINAL)
ENTRIES = tuple(e for c in CHAPTERS for g in c.groups for e in g.entries)
FIELDS = {name: e.key for e in ENTRIES if isinstance(e, Setting) for name in e.names or (e.key,)}      # a field on the page: the entry about it


def entry_of(field):
    return FIELDS.get(field, field)


# ------------------------------------------------------------------ putting it together
LANGS = ("en", "pl")
HEADS = {"when": ("When you see it", "Kiedy go widać"), "files": ("Changes files", "Zmienia pliki"), "disks": ("Wakes the disks", "Budzi dyski"), "undo": ("How to undo it", "Jak cofnąć"),
         "how": ("How it works", "Jak działa"), "default": ("Default", "Domyślnie"), "limits": ("Allowed", "Dozwolone"), "advice": ("Recommended", "Zalecane"), "higher": ("More", "Więcej"),
         "lower": ("Less", "Mniej"), "on": ("On", "Włączone"), "off": ("Off", "Wyłączone"), "empty": ("Empty", "Puste"), "needs": ("Depends on", "Od czego zależy"), "starts": ("Takes effect", "Kiedy zaczyna działać")}
_SHOWN = {True: ("on", "włączone"), False: ("off", "wyłączone"), "": ("empty", "puste")}


def visible(entry):
    return not getattr(entry, "feature", None) or getattr(features, entry.feature)


def label(key, lang):
    """A text of the page as a name: without its gaps and what stands around them."""
    with i18n.using(lang):
        return re.sub(r"\s*\(?\{\w+\}\)?:?|:?\s*\($", "", i18n.lookup(key)).strip()


def title(entry, lang):
    if entry.title:
        return entry.title[LANGS.index(lang)]
    keys = entry.labels if isinstance(entry, Button) else (entry.label,)
    return " / ".join(dict.fromkeys(label(k, lang) for k in keys if not k.startswith("(")))


def _number(x, lang):
    return str(x).replace(".", ",") if lang == "pl" else str(x)


def default(entry, lang):
    n = LANGS.index(lang)
    if entry.shown:
        return entry.shown[n]
    d = entry.default
    if isinstance(d, dict):
        d = next(iter(d.values()))
    return _SHOWN[d][n] if isinstance(d, (bool, str)) and d in _SHOWN else _number(d, lang)


def body(entry, lang):
    """What is said about one button or setting, without its name."""
    n = LANGS.index(lang)
    facts = []
    if isinstance(entry, Button):
        facts = [(k, getattr(entry, k)[n]) for k in ("when", "files", "disks", "undo")]
    else:
        if entry.how:
            facts.append(("how", entry.how[n]))
        facts.append(("default", default(entry, lang) + "."))
        if entry.limits:
            facts.append(("limits", (f"{_number(entry.limits[0], lang)} to {_number(entry.limits[1], lang)}." if n == 0 else f"od {_number(entry.limits[0], lang)} do {_number(entry.limits[1], lang)}.")))
        facts += [(k, getattr(entry, k)[n]) for k in ("advice", "higher", "lower", "on", "off", "empty", "needs", "starts") if getattr(entry, k)]
    return "\n\n".join([entry.does[n], *(f"**{HEADS[k][n]}:** {text}" for k, text in facts)])


def variables(lang):
    n = LANGS.index(lang)
    head = "| Variable | Default | Meaning |" if n == 0 else "| Zmienna | Domyślnie | Znaczenie |"
    return "\n".join([head, "|---|---|---|", *(f"| `{v.key}` | {f'`{v.default}`' if v.default else _SHOWN[''][n]} | {v.does[n]} |" for v in ENVIRONMENT)])


def contents(lang):
    """[{anchor, n, title, intro, groups: [{title, anchor, intro, entries: [{anchor, title, text}]}]}], all of it as Markdown."""
    i, out = LANGS.index(lang), []
    for n, c in enumerate(CHAPTERS, 1):
        groups = []
        for g in c.groups:
            entries = [{"anchor": e.anchor, "title": title(e, lang), "text": body(e, lang)} for e in g.entries if visible(e)]
            if entries:
                groups.append({"title": g.title[i], "anchor": "", "intro": g.intro[i] if g.intro else "", "entries": entries})
        if c is SETTINGS:
            groups.append({"title": ENV_TITLE[i], "anchor": "ch-env", "intro": f"{ENV_INTRO[i]}\n\n{variables(lang)}", "entries": []})
        out.append({"anchor": c.anchor, "n": n, "title": c.title[i], "intro": c.intro[i], "groups": groups})
    return out


HEADING = re.compile(r"### (.*?)(?: \{#([\w-]+)\})?$")


def _line(text):
    """The inside of a line, as HTML."""
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    text = re.sub(r"\[([^\]]+)\]\((#[\w-]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"`([^`]+)`", lambda m: "<code>" + re.sub(r"([_/.])(?=\w)", r"\1<wbr>", m[1]) + "</code>", text)


def html(text):
    """The little Markdown the texts above use. They are ours, and are escaped all the same."""
    out = []
    for block in text.split("\n\n"):
        rows = block.split("\n")
        if head := HEADING.fullmatch(block):
            out.append(f"<h3{f' id={chr(34)}{head[2]}{chr(34)}' if head[2] else ''}>{_line(head[1])}</h3>")
        elif all(r.startswith("- ") for r in rows):
            out.append("<ul>" + "".join(f"<li>{_line(r[2:])}</li>" for r in rows) + "</ul>")
        elif all(re.match(r"\d+\. ", r) for r in rows):
            out.append("<ol>" + "".join(f"<li>{_line(r.split('. ', 1)[1])}</li>" for r in rows) + "</ol>")
        elif all(r.startswith("|") for r in rows):
            cells = [[_line(x.strip()) for x in r.strip("|").split("|")] for r in rows]
            out.append('<div class="tablewrap"><table><thead><tr>' + "".join(f"<th>{x}</th>" for x in cells[0]) + "</tr></thead><tbody>" +
                       "".join("<tr>" + "".join(f"<td>{x}</td>" for x in r) + "</tr>" for r in cells[2:]) + "</tbody></table></div>")
        else:
            out.append(f"<p>{_line(' '.join(rows))}</p>")
    return "\n".join(out)


@lru_cache(8)
def _page(lang, _switched_on):
    return [{**c, "intro": html(c["intro"]), "groups": [{**g, "intro": html(g["intro"]) if g["intro"] else "", "entries": [{**e, "text": html(e["text"])} for e in g["entries"]]} for g in c["groups"]]}
            for c in contents(lang)]


def page(lang):
    """contents() for the page /help, as HTML."""
    return _page(lang, (features.GENERATE, features.REMOVE_TRACKS, features.DUBBARR))


ABOUT = ("""# Napisync manual

**English** | [Polski](INSTRUKCJA.md)

[Back to the README](../README.md) | [Installation](INSTALL.md)

What every button and every setting does. The same text is in the program, under “Help” in the menu, with a search box.

> [!TIP]
> New here? Read [chapter 1](#ch-start) and [chapter 2](#ch-states). The rest is for looking things up.

The pictures show a made-up library.

<!-- Made by tools/build_manual.py from app/help.py. Change it there, not here. -->""",
         """# Instrukcja Napisync

[English](MANUAL.md) | **Polski**

[Wróć do README](../README.pl.md) | [Instalacja](INSTALACJA.md)

Co robi każdy przycisk i każde ustawienie. Ten sam tekst jest w programie, w menu pod „Pomoc”, razem z wyszukiwarką.

> [!TIP]
> Pierwszy raz tutaj? Przeczytaj [rozdział 1](#ch-start) i [rozdział 2](#ch-states). Reszta służy do zaglądania w razie potrzeby.

Obrazki pokazują zmyśloną bibliotekę.

<!-- Made by tools/build_manual.py from app/help.py. Change it there, not here. -->""")
CONTENTS = ("Contents", "Spis treści")
INSIDE = ("In this chapter", "W tym rozdziale")
UP = ("Back to the contents", "Wróć do spisu treści")
# chapter -> the picture in docs/img at its beginning (.pl.png in the Polish file), and what is on it
PICTURES = {
    "start": ("first-steps", ("The first steps: the addresses and keys of Sonarr and Radarr", "Pierwsze kroki: adresy i klucze Sonarra i Radarra")),
    "library": ("library", ("The list of movies: covers, with the state of the subtitles in each language under them", "Lista filmów: okładki, a pod nimi stan napisów w każdym języku")),
    "title": ("item", ("The page of a movie: one language corrected, the other in sync, the measured spots below", "Strona filmu: jeden język poprawiony, drugi zgodny, niżej zmierzone miejsca")),
    "review": ("review", ("A review: a clip with subtitles in two languages, bars showing speech and lines, and the buttons to decide", "Ocena: klip z napisami w dwóch językach, paski mowy i linii oraz przyciski decyzji")),
    "history": ("change", ("Before and after: the same clip with the old and the new times of the subtitles", "Przed i po: ten sam klip ze starymi i nowymi czasami napisów")),
}


def _facts(text):
    """The short facts of an entry ("**Default:** on.") as one list, instead of a paragraph each. The long ones stay as they are."""
    out, blocks = [], text.split("\n\n")
    for n, b in enumerate(blocks):
        fact = re.match(r"\*\*[^*]+:\*\* ", b) and not (n + 1 < len(blocks) and re.match(r"- |\d+\. ", blocks[n + 1]))
        if fact and out and out[-1].startswith("- **"):
            out[-1] += "\n- " + b
        else:
            out.append("- " + b if fact else b)
    return "\n\n".join(out)


def markdown(lang):
    """The whole manual as one file for docs/."""
    i = LANGS.index(lang)

    def plain(text):        # GitHub needs an address of its own before a heading
        return "\n\n".join((f'<a id="{h[2]}"></a>\n\n' if h[2] else "") + f"### {h[1]}" if (h := HEADING.fullmatch(b)) else b for b in text.split("\n\n"))
    chapters = contents(lang)
    out = [ABOUT[i], '<a id="contents"></a>', f"## {CONTENTS[i]}", "\n".join(f"{c['n']}. [{c['title']}](#{c['anchor']})" for c in chapters)]
    for c in chapters:
        out += [f'<a id="{c["anchor"]}"></a>', f"## {c['n']}. {c['title']}"]
        if pic := PICTURES.get(c["anchor"].removeprefix("ch-")):
            out.append(f"![{pic[1][i]}](img/{pic[0]}{'.pl' if lang == 'pl' else ''}.png)")
        links = [f"- {g['title']}: " + ", ".join(f"[{e['title']}](#{e['anchor']})" for e in g["entries"]) if g["entries"] else f"- [{g['title']}](#{g['anchor']})" for g in c["groups"]]
        if links:
            out += [f"<details>\n<summary>{INSIDE[i]}</summary>", "\n".join(links), "</details>"]
        out.append(plain(c["intro"]))
        for g in c["groups"]:
            out += [*([f'<a id="{g["anchor"]}"></a>'] if g["anchor"] else []), f"### {g['title']}", *([plain(g["intro"])] if g["intro"] else [])]
            for e in g["entries"]:
                out += [f'<a id="{e["anchor"]}"></a>', f"#### {e['title']}", _facts(e["text"])]
        out.append(f"[↑ {UP[i]}](#contents)")
    return "\n\n".join(out) + "\n"
