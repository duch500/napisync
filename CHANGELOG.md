# Changelog

## Napisync 1.1.0 (in progress)

Queue:

- A click on one episode or film goes before big orders (a season, a whole title, “Fix the certain ones”). Until now it waited behind all of them. The job that is running isn't interrupted
- Clicking an episode that already waits in a big order moves it to the front. It isn't measured twice
- “First” next to a title or a season on Tasks, and on the title's page, puts it before the other big orders
- Checks that were waiting go on after a restart. Fixes, downloads, translations and cutting CC don't start again on their own

Checking and fixing:

- “Check everything” and “Check the whole season” leave out files that haven't changed since they were measured. “Check from scratch” measures them all. The first check after this update still measures everything. “Check” at a single file always measures
- When only the subtitles in one language have changed, those in the original language aren't listened to again. The others are listened to and compared with them, as before
- “Fix” goes by the last measurement if nothing has changed since. The correction is still confirmed by listening at other spots
- Fixing one language no longer measures again, and questions, what was fixed in the other one before
- When the original language isn't on your list, but its subtitles are there, Napisync listens to them all the same and compares the others with them. That makes results certain that weren't before. Those subtitles get no result and are never changed
- “Fix the certain ones” can do one language only. When more than one has certain ones, the button of a season, of a title and of a selection in the library opens a list: all languages, or one of them, each with its number of files. The other languages stay as they are, also when automatic fixing is on
- When subtitles have the same times as those in another language and only they are fixed, the sound is asked about the correction. Until now, “Fix” at such a file compared the two languages with each other, which always agreed

Bazarr:

- “Translate from English” says who will translate: Google Translate, Gemini or Lingarr, whichever is chosen in Bazarr. When Gemini has no key there, or Lingarr no address, a window says where to set it and nothing is ordered. Napisync doesn't keep the key, or ask for it

Title pages:

- “Out of sync” next to a season counts all episodes with subtitles out of sync in a language you check. Until now it left out those that “Fix the certain ones” doesn't take, so it could disappear while some were still off

Other:

- A link to GitHub Sponsors in Settings, next to the author. Nothing in the program asks for money or is paid

## Napisync 1.0.1

No change of the database, no new variables in `.env`.

Fixing:

- A good fix is refused less often. When one of the five spots listened to after a fix is beyond the limit, Napisync listens to five more and judges all of them together; at most one in five may be off. The limits themselves (0.3 s late, 0.7 s early) are the same
- A fix that doesn't check out leaves the file “Out of sync” and says why. Until now it became “Can't be fixed”, which sent you to Bazarr for other subtitles although only the times were in doubt. “Fix the certain ones” leaves such files out, “Fix” at the file tries again. Files marked like that by 1.0.0 go back to “Out of sync” once, after the update

Bazarr:

- Human translations that don't fit in the day's limit of downloads wait on a list and go on the next day, also after a restart. Until now they counted as not found. Tasks shows how many wait, and you can take them off the list
- Translations that are only partly done go first
- “Look in Bazarr” for a title that isn't monitored isn't dropped any more when it has to wait for the next day
- The limit is checked before the film is read, so sleeping disks stay asleep
- When a provider in Bazarr is resting (its own limit is used up), “nothing found” isn't taken for an answer: Napisync asks again the next day
- When Bazarr doesn't answer, the order waits an hour instead of counting as not found

## Napisync 1.0.0

Before this version the project audited itself, with the help of AI, in several rounds; nobody from outside has audited it. No change of the database, no new variables in `.env`.

Measuring:

- With subtitles in a second language that are in sync, all the lines are compared, from the first to the last. When only a part is off, for example one scene or the first few minutes, the file goes to “Needs review”, and the page says where, and which language it is, when the sound tells. Until now a few good spots could outvote such a part, even one that the audio had heard
- When a longer part of the file belongs to another film, the file goes to “Needs review”. Until now it could count as in sync, because the rest was right
- Subtitles made for 25 fps are recognised in films longer than about an hour and a half. Until now they were taken for another film's
- A single spot with several lines that plainly say “off” is no longer treated as noise
- Before a fix is approved, the beginning and the end of the film are listened to as well
- “Fix the certain ones” leaves out files where some part couldn't be compared at all
- One jump is no longer taken for a slow drift, and a plain shift in a very short episode is recognised as one

Files:

- After an older copy of the database was put back, new changes could overwrite the originals kept by earlier ones. Now every change has a number and a folder of its own
- “Undo” finds subtitles and films that Sonarr or Radarr has renamed since. When the film is another release by now, nothing is changed
- Files that came through Bazarr and were rejected are kept for 30 days in `rejected`, in case one of them was yours, saved at the same moment
- A UTF-8 file with a damaged character is left alone. Until now its other letters could be spoiled
- Positions on the screen in SRT files, and the times of single words in VTT files, move together with the lines

