<p align="center"><img src="app/static/logo.svg" width="96" alt="Logo Napisync"></p>

<h1 align="center">Napisync</h1>

<p align="center"><a href="README.md">English</a> | <b>Polski</b></p>

<p align="center"><a href="#szybki-start">Szybki start</a> · <a href="docs/INSTALACJA.md">Instalacja</a> · <a href="docs/INSTRUKCJA.md">Instrukcja</a> · <a href="CHANGELOG.md">Co nowego (po angielsku)</a></p>

Napisy spóźnione o dwie sekundy albo rozjeżdżające się coraz bardziej z każdą sceną psują film. Napisync znajduje je w bibliotece Sonarra i Radarra i poprawia ich czasy, tak żeby każda linia pojawiała się wtedy, gdy pada.

To aplikacja w przeglądarce, którą uruchamiasz u siebie, w jednym kontenerze Dockera. Rozpoznawanie mowy działa na Twoim komputerze, a karta graficzna nie jest potrzebna.

**Zgłoszenia błędów, pomysły i poprawki są bardzo mile widziane**: [tu jest napisane, jak je przesłać](#błędy-pomysły-i-poprawki-mile-widziane).

![Ta sama scena dwa razy. Po lewej napisy są spóźnione o 2,4 sekundy, więc każda linia pojawia się, gdy mówi już ktoś inny. Po prawej, po poprawce, każda linia pojawia się przy osobie, która ją mówi.](docs/img/before-after.pl.gif)

<sub>To rysunek, nie film. Paski pod obrazem pokazują, kiedy ktoś mówi i kiedy linia jest na ekranie.</sub>

> [!TIP]
> **Na początku tylko patrzy.** Tryb próbny (dry run) jest domyślnie włączony: Napisync sprawdza i podaje wyniki, ale nie zmienia żadnego pliku, dopóki tego trybu nie wyłączysz.

> [!CAUTION]
> **Bez zewnętrznego audytu, na własne ryzyko.** Kod, testy i dokumentację napisała w większości AI, pod kierunkiem autora. Autor decydował, co program ma robić, zatwierdzał kolejne etapy i testował go na prawdziwej bibliotece z ok. 800 filmami i odcinkami. Przed wersją 1.0 projekt sam przeprowadził audyt, też z pomocą AI; nikt z zewnątrz go nie audytował. Napisync zmienia pliki w Twojej bibliotece: błąd mógłby uszkodzić napisy, a „Wytnij CC” zapisuje film od nowa. Miej własną kopię i nie wystawiaj programu do internetu. Przeczytaj, co uruchamiasz. Bez żadnej gwarancji. Więcej w [SECURITY.md](SECURITY.md) (po angielsku).

## Co Ci daje

- **Znajduje to, co się nie zgadza.** Sprawdza osobno napisy w każdym języku i pokazuje wynik przy każdym filmie i odcinku.
- **Poprawia czasy.** Napisy stale spóźnione lub za wczesne, rozjeżdżające się przez złą liczbę klatek, zrobione do innej wersji filmu albo z kilkoma z tych wad naraz.
- **Pyta, gdy nie ma pewności.** Oglądasz kilka klipów po 10 sekund, w razie potrzeby przesuwasz napisy i decydujesz.
- **Pilnuje nowych plików.** Tytuły, które każesz monitorować, sprawdza w dozwolonych godzinach, więc w nocy dyski mogą spać.
- **Współpracuje z Bazarrem, jeśli go masz.** Bazarr to program, który pobiera napisy. Napisync może go poprosić o inne napisy albo o tłumaczenie i mierzy to, co przyjdzie.
- **Pilnuje dobrych napisów.** Mówi, gdy podmieni je inny program, i przywraca je jednym kliknięciem.
- **Znajduje ukryte napisy CC** zaszyte w obrazie. Niektóre odtwarzacze pokazują je razem z Twoimi napisami.

Czyta pliki SRT, ASS, SSA i VTT obok filmu oraz napisy tekstowe wbudowane w film. Nie tworzy napisów z mowy i nie odczytuje napisów obrazkowych (PGS, VobSub): przy nich sprawdza tylko czasy.

## Zobacz, jak działa

Otwórz tytuł, kliknij „Sprawdź”, potem „Napraw” i porównaj, jak było i jak jest:

![Nagranie programu: otwarcie filmu, „Sprawdź” znajduje polskie napisy spóźnione o 2,2 sekundy, „Napraw” je poprawia, a strona „Przed i po” pokazuje różnicę](docs/img/check-and-fix.pl.gif)

<sub>Prawdziwy program ze zmyśloną biblioteką. Czekanie jest skrócone: sprawdzenie prawdziwego pliku trwa kilka minut.</sub>

| Biblioteka | Jeden film |
|---|---|
| ![Lista filmów ze stanem napisów w każdym języku](docs/img/library.pl.png) | ![Strona filmu z wynikiem dla każdego języka i zmierzonymi miejscami](docs/img/item.pl.png) |
| **Ocena na krótkich klipach** | **Pierwsze kroki** |
| ![Strona oceny: klip z napisami w dwóch językach, paski mowy i linii oraz przyciski decyzji](docs/img/review.pl.png) | ![Pierwsze kroki: adresy i klucze Sonarra i Radarra](docs/img/first-steps.pl.png) |

<details>
<summary>Więcej: akceptowanie drobnych różnic i Napisync na telefonie</summary>

Suwakiem wybierasz, o ile napisy mogą się dla Ciebie różnić, a jeden przycisk akceptuje wszystkie, które się mieszczą. Pliki się nie zmieniają.

![Nagranie programu: suwak przesunięty na 0,7 sekundy, mieści się pięć odcinków, jedno kliknięcie je akceptuje](docs/img/small-differences.pl.gif)

<img src="docs/img/phone.pl.png" width="300" alt="Lista filmów na telefonie">

</details>

## Jak to działa

![Schemat: Sonarr i Radarr mówią, co jest w bibliotece. Szybkie sprawdzenie słucha 5 krótkich miejsc. Przy wątpliwościach Napisync raz słucha całego filmu i porównuje każdą linię. Wynik: zgodne, rozjechane, nie do naprawienia albo do oceny.](docs/img/how-it-works.pl.svg)

1. **Szybkie sprawdzenie.** Napisync słucha pięciu krótkich miejsc filmu. Model rozpoznawania mowy Whisper zapisuje słowa, a Napisync porównuje, kiedy padają i kiedy pojawiają się linie.
2. **Cały film, tylko przy wątpliwościach.** W monitorowanych tytułach raz słucha całego filmu i porównuje każdą linię. Tak znajduje dowolną liczbę cięć, złą prędkość i inny montaż naraz oraz napisy, w których każda linia jest przesunięta o inną wartość.
3. **Ty decydujesz, co dalej.** Domyślnie sam klikasz „Napraw”. Jeśli wyniki Ci się spodobają, możesz pozwolić Napisync pracować samodzielnie.

<details>
<summary>Więcej o mierzeniu</summary>

- Gdy napisy są w innym języku niż film, Napisync porównuje rytm mowy z chwilami, w których linie są na ekranie. Jeśli zgodne są napisy w drugim języku, porównuje jedne z drugimi linia po linii.
- „Zgodne” oznacza: spóźnione najwyżej o 0,3 sekundy i za wczesne najwyżej o 0,7 sekundy. Obie liczby możesz zmienić.
- Kilka miejsc to próbka. Gdy nie zgadza się tylko jedna scena, szybkie sprawdzenie może ją przeoczyć.
- Poprawka jest potwierdzana przed zapisem: w innych miejscach filmu albo, po odsłuchu całego filmu, na liniach, których nie użyto do jej wyliczenia.
- To, co Napisync usłyszał w całym filmie, zostaje zapamiętane, więc inne napisy do niego porówna bez ponownego czytania filmu.
- Anime nie jest słuchane w całości.
- Wszystko działa na Twoim komputerze. Dwa potrzebne modele Whispera, `small` i `base`, są już w obrazie, tak samo jak TinyASR (niżej: [Whisper czy TinyASR](#whisper-czy-tinyasr)).

</details>

**Jak dobrze to działa?** W bibliotece autora, która ma około 800 filmów i odcinków, liczba „Do oceny” spadła ze 137 do 4 w dwa dni od chwili, gdy wersja 1.2 zaczęła słuchać całych filmów. Poprawionych jest tam teraz 216 plików z napisami. To jedna biblioteka, a nie obietnica.

### Whisper czy TinyASR

Słuchać może jeden z dwóch modeli rozpoznawania mowy. Wybierasz go w Ustawienia > Whisper > **Silnik do sprawdzania**. Domyślny jest Whisper. Zmiana silnika nie powoduje ponownego sprawdzania biblioteki.

| | Whisper (`small`) | TinyASR |
|---|---|---|
| 5 miejsc w odcinku, i5-6500 na 2 rdzeniach | 69 s | 19 s |
| Pamięć podczas słuchania | ok. 1 GB | ok. 125 MB |
| Linie na swoim miejscu po odsłuchu całego filmu, 18 filmów i odcinków z pewnymi napisami | 79% | 92% |
| Języki | prawie 100 | angielski, hiszpański, włoski, portugalski, polski, czeski, słowacki |
| Karta graficzna NVIDIA | tak | nie, tylko procesor |
| Pisanie i tłumaczenie napisów | tak | nie, zawsze robi to Whisper |

Przy obu silnikach obce napisy, czyli napisy do innego filmu, były odrzucane tak samo (0 ze 100 przyjętych). TinyASR pochodzi od Telegrama i jest na licencji Apache 2.0.

**Co wtedy robi „Model do sprawdzania”?**

- Gdy silnikiem jest **Whisper**, to rozmiar Whispera, który słucha. `small` to dobry kompromis. `base` jest szybszy, ale słyszy mniej słów. Większe modele pobierają się z internetu przy pierwszym użyciu i na procesorze są kilka razy wolniejsze.
- Gdy silnikiem jest **TinyASR**, ten model słucha tylko tego, czego TinyASR nie umie: filmów w innych językach, na przykład japońskim. Przy odsłuchu całego filmu fragment, w którym TinyASR usłyszał za mało słów, drugi raz słucha zawsze Whisper `small`.

Na procesorze polecamy TinyASR, z kartą graficzną Whispera. Obraz na karty NVIDIA nie ma TinyASR.

## Autopilot, jeśli chcesz

Wszystkie te ustawienia są **wyłączone**, dopóki ich nie włączysz w Ustawieniach:

| Ustawienie | Co robi bez kliknięcia |
|---|---|
| „Naprawiaj czasy bez pytania” | Poprawia proste przypadki: wszędzie to samo przesunięcie albo znana pomyłka w liczbie klatek |
| „Rozstrzygaj wątpliwe bez pytania” | Zapisuje poprawkę znalezioną po odsłuchu całego filmu, jeśli przejdzie kontrolę. Reszta trafia do „Do oceny” |
| „Szukaj lepszych napisów w Bazarrze” | Prosi Bazarra o inne, gdy napisy są do innego filmu lub odcinka, i zostawia je tylko wtedy, gdy pasują |

Działają tylko w monitorowanych tytułach i tylko przy wyłączonym dry run. Najpierw napraw kilka plików ręcznie.

## Czego nigdy nie robi sam

- **Nie zmienia filmów.** Robi to tylko „Wytnij CC” i tylko po kliknięciu. Oryginał zostaje obok nowego filmu, dopóki go nie usuniesz.
- **Przy domyślnych ustawieniach nie zmienia napisów bez kliknięcia.**
- **Nie usuwa napisów w innych językach.**
- **Nie zapisuje niczego bez kopii.** Przed każdą zmianą oryginalne napisy trafiają do kopii poza biblioteką, a zmianę możesz cofnąć w Historii.

Kilku rzeczy nie da się cofnąć: usunięcia kopii, wpisu na czarnej liście Bazarra i wysłanego powiadomienia.

## Szybki start

**Potrzebne są:** Linux na 64-bitowym procesorze Intel lub AMD, Docker z Compose v2 oraz Sonarr 4 lub Radarr.

| | Minimum | Zalecane |
|---|---|---|
| Procesor | 1 rdzeń, sprawdzanie trwa około dwa razy dłużej | 2 rdzenie |
| Pamięć | 2 GB | 3 GB |
| Dysk | 6 GB: 4 GB na obraz, 2 GB na dane | 10 GB, bo przybywa kopii zmienionych napisów |

**1. Pobierz dwa pliki.** Uruchom te polecenia jako root albo dodaj przed nimi `sudo`:

```bash
mkdir -p /opt/napisync/data
cd /opt/napisync
curl -fLO https://raw.githubusercontent.com/duch500/napisync/main/docker-compose.yml
curl -fL -o .env https://raw.githubusercontent.com/duch500/napisync/main/.env.example
chown 1000:1000 data
chmod 700 data
chmod 600 .env
nano .env
```

<details>
<summary>Co robią te polecenia</summary>

- `mkdir -p` tworzy folder razem z brakującymi folderami nadrzędnymi
- `curl -f` przy błędzie kończy pracę, zamiast zapisać stronę z błędem, `-L` podąża za przekierowaniami, `-O` zostawia nazwę pliku, a `-o` nadaje inną
- `chown 1000:1000` oddaje folder użytkownikowi, na którym działa kontener
- `chmod 700` wpuszcza do folderu tylko tego użytkownika
- `chmod 600` pozwala czytać plik tylko właścicielowi
- `nano` otwiera plik w prostym edytorze: Ctrl+O zapisuje, Ctrl+X zamyka

</details>

**2. Uzupełnij `.env`.** Najważniejsze są te linie:

| Zmienna | Co wpisać |
|---|---|
| `NAPISYNC_MEDIA` | Folder z filmami i serialami na tym komputerze. Napisync widzi go jako `/data`, na razie tylko do odczytu |
| `NAPISYNC_UID`, `NAPISYNC_GID` | Użytkownik i grupa, którzy mogą czytać bibliotekę, zwykle 1000. Jeśli je zmienisz, podaj te same numery w `chown` |

Na komputerze z 1 rdzeniem ustaw też `NAPISYNC_CPUS=1` i `NAPISYNC_THREADS=1`, bo inaczej Docker nie uruchomi kontenera.

**3. Uruchom** (`-d` oznacza pracę w tle):

```bash
docker compose up -d
```

**4. Otwórz.** Wejdź na `http://192.168.1.10:6465`, wpisując adres swojego serwera, wybierz pod formularzem „Polski” i załóż konto. „Pierwsze kroki” zapytają o adres i klucz API Sonarra lub Radarra, foldery, języki i godziny pracy. Jeśli Napisync nie znajdzie folderu, zobacz [Ścieżki](docs/INSTALACJA.md#ścieżki).

**5. Sprawdź jeden film, który dobrze znasz.** Otwórz go i kliknij „Sprawdź”. Wynik pojawi się na tej samej stronie.

To, co klikniesz, rusza od razu. Praca w tle odbywa się tylko od 10:00 do 19:00, chyba że wybierzesz inne godziny. Gdy zaufasz wynikom, [instrukcja instalacji](docs/INSTALACJA.md#5-zapis-w-bibliotece) pokaże, jak pozwolić Napisync zapisywać poprawki.

> [!NOTE]
> **Aktualizujesz z wersji 1.1?** Biblioteki nie trzeba skanować od nowa: dobre wyniki zostają. Zobacz [Aktualizacja](docs/INSTALACJA.md#9-aktualizacja-i-powrót).

## Co sprawdzono

| | Stan |
|---|---|
| Napisy polskie i angielskie | Sprawdzone przez autora na prawdziwej bibliotece |
| Napisy w innych językach | Tylko na zmyślonych tekstach. [Potrzebne są zgłoszenia](https://github.com/duch500/napisync/issues/new?template=language.yml) |
| Sonarr 4, Radarr, Bazarr 1.6.2, Jellyfin 12 | Sprawdzone |
| Plex | Niesprawdzony przez autora |
| Wycinanie CC z obrazu (tylko H.264 w MKV) | Wypróbowane przez autora na jednym prawdziwym odcinku, który dobrze się odtwarza i przewija |
| Obraz dla linux/amd64 | Gotowy do pobrania |
| ARM (na przykład Raspberry Pi) | Brak obrazu |
| Karta graficzna NVIDIA (`Dockerfile.cuda`) | Niesprawdzona, bez gotowego obrazu |

Strony są po angielsku i po polsku.

## Dokumentacja

| Chcę | Przeczytaj |
|---|---|
| zainstalować, zaktualizować, połączyć Bazarra lub Jellyfina, użyć reverse proxy | [Instrukcja instalacji](docs/INSTALACJA.md) |
| rozwiązać problem | [Typowe problemy](docs/INSTALACJA.md#typowe-problemy) |
| wiedzieć, co robi przycisk, czy zmienia pliki i jak to cofnąć | [Instrukcja](docs/INSTRUKCJA.md), także w programie pod „Pomoc” |
| zrozumieć „Rozjechane” albo „Do oceny” | [Co znaczą stany](docs/INSTRUKCJA.md#ch-states) |
| ocenić i przesunąć napisy ze słuchu | [Ocena na klipach](docs/INSTRUKCJA.md#ch-review) |
| cofnąć zmianę | [Historia i cofanie](docs/INSTRUKCJA.md#ch-history) |
| zdobyć inne napisy albo tłumaczenie | [Bazarr](docs/INSTRUKCJA.md#ch-bazarr) |
| pozbyć się CC z obrazu | [CC w obrazie](docs/INSTRUKCJA.md#ch-cc) |
| wybrać dobrą wartość ustawienia | [Ustawienia, dział po dziale](docs/INSTRUKCJA.md#ch-settings) |
| zobaczyć, co się zmieniło | [CHANGELOG.md](CHANGELOG.md) (po angielsku) |

## Błędy, pomysły i poprawki mile widziane

Nie trzeba umieć programować, żeby pomóc. Pisz po polsku albo po angielsku.

| Masz | Gdzie |
|---|---|
| błąd albo napisy, które Napisync źle ocenił | [Zgłoś go](https://github.com/duch500/napisync/issues/new/choose) |
| pomysł albo coś, co jest niejasne lub wymaga za wielu kliknięć | [Napisz w Dyskusjach](https://github.com/duch500/napisync/discussions) |
| wyniki dla języka innego niż polski i angielski | [Zgłoszenie języka](https://github.com/duch500/napisync/issues/new?template=language.yml) |
| poprawkę w kodzie, dokumentach albo tłumaczeniu | [Otwórz pull request](https://github.com/duch500/napisync/pulls); jak to zrobić, opisuje [CONTRIBUTING.md](CONTRIBUTING.md) (po angielsku) |

Zanim wkleisz logi albo napisy, usuń klucze, tokeny, adresy, nazwiska oraz ścieżki plików, których nie chcesz pokazywać. Nie wysyłaj filmów chronionych prawem autorskim. Zwykle wystarczy kilka linii napisów.

Luki w zabezpieczeniach zgłaszaj prywatnie, tak jak opisuje [SECURITY.md](SECURITY.md) (po angielsku).

## Wesprzyj projekt

Napisync jest darmowy, nie ma płatnych funkcji i nigdy nie poprosi Cię o pieniądze podczas pracy. Jeśli oszczędził Ci wieczoru z ręcznym poprawianiem napisów, możesz podziękować przez [GitHub Sponsors](https://github.com/sponsors/duch500), jednorazowo albo co miesiąc. Pieniądze trafiają do autora Napisync, nie do autora Subarra, i nie dają pierwszeństwa ani płatnej pomocy.

Dobre zgłoszenie błędu albo poprawka tłumaczenia pomaga tak samo.

## Autorzy i licencja

Napisync jest zmodyfikowaną wersją programu [Subarr](https://github.com/Jetring1992/Subarr) 0.18.1, którego autorem jest [Jetring1992](https://github.com/Jetring1992). Zmiany od grudnia 2026 r. wprowadza [duch500](https://github.com/duch500), a ich pełna lista jest w historii git. Projekt nie jest powiązany z autorem Subarra ani przez niego wspierany.

Licencja: [GPL-3.0](LICENSE), taka sama jak w oryginale. Bez żadnej gwarancji.

W obrazie są też programy i biblioteki innych autorów, na ich własnych licencjach: ffmpeg z Debiana (GPL), modele Whispera `small` i `base` w wersji dla faster-whisper (MIT), TinyASR z modelami (Apache 2.0) i biblioteki Pythona wymienione w `requirements.txt` (MIT, BSD, Apache 2.0, MPL 2.0, PSF). Szczegóły: [THIRD-PARTY.md](THIRD-PARTY.md) (po angielsku).