Stability:

- The queue goes on by itself after a full disk or a locked database, and the health check says when it can't
- When Sonarr is down, Radarr's films are still checked, and the other way round
- When ffmpeg can't read the sound, the page says so, and the next scan tries again. Until now it looked like a result
- ffmpeg or Whisper that hangs is stopped after a while, and at once with “Stop”
- Connections that never finish a request are let go, and stopping the container takes seconds

Clicks and messages:

- “Ignore” also takes the file off the “To apply” list
- Cancelling a search in Bazarr brings back the result from before it
- Buttons for many files count every language. Until now a missing language could be left out when another one was out of sync
- Clicking twice no longer downloads or translates twice
- “Monitor” looks again at files that were only reported on before
- Clearer texts, and no more Polish words on the English pages

Login:

- Where the local network needs no login, changing who gets in, or making an API key, needs the password
- An API key from `.env` is never sent to an address changed on the page. Change the address in `.env`, too
- Wrong passwords of others at the same address no longer lock out somebody logged in with “Basic”

Installing:

- The README gives the minimum and recommended hardware. A computer with one core needs two settings in `.env`
- Only finished versions become `latest`

## Napisync 0.9.5

No change of the database, no new variables in `.env`.

- “How long it will take” in one place: at the top of a series, and on Tasks for everything in the queue. It shows the whole title, its seasons and, after unfolding, each episode
- Subtitles with exactly the same times as others whose words were heard get exactly the same result. Until now a translation could count as in sync while the original it was made from was off, or stay undecided
- When many lines of a translation were left in English, the page says so clearly next to the file and lists such episodes at the top of the season
- “Cancelled by you” disappears as soon as the next check of that file starts

## Napisync 0.9.4

The rest of the fixes after the review of the code. No change of the database, no new variables in `.env`.

Files:

- Napisync doesn't write or delete through symbolic links that somebody put in place of its temporary files or its backup folder. The folder of a movie that is a link itself works as before
- A path from Sonarr or Radarr can't lead out of the mapped folder, and nothing is saved in Napisync's own folders or those of the system
- A subtitle file that somebody saves in the very moment Napisync makes one with the same name isn't overwritten (on a disk without hardlinks a tiny gap remains)
- Subtitles with tens of thousands of lines no longer keep the program busy for minutes. More than 100,000 lines are refused. Something that isn't an ordinary file is never read as subtitles
- With several movies in one folder, `Alien - Covenant.en.srt` is no longer taken for the subtitles of `Alien.mkv` when `Alien - Covenant.mkv` is there too
- When Sonarr or Radarr is set up again and its numbers mean other titles, Napisync asks first, because it may also be a wrong address. After you confirm, it forgets the old results and doesn't monitor what you didn't choose. Earlier changes can still be undone

Connections and login:

- Testing a connection no longer holds up all the other pages
- Requests and the answers of other programs have a size limit
- A password written into the address of a service isn't shown in the log or in History
- Settings say what the “External” login means
- The addresses for Dubbarr answer only when Dubbarr is set up

ffmpeg, Whisper and the image:

- ffmpeg opens only files, doesn't get the API keys, and what it says has a limit
- Whisper's models are fetched in exact versions, and only when they aren't there. Whisper's process doesn't get the API keys
- Clips, covers and kept texts leave at least 300 MB free on the disk with Napisync's data
- The image is built from exact versions of all libraries, with checksums. The published image is built again every week, to get the fixes of ffmpeg and Debian, and a new version is published only after the tests

## Napisync 0.9.3

How long it will take. No change of the database, no new variables in `.env`.

- Tasks show when the whole queue will be done. The page of a series shows it for the series, each season and each episode, with how many are left ("12 of 24 to go")
- The forecast goes by how long the last 50 jobs of each kind took, separately for movies and series and for a dry run. The first three jobs after the update are needed to learn that. It counts what waits before in the queue and the working hours, and it says so when background work is paused or the library doesn't answer
- Measurement details no longer say things like "72 of 71 line starts together". The results were right

## Napisync 0.9.2

More reliable measuring, after a scan of a whole series (279 episodes). No change of the database, no new variables in `.env`.

**Check your titles again after the update:** results from older versions stay as they are, but aren't fixed many at once.

- When the result isn't clear, Napisync listens at five to ten more places and reads all matched lines together. It tells a slow drift (24 → 23.976 fps), another cut and plain noise apart much better. Such files take longer to check
- Words heard in one language are the reference for the others. Subtitles translated from English have the same times, so they no longer count as proof that the English ones fit. The other way round, English that's off tells by how much the translation is off
- Subtitles line for line the same as those in another language, only shifted, are compared correctly. Until now this comparison was silently skipped
- “Fix the certain ones” corrects only what words were heard for. The others are counted, for you to look at one by one. The server keeps to this rule, not just the page
- An unclear measurement never sends for a replacement on its own: it's yours to judge
- A drift or a cut seen in one part of the film only, or no bigger than the measuring error, is no longer offered as a fix
- An audio track without a language is used for all subtitles once its words show that it's the original
- “In sync at most spots” says which spot is beyond the limit, and what the limit is
- Machine translations are recognised by their signature or by Bazarr's history. “Look for a human translation” asks Bazarr for subtitles written by people, measures them and corrects their timing. If none fits, the translation stays
- When another file in the same language is in sync, Napisync offers to use that one, not to put it aside

## Napisync 0.9.1

Fixes after a review of the code: no file gets lost, and logging in is stricter. The structure of the database doesn't change. One new, optional variable in `.env`: `NAPISYNC_LOCAL_NAMES`.

**After the update you have to log in again, once.**

Files:

- Downloads from Bazarr: a subtitle file you save yourself in the meantime is never deleted or taken for Bazarr's. When it has to give way, a copy stays and the change can be undone
- An error during saving no longer removes the copy before the old version is surely back in place
- “Delete all backups” waits its turn in the queue, deletes only files made by Napisync, and keeps the entry in History for a copy it couldn't delete
- Before an original movie is put back or deleted, Napisync checks that the other file is whole
- Paths are mapped on their own only when no title from a folder can be seen and at least two titles agree (or the only one, if there is just one). A mapping that leads away from folders that are in place is reported in “Activity”, not changed
- A file that says it's longer than a day isn't measured. A file that brought Napisync down twice waits until you press “Check”

Login and settings:

- Changing the account needs the present password and logs out other browsers. Logging out also logs out every browser
- With login required only “Outside the local network”, no login is needed only under an IP address, a local name (`nas`, `nas.lan`) and the names entered in Settings → Security → “Names of the server”. Under other names Napisync asks for the password. The same names are needed to create the first account
- A saved API key is only used with the address it was saved with. After changing the server or the port, enter the key again. An address that's removed takes its key along
- Settings are saved as a whole: if one field is wrong, nothing is saved
- The data folder can be opened only by the user Napisync runs as
- Newer minimum versions of the libraries

## Napisync 0.9.0

The first public version. From here on this list is in English; older entries are in Polish.

No change of the database, no new variables in `.env`.

- A ready image on GitHub: `ghcr.io/duch500/napisync`. `docker-compose.yml` uses it. To build it yourself, add `-f docker-compose.build.yml`
- Documentation in English and Polish, screenshots, issue forms
- Each image is tried out before it's published: from an empty folder to the first film measured by a real Whisper
- `.env.example` and `docker-compose.yml` are in English. Without `TZ` in `.env` the time zone is now UTC, not Poland's. It can be changed in Settings
- First steps: if a folder isn't found, but one of the same name is mounted elsewhere, Napisync tells you what to enter
- With English pages, a corrected copy of a track inside the video is called `Movie.Corrected by Napisync.en.srt`. With Polish pages, and for copies already made, the name stays
- Diagnostics no longer shows Polish words on English pages. Keys hidden in the logs are shown as `[***]`

## Napisync 0.8.0

Struktura bazy bez zmian. Nowych zmiennych w `.env` nie ma. Po aktualizacji strony zostają po polsku, a języki napisów bez zmian.

- Interfejs po angielsku i po polsku: strony, powiadomienia, raport i komunikaty błędów. Wybór w Ustawieniach → „Wygląd i język” oraz na stronie logowania. Nowa instalacja zaczyna po angielsku
- Kreator po założeniu konta: Sonarr i Radarr z testem, dostęp do folderów, języki napisów, godziny pracy i strefa czasowa. Można go otworzyć ponownie pod adresem `/welcome`
- Język, w którym napisy nie są potrzebne, i strefa czasowa są teraz ustawieniami
- Stare kodowania także dla cyrylicy, greckiego, tureckiego, języków bałtyckich, rumuńskiego, hebrajskiego, arabskiego, perskiego, tajskiego, japońskiego, koreańskiego i chińskiego. Gdy nie ma pewności, plik zostaje bez zmian
- Nieprzetłumaczone linie są wskazywane także w napisach w innych językach niż polski
- Języki inne niż polski i angielski sprawdzono tylko na zmyślonych tekstach, nie na prawdziwych bibliotekach

## Napisync 0.7.3

Struktura bazy bez zmian. Nowych zmiennych w `.env` nie ma.

- Przed cofnięciem widać, która wersja napisów jest teraz i która wróci: skąd jest, z kiedy i kilka jej linii
- Przyciski mówią „Wróć do poprzedniej wersji” i „Przywróć cofniętą wersję”
- Gdy trzeba najpierw cofnąć nowszą zmianę, Napisync mówi to od razu po kliknięciu
- „O programie” w ustawieniach: autorzy, program, na którym oparto Napisync, i licencja

## Napisync 0.7.2

Struktura bazy bez zmian. Nowych zmiennych w `.env` nie ma.

- Potwierdzenia pokazują się w oknie Napisync, a nie przeglądarki. Usuwanie jest wyróżnione, a na telefonie okno wysuwa się od dołu
- Cofnięcie pojedynczej zmiany napisów nie pyta o potwierdzenie, bo można je odwrócić w Historii
- Kliknięte szukanie w Bazarrze nie trafia do kolejki drugi raz
- „Inne napisy” mówią, że lista czeka w kolejce, gdy Bazarr zajmuje się czymś innym
- Po cofnięciu zmiany znowu widać, z jakiego wydania są napisy, a pomiar cofniętej wersji znika
- „Szczegóły pomiaru” zwijają pominięte miejsca
- Sekcja „Anime” pokazuje się tylko przy animacjach, tytułach japońskich i tam, gdzie ustawiono ją ręcznie

## Napisync 0.7.1

Struktura bazy bez zmian. Nowych zmiennych w `.env` nie ma.

- Klucz API tłumacza nie trafia już do Aktywności ani Logów. Bazarr podaje go w komunikacie o błędzie Gemini. Przy pierwszym starcie Napisync usuwa klucze z dawnych wpisów w bazie
- Gdy spóźnione tłumaczenie się nie uda, a Bazarr skasował przy tym plik, poprzednie napisy wracają same
- „Spóźnione napisy z Bazarra” pojawiają się w kolejce dopiero, gdy Bazarr skończył. Te zlecone kliknięciem nie czekają na godziny pracy
- Lista „Inne napisy” pokazuje się sama od razu po pobraniu
- Powód nieudanej podmiany albo tłumaczenia widać przy pliku, na przykład „Serwer Google jest przeciążony (503)”
- „Inne napisy” mówią, którego języka dotyczą, i mają przełącznik języków. Przy napisach z Bazarra widać serwis i nazwę wydania
- Góra strony osobno liczy zadania w kolejce i te, które czekają na godziny pracy. Przy tłumaczeniu widać procent i czas
- „Test” Jellyfina podaje nazwy plików, których Jellyfin nie zna, gdy jest ich najwyżej 3

## Napisync 0.7.0

Struktura bazy bez zmian. Nowych zmiennych w `.env` nie ma.

- Podmiana przez Bazarra czeka, aż Bazarr naprawdę skończy. Dotąd Napisync sprawdzał plik od razu, kasował swoją kopię, a napisy, które przyszły później, nie dały się cofnąć. Spóźniony plik też trafia do Historii i można go cofnąć
- Napisy z Bazarra są porównywane ze zgodnym drugim językiem, gdy sam dźwięk nie wystarczy
- „Inne napisy”: lista z Bazarra (serwis, wydanie, ocena), z której wybierasz sam. Niepewny wynik trafia do oceny
- „Przetłumacz z angielskiego”: tłumaczenie automatyczne przez Bazarra, tylko po kliknięciu i tylko gdy angielskie napisy są zgodne
- Raport tygodniowy w sobotę o 19:00 na adresy z Powiadomień (na przykład Discord). Wiadomości o pojedynczych plikach są domyślnie wyłączone, zapisane ustawienia zostają
- Adresy powiadomień są w ustawieniach zasłonięte, widać tylko ich końcówki
- Filtr „Uwagi do treści” w bibliotece: uszkodzone znaki, nieprzetłumaczone linie, długie przerwy
- Jellyfin i Plex: błąd odświeżania widać w Logach, a „Test” Jellyfina porównuje też ścieżki plików
- Codzienna kopia bazy jest sprawdzana, zanim zastąpi poprzednią. Nieudana kopia jest w Aktywności

## Napisync 0.6.0

Zmienia strukturę bazy (wersja 5). Kopia bazy powstaje sama przed zmianą. Nowych zmiennych w `.env` nie ma.

- Wykrywanie CC, czyli ukrytych napisów zaszytych w obrazie. Napisync szuka ich przy sprawdzaniu pliku, w 4 miejscach filmu. Filtr „CC w obrazie” w bibliotece, a „Zaznacz” → „Szukaj CC w obrazie” sprawdza wybrane tytuły
- „Wytnij CC” dla pojedynczego pliku albo zaznaczonych tytułów, tylko po kliknięciu i nigdy w dry run. Na razie H.264 w plikach MKV
- Zmienia się tylko znacznik CC w obrazie. Obraz, dźwięk, napisy, długość pliku i przewijanie zostają takie same
- Przed podmianą Napisync sprawdza kopię na dysku: sumę kontrolną, ścieżki, czas trwania, brak CC i obraz po przewinięciu. Każdy błąd zostawia oryginał na miejscu
- Oryginał zostaje w ukrytym folderze obok filmu, dopóki nie klikniesz „Wygląda dobrze, usuń oryginał”. „Przywróć oryginał” działa też w dry run

## Napisync 0.5.2

Baza i ustawienia bez zmian.

- Mały rozjazd (do 0,6 s w całym filmie), którego nie tłumaczy zła liczba klatek, trafia do oceny, bez propozycji naprawy

## Napisync 0.5.1

Baza i ustawienia bez zmian.

- Mała różnica między częściami filmu (do 0,6 s) nie oznacza już „innej wersji filmu”: taki wynik trafia do oceny, bez propozycji naprawy
- Propozycja naprawy z samego dźwięku jest porównywana ze zgodnym drugim językiem. Gdy ten mówi, że napisy pasują, wynik trafia do oceny
- „Szczegóły pomiaru” pokazują też, co wyszło z samego dźwięku, gdy zdecydowało porównanie z innym językiem

## Napisync 0.5.0

Baza i ustawienia bez zmian. Zmienia się wybór miejsc pomiaru, więc ponowne sprawdzenie może dać inny wynik niż dotąd.

- Pomiar trafia tam, gdzie naprawdę ktoś mówi. Dotąd program wybierał moment tuż po rozmowie (błąd był też w Subarrze)
- Film z małą liczbą dialogów: gdy równo rozłożone miejsca nie wystarczą, program szuka rozmów w całym filmie. Miejsca z jednej części filmu nie wystarczą do wyniku „zgodne”
- Porównanie języków działa w obie strony: angielskie napisy bez pewnego wyniku są porównywane z polskimi, które wyszły zgodne, a nie tylko odwrotnie. Każdy język nadal jest najpierw mierzony osobno
- Zła liczba klatek (na przykład 25 zamiast 23,976) jest rozpoznawana także w polskich tłumaczeniach
- Polecenie `python -m app.calibration` wypisuje tabelę: co zmierzył program, co powiedziałeś Ty i czy auto-naprawa zmieniłaby dobre napisy. Czyta tylko bazę

## Napisync 0.4.4

Baza i ustawienia bez zmian.

- Stan połączenia z Jellyfinem w lewym dolnym rogu
- Przycisk „Test” przy Jellyfinie pokazuje liczbę opisów i przykład, więc widać też ich język
- Po zapisaniu połączenia z Jellyfinem opisy pobierają się same

## Napisync 0.4.3

Baza i ustawienia bez zmian.

- „Napisy pasują” zostaje: „Sprawdź” nie nadpisuje Twojej oceny, dopóki film i napisy obok niego się nie zmienią. „Więcej” → „Cofnij ocenę” mierzy je od nowa
- Napisy ocenione przez Ciebie są wzorcem dla drugiego języka z tego samego filmu, gdy jego własny pomiar nie dał odpowiedzi. Każdy język nadal jest mierzony osobno

## Napisync 0.4.2

Baza i ustawienia bez zmian.

- Opisy filmów i seriali w języku z Jellyfina, jeśli jest połączony. Bez niego zostają opisy z Sonarra i Radarra
- Napisy wbudowane w film są czytane raz dla wszystkich języków i zapamiętywane, więc sprawdzanie i klipy dużych filmów trwają krócej
- Jedno odbiegające miejsce nie oznacza już „innej wersji filmu”: taki wynik trafia do oceny
- Połączenie z Jellyfinem działa też wtedy, gdy ma on wyłączony stary sposób logowania

## Napisync 0.4.1

Poprawki wyglądu. Baza i ustawienia bez zmian.

- Seriale i Filmy zajmują całą szerokość okna, okładki są większe na dużych ekranach
- Tytuł jest tylko pod okładką, a nie na niej
- Liczba tytułów stoi obok nagłówka
- Długi opis, np. „9 niesprawdzonych”, mieści się w swojej ramce
- „Wstrzymaj” nazywa się „Wstrzymaj pracę w tle” i ma wyjaśnienie po najechaniu

## Napisync 0.4.0

**Zmienia strukturę bazy** (wersja 4). Kopia powstaje sama: `backups/przed-migracja-v3-*.db`. Bez nowych zmiennych w `.env`.

**Ocena na słuch**
- Klipy po 10 sekund z oryginalnym dźwiękiem i dwoma językami napisów obok siebie, z paskami mowy i napisów na osi czasu
- Przesuwanie całości albo osobno początku i końca, od razu widoczne na klipie. Zapis idzie tą samą drogą co naprawa: kopia, historia, cofanie
- „Przed i po” na tym samym klipie dla każdej naprawy, z zatwierdzaniem i cofaniem
- Klipy powstają po kliknięciu (albo same, jeśli włączysz to w ustawieniach). Mają limit rozmiaru i wieku. Film pozostaje bez zmian

**Języki i pliki**
- Dowolna liczba języków zamiast dwóch. Trzeci i kolejne są najpierw porównywane z już zgodnymi napisami, a dźwięk jest odsłuchiwany dopiero w razie wątpliwości
- Każdy z kilku plików w tym samym języku ma własny wynik, a zbędny można odłożyć i przywrócić z Historii
- Informacja o liniach, które wyglądają na nieprzetłumaczone, o długich lukach i błędnych znakach. Sama informacja, bez zmian w pliku

**Interfejs**
- Po polsku, z motywem jasnym, ciemnym i systemowym, na telefon i komputer
- Seriale i Filmy jako okładki albo lista. Odcinek to jedna karta ze wszystkimi językami i jednym przyciskiem „Sprawdź”
- Postęp zadania na żywo: język i miejsce, np. 3 z 5
- Strona „Logi” z ukrytymi kluczami, hasłami i adresami powiadomień
- Ustawienia w sekcjach, z wyszukiwarką. Animacje można wyłączyć
- Powiadomienia po polsku
- Informacja o zapisie do biblioteki aktualizuje się od razu po zapisie

**Porządki**
- Zostają 3 ostatnie kopie bazy sprzed migracji, a wpisy o próbach w Bazarrze znikają razem z plikami

## Napisync 0.3.1

Poprawki bezpieczeństwa napisów. Baza i ustawienia bez zmian.

- Naprawa nie gubi już tekstu po pustej linii w środku kwestii, a kwestie sklejone bez pustej linii przesuwają się osobno
- Przed zapisem i przed dodaniem do listy „Do zastosowania” porównywany jest cały tekst i liczba kwestii. Różnica to odmowa zapisu i wynik „do oceny”
- Kwestia przesunięta przed początek filmu zostaje w pliku
- Plik w języku spoza listy (np. bułgarski, serbski) nie jest już brany za plik bez języka
- Przy dwóch plikach w tym samym języku wybór jest zawsze taki sam
- Uszkodzone znaki w nazwie sąsiedniego pliku nie blokują sprawdzania filmu
- Limit 20 MB na plik napisów. Złośliwie przygotowany tekst nie zawiesza programu
- Czasy, których nie da się odczytać, dają wynik „do oceny” z wyjaśnieniem

## Napisync 0.3.0

**Zmienia strukturę bazy** (wersja 3). Kopia powstaje sama: `backups/przed-migracja-v2-*.db`.

**Zapis**
- Kopia oryginału trafia do folderu danych (`originals/`), poza bibliotekę, z sumą kontrolną. Zostaje, dopóki sam jej nie usuniesz
- Nowe napisy powstają obok pod ukrytą nazwą i jednym ruchem zastępują stare, więc film ani przez chwilę nie jest bez napisów
- Plik zmieniony w trakcie pomiaru nie zostaje nadpisany
- Przerwany zapis (prąd, zatrzymany kontener, NAS) jest dokańczany albo wycofywany przy następnym zadaniu
- Poprawiona wersja napisów wbudowanych w film to osobny plik `<film>.Poprawione Napisync.pl.srt`. Film zostaje bez zmian
- Napisync nie uruchamia już jednorazowych napraw po starszych wersjach Subarra

**Historia i cofanie**
- Strona „Historia”: zmiany z widokiem przed i po, cofanie pojedynczo i całą partią, cofanie cofnięcia
- Gdy plik zmienił się poza Napisync, przywrócenie wymaga potwierdzenia, a obecna wersja trafia do kopii
- Zmiany ustawień też są w historii i można je cofnąć. Wartości kluczy i haseł nie są zapisywane
- „Fix” w dry run liczy i sprawdza poprawkę, ale tylko dodaje ją do listy „Do zastosowania”. Wyłączenie dry run niczego samo nie zapisuje

**Inne**
- Otwarta strona pokazuje nowe wyniki także przy rozwiniętych szczegółach
- Ustawienie „Keep original subtitles for (days)” zniknęło

## Napisync 0.2.0

**Zmienia strukturę bazy.** Przed zmianą Napisync sam robi kopię `backups/przed-migracja-*.db` w folderze danych. Pliki obserwowanych tytułów zostaną zmierzone jeszcze raz, w godzinach pracy.

**Dwa języki naraz**
- Osobny wynik dla napisów polskich i angielskich, bez przełączania w ustawieniach. Przyciski działają na jeden język
- Gdy dźwięk nie wystarcza, napisy polskie są porównywane z angielskimi z tego samego pliku, jeśli te są zgodne. Napisy z innego filmu trafiają do oceny
- Sprzeczne pomiary to wynik „do oceny”
- Stan „Nie dotyczy”: polskie produkcje, filmy tylko z polskim dźwiękiem oraz brak polskich napisów przy lektorze lub dubbingu

**Pomiar**
- Osobne progi: napisy spóźnione do 0,3 s i zbyt wczesne do 0,7 s są zgodne, tak samo dla każdego sposobu pomiaru. Strona pokazuje użyty próg
- Po naprawie napisy muszą mieścić się w progach, a typowy błąd musi spaść co najmniej o połowę
- Linia ucięta na początku fragmentu nie zafałszowuje już pomiaru

**Baza**
- Wersjonowane migracje: kopia, wszystko albo nic, odmowa startu z bazą z nowszej wersji
- `python -m app.timings "Tytuł"` wypisuje same czasy napisów i mowy, do testów na prawdziwych plikach

## Napisync 0.1.0

Pierwsza wersja forka, na podstawie Subarr 0.18.1. Struktura bazy bez zmian.

**Bezpieczeństwo plików**
- Dry run blokuje każdy zapis w jednym module i każdą zmianę w Bazarrze, także dla zadań, które już czekały w kolejce. Wyjątek: kliknięte przywrócenie oryginału
- Przerwane szukanie w Bazarrze przywraca poprzednie napisy
- Wyłączone na stałe: usuwanie ścieżek i napisów w innych językach, generowanie napisów Whisperem, współpraca z Dubbarrem
- Domyślnie wyłączone: automatyczna naprawa, automatyczna wymiana przez Bazarra, czyszczenie kodów
- Czarna lista Bazarra tylko po kliknięciu

**Pomiar**
- Rozpoznawanie Windows-1250 i ISO-8859-2. Niepewne kodowanie trafia do oceny, a plik zostaje bez zmian
- Pomiar względem ścieżki w języku oryginału, nigdy względem lektora. Bez pewnej ścieżki: do oceny
- Znane pary fps z tolerancją 0,0003 i dokładnym współczynnikiem korekty
- Naprawa bez pytania: co najmniej 4 punkty oraz znana para fps lub stałe przesunięcie do 30 s

**Biblioteka**
- Skany, webhooki i sprawdzanie w tle tylko w godzinach 10-19. Zadanie trwające o 19 przerywa się i wraca do kolejki
- Strony czytają tylko bazę i nie budzą dysków
- „Check all" działa od pierwszego wejścia na stronę filmu lub serialu
- Pusta odpowiedź lub nagły ubytek w Sonarrze albo Radarrze niczego nie usuwa bez potwierdzenia
- Niedostępny NAS to pauza: wyniki zostają, zadania czekają

**Dostęp**
- Obsługa reverse proxy przez `FORWARDED_ALLOW_IPS`. Ruch przez proxy zawsze wymaga logowania
- Webhook ma osobny token w nagłówku `X-Webhook-Token`. Klucz API w adresie już nie działa
- Klucze nie trafiają do przeglądarki ani do logów

**Wdrożenie**
- Własny `docker-compose.yml` i `.env.example`: biblioteka tylko do odczytu, UID/GID 1000, limity CPU i pamięci

# Subarr (do 0.18.1)

Subarr is created and maintained by [Jetring1992](https://github.com/Jetring1992). New versions are listed on the [Releases](https://github.com/Jetring1992/Subarr/releases) page, which starts at 0.16.3; earlier versions are below.

## 0.18.1 (2026-12-09)

- Remove other subtitles keeps your language's SDH and forced subtitles (setting, on by default); SDH files it had removed are put back from the backup folder; SDH tracks titled CC/HI/hearing are recognised

## 0.18.0 (2026-12-08)

- Generated subtitles: names the show's subtitles capitalise (and "I") are capitalised; learned per show; earlier generated subtitles fixed once

## 0.17.0 (2026-12-08)

- Settings → Backups: see how much room the backups take, and Clear video backups / Clear all backups

## 0.16.3 (2026-12-07)

- Releases: a GitHub release for every version, versioned images (`:0.16.3`, `:0.16.3-cuda`), and credits for Jetring1992 in the releases, images and README

## 0.16.2 (2026-12-06)

- Clean formatting codes out of every subtitle file Subarr checks (not just ones it wrote), once for the library and at each check; originals restorable

## 0.16.1 (2026-12-06)

- Clean ASS codes (`\h`, `\N`, `{\i1}`) out of SRT/VTT files Subarr writes; clean earlier ones once

## 0.16.0 (2026-12-05)

- Always write Show.en.srt (drop the extra-name option Bazarr can't read); rename existing files once; ask Bazarr to re-read shows after changes; Bazarr setup guide

## 0.15.2 (2026-12-04)

- Show/season buttons wrap instead of being cut off; episode rows stack on phones

## 0.15.1 (2026-12-04)

- Fix clean-up treating the subtitle Subarr wrote (re-timed/Bazarr/generated) as an extra; put back files it moved; count other subtitles, not episodes

## 0.15.0 (2026-12-04)

- Try Bazarr sets the title up in Bazarr (sync + a languages profile with your language) before searching; Remove other subtitles only counts files that have some

## 0.14.0 (2026-12-04)

- Tasks page: see what's running and queued, stop, cancel, run next, change a generation's model

## 0.13.0 (2026-12-04)

- Remove other subtitles button (episode, season, show); clean-up also removes duplicate files of your language once one checked out

## 0.12.2 (2026-12-03)

- Bazarr search crashing (HTTP 500): say why (no languages profile, show unknown to Bazarr, file not reachable) instead of the raw error, once

## 0.12.1 (2026-12-03)

- Bazarr: look up a file's Sonarr episode IDs when they weren't stored instead of giving up

## 0.12.0 (2026-12-03)

- Subtitle clean-up: keep only your language (one regular, one SDH, one forced), other languages out; Dubbarr follows Subarr's choice and can do the remux

## 0.11.0 (2026-12-03)

- Anime: check timing against the original audio, leave signs/songs/notes out, slack for dub-only, unclear dub falls back, Bazarr-only by default; per-show Auto/Always/Never

## 0.10.0 (2026-12-03)

- Bulk Fix all / Try Bazarr / Generate all in the library selection bar; failed Fix stops at Can't be fixed; fix episode page crash on results saved by older versions

## 0.9.2 (2026-12-03)

- Settings: Sonarr-style API key with Copy and Regenerate; real-port examples

## 0.9.1 (2026-12-03)

- Release the GPU when idle: Whisper runs in its own process

## 0.9.0 (2026-12-03)

- Connect to Dubbarr (optional): status both ways, shared audio info, take turns

## 0.8.0 (2026-12-03)

- Check All (monitored or not) and a library report

## 0.7.3 (2026-12-03)

- Select all / Clear in select mode (posters and table), readable Monitor button

## 0.7.2 (2026-12-03)

- Pick the Whisper model when generating too, not only when regenerating

## 0.7.1 (2026-12-02)

- Regenerate with another model (per episode and per season)

## 0.7.0 (2026-12-02)

- Better generated subtitles: name hints, keep old lines, model advice

## 0.6.2 (2026-12-02)

- Remove bad embedded tracks: also PGS, also after Bazarr; never a good one

## 0.6.1 (2026-12-02)

- Keep open sections and scroll position across refreshes; Expand/Collapse all

## 0.6.0 (2026-12-02)

- Fix all / Generate all / Check all per show and season; poster triangles

## 0.5.0 (2026-12-02)

- Ask Bazarr for a better subtitle before generating

## 0.4.0 (2026-12-02)

- Picture subtitles (PGS/VobSub): timing check, and trusted as good otherwise

## 0.3.0 (2026-11-30)

- Opt-in monitoring per show, and a schedule for automatic checks

## 0.2.0 (2026-11-30)

- Sonarr-style library to match Dubbarr: icon toolbar, filter menu, poster bars, select mode

## 0.1.0 (2026-11-30)

- Subarr: check subtitle sync, re-time or generate with Whisper

