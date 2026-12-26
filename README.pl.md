<p align="center"><img src="app/static/logo.svg" width="110" alt="Logo Napisync"></p>

# Napisync

[English](README.md) | **Polski**

**[Instrukcja: co robi każdy przycisk](docs/INSTRUKCJA.md)** | [Instalacja](docs/INSTALACJA.md) | [Co nowego (po angielsku)](CHANGELOG.md)

Napisync sprawdza, czy napisy w bibliotece Sonarra i Radarra pasują do dźwięku. Pokazuje, co się nie zgadza, poprawia czasy po kliknięciu, a gdy nie ma pewności, daje Ci do oceny krótkie klipy. To aplikacja w przeglądarce, którą uruchamiasz u siebie, w jednym kontenerze Dockera.

> [!CAUTION]
> **Bez zewnętrznego audytu, na własne ryzyko.** Kod, testy i dokumentację napisała w większości AI, resztę autor, a całość sprawdzono na jednym domowym serwerze. Przed wersją 1.0 projekt sam przeprowadził audyt, też z pomocą AI; nikt z zewnątrz go nie audytował. Napisync zmienia pliki w Twojej bibliotece: błąd mógłby uszkodzić napisy, a „Wytnij CC” zapisuje film od nowa. Miej własną kopię i nie wystawiaj programu do internetu. Przeczytaj, co uruchamiasz. Bez żadnej gwarancji. Więcej w [SECURITY.md](SECURITY.md) (po angielsku).

> **Zacznij od trybu próbnego (dry run).** Jest domyślnie włączony: dopóki go nie wyłączysz, Napisync tylko sprawdza i raportuje.

| Biblioteka | Jeden film |
|---|---|
| ![Lista filmów ze stanem napisów w każdym języku](docs/img/library.pl.png) | ![Strona filmu z wynikami dla napisów i przyciskami Sprawdź i Napraw](docs/img/item.pl.png) |

Zrzuty pokazują zmyśloną bibliotekę. Pozostałe: [ocena na słuch](docs/img/review.pl.png), [pierwsze kroki](docs/img/first-steps.pl.png), [na telefonie](docs/img/phone.pl.png).

## Co robi

- Sprawdza osobno napisy w każdym języku. Czyta pliki SRT, ASS, SSA i VTT leżące obok filmu oraz napisy tekstowe wbudowane w film.
- Poprawia napisy, które są stale za wczesne lub spóźnione, rozjeżdżają się przez złą liczbę klatek albo powstały do innej wersji filmu.
- Przy niepewnym wyniku robi pięć klipów po 10 sekund. Oglądasz je, w razie potrzeby przesuwasz napisy i decydujesz.
- Po połączeniu z Bazarrem może poszukać innych napisów albo zlecić mu tłumaczenie.
- Znajduje ukryte napisy CC zaszyte w obrazie. Niektóre odtwarzacze pokazują je razem z Twoimi napisami.

Napisync nie tworzy napisów z mowy i nie odczytuje napisów graficznych (PGS, VobSub). Może tylko sprawdzić ich czasy.

## Czego nigdy nie robi sam

- **Nie zmienia sam filmów.** Plik wideo zmienia tylko funkcja „Wytnij CC” i tylko wtedy, gdy ją klikniesz.
- **Przy domyślnych ustawieniach nie zmienia napisów bez kliknięcia.** „Naprawiaj czasy bez pytania” i „Szukaj lepszych napisów w Bazarrze” są wyłączone, dopóki ich nie włączysz.
- **Nie usuwa napisów w innych językach.**
- **Nie zapisuje niczego bez kopii.** Przed każdą zmianą oryginalne napisy trafiają do kopii poza biblioteką, a zmianę możesz cofnąć w Historii. Po „Wytnij CC” oryginalny film zostaje obok nowego, dopóki go nie usuniesz.

Kilku rzeczy nie da się cofnąć: usunięcia kopii, wpisu na czarnej liście Bazarra i wysłanego powiadomienia.

## Jak mierzy

Napisync słucha kilku miejsc w różnych częściach filmu, domyślnie pięciu. Gdy dźwięk i napisy są w tym samym języku, model rozpoznawania mowy Whisper zapisuje, co mówią aktorzy, a Napisync porównuje słowa i ich czasy. Gdy języki są różne, porównuje rytm mowy z chwilami, w których napisy są na ekranie. Z różnic wynika, czy napisy pasują, są przesunięte, rozjeżdżają się, czy są do innej wersji. Jeśli sam dźwięk nie wystarczy, Napisync może porównać napisy ze zgodnymi napisami w innym języku, a to, co nadal jest niepewne, trafia do „Do oceny”.

Kilka miejsc to tylko próbka. Gdy nie zgadza się mały fragment filmu, na przykład jedna scena albo pierwsze minuty, mogą go przeoczyć. Jeśli są zgodne napisy w drugim języku, Napisync porównuje też wszystkie kwestie od początku do końca, a taki fragment trafia do „Do oceny”.

Whisper działa na Twoim komputerze. Model `small` jest już w obrazie.

## Co sprawdzono

| | Stan |
|---|---|
| Napisy polskie i angielskie | Sprawdzone przez autora na prawdziwej bibliotece |
| Napisy w innych językach | Tylko na zmyślonych tekstach. [Potrzebne są zgłoszenia](https://github.com/duch500/napisync/issues/new?template=language.yml) |
| Sonarr 4, Radarr, Bazarr 1.6.2, Jellyfin 12 | Sprawdzone |
| Plex | Niesprawdzony przez autora |
| Wycinanie CC z obrazu (tylko H.264 w MKV) | Jeszcze niewypróbowane na prawdziwym filmie |
| Obraz dla linux/amd64 | Gotowy do pobrania |
| ARM (na przykład Raspberry Pi) | Brak obrazu |
| Karta graficzna NVIDIA (`Dockerfile.cuda`) | Niesprawdzona, bez gotowego obrazu |

Strony są po angielsku i po polsku.

## Wymagania

- Linux na 64-bitowym procesorze Intel lub AMD, z Dockerem i Docker Compose v2
- Sonarr 4 lub Radarr

| | Minimum | Zalecane |
|---|---|---|
| Procesor | 1 rdzeń, sprawdzanie trwa około dwa razy dłużej | 2 rdzenie |
| Pamięć | 2 GB | 3 GB |
| Dysk | 6 GB: 4 GB na obraz, 2 GB na dane | 10 GB, bo przybywa kopii zmienionych napisów |

Zalecana liczba rdzeni i pamięć to domyślne limity kontenera, zmienisz je w `.env`. Na komputerze z 1 rdzeniem jest to konieczne: ustaw `NAPISYNC_CPUS=1` i `NAPISYNC_THREADS=1`, bo inaczej Docker nie uruchomi kontenera. Więcej niż 2 rdzenie prawie nic nie przyspieszają.

Karta graficzna nie jest potrzebna. Sprawdzenie pliku trwa kilka minut.

## Szybki start

Potrzebne są dwa pliki. Uruchom te polecenia jako root albo dodaj przed nimi `sudo`:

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

- `mkdir -p` tworzy też brakujące foldery nadrzędne
- `curl -f` przy błędzie kończy pracę, zamiast zapisać stronę z błędem, `-L` podąża za przekierowaniami, `-O` zostawia nazwę pliku, a `-o` nadaje inną
- `chown 1000:1000` oddaje folder użytkownikowi, na którym działa kontener
- `chmod 700` wpuszcza do folderu tylko tego użytkownika
- `chmod 600` pozwala czytać plik tylko właścicielowi

W `.env` ustaw:

- `NAPISYNC_DATA`: folder na dane Napisync, tutaj `/opt/napisync/data`
- `NAPISYNC_MEDIA`: folder z biblioteką na tym komputerze. Napisync widzi go jako `/data`, na razie tylko do odczytu
- `NAPISYNC_UID` i `NAPISYNC_GID`: użytkownik i grupa, którzy mogą czytać bibliotekę. Jeśli je zmienisz, podaj te same numery w `chown`

Potem uruchom Napisync (`-d` oznacza pracę w tle):

```bash
docker compose up -d
```

1. Otwórz `http://192.168.1.10:6465`, wpisując adres swojego serwera, wybierz pod formularzem „Polski” i załóż konto.
2. Otworzą się „Pierwsze kroki”. Podaj adres i klucz API Sonarra lub Radarra, sprawdź foldery, wybierz języki i godziny pracy. Jeśli Napisync nie znajdzie folderu, zobacz [Ścieżki](docs/INSTALACJA.md#ścieżki).
3. Wybierz jeden film lub serial, otwórz go i kliknij „Sprawdź”. Wynik pojawi się na tej samej stronie.

To, co klikniesz, rusza od razu. Praca w tle odbywa się tylko od 10:00 do 19:00, chyba że wybierzesz inne godziny.

[Instrukcja instalacji](docs/INSTALACJA.md) opisuje zapis w bibliotece, webhooki, reverse proxy, Bazarra, Jellyfina, aktualizacje i [typowe problemy](docs/INSTALACJA.md#typowe-problemy).

## Instrukcja: każdy przycisk i każda funkcja

**[Instrukcja](docs/INSTRUKCJA.md)** opisuje przy każdym przycisku, co robi, kiedy się pojawia, czy zmienia pliki, czy budzi dyski i jak to cofnąć, a przy każdym ustawieniu, co zmienia i jaką wartość wybrać. Ten sam tekst jest w programie, pod „Pomoc”, razem z wyszukiwarką.

| Chcę wiedzieć | Rozdział |
|---|---|
| od czego zacząć i czym jest dry run | [Od czego zacząć](docs/INSTRUKCJA.md#ch-start) |
| co znaczy „Rozjechane” albo „Do oceny” | [Co znaczą stany](docs/INSTRUKCJA.md#ch-states) |
| co robią przyciski biblioteki | [Lista seriali i filmów](docs/INSTRUKCJA.md#ch-library) |
| co robią „Sprawdź”, „Napraw” i „Więcej” | [Strona tytułu](docs/INSTRUKCJA.md#ch-title) |
| jak ocenić i przesunąć napisy ze słuchu | [Ocena na klipach](docs/INSTRUKCJA.md#ch-review) |
| jak cofnąć zmianę | [Historia i cofanie](docs/INSTRUKCJA.md#ch-history) |
| dlaczego coś czeka | [Zadania](docs/INSTRUKCJA.md#ch-tasks) |
| jak zdobyć inne napisy albo tłumaczenie | [Bazarr](docs/INSTRUKCJA.md#ch-bazarr) |
| co zrobić z CC w obrazie | [CC w obrazie](docs/INSTRUKCJA.md#ch-cc) |
| co zmienia dane ustawienie | [Ustawienia, dział po dziale](docs/INSTRUKCJA.md#ch-settings) |

## Pomoc i zgłoszenia

[Zgłoszenia](https://github.com/duch500/napisync/issues) są mile widziane, po polsku lub angielsku. Logi i fragmenty napisów mogą zawierać prywatne dane: usuń klucze, tokeny, adresy, nazwiska oraz ścieżki plików, których nie chcesz pokazywać. Nie wysyłaj filmów chronionych prawem autorskim. Zwykle wystarczy kilka linii napisów.

Luki w zabezpieczeniach zgłaszaj prywatnie, tak jak opisuje [SECURITY.md](SECURITY.md) (po angielsku). Jeśli chcesz zmienić kod, przeczytaj [CONTRIBUTING.md](CONTRIBUTING.md) (po angielsku). Zmiany w kolejnych wersjach są w [CHANGELOG.md](CHANGELOG.md).

## Wesprzyj projekt

Napisync jest darmowy, nie ma płatnych funkcji i nigdy nie poprosi Cię o pieniądze podczas pracy. Jeśli oszczędził Ci wieczoru z ręcznym poprawianiem napisów, możesz podziękować darowizną przez [GitHub Sponsors](https://github.com/sponsors/duch500), jednorazowo albo co miesiąc. Trafia ona do autora Napisync, nie do autora Subarra, i nie daje pierwszeństwa ani płatnej pomocy.

Dobre zgłoszenie błędu albo poprawka tłumaczenia pomaga tak samo.

## Autorzy i licencja

Napisync jest zmodyfikowaną wersją programu [Subarr](https://github.com/Jetring1992/Subarr) 0.18.1, którego autorem jest [Jetring1992](https://github.com/Jetring1992). Zmiany od grudnia 2026 r. wprowadza [duch500](https://github.com/duch500), a ich pełna lista jest w historii git. Projekt nie jest powiązany z autorem Subarra ani przez niego wspierany.

Licencja: [GPL-3.0](LICENSE), taka sama jak w oryginale. Bez żadnej gwarancji.

W obrazie są też programy i biblioteki innych autorów, na ich własnych licencjach: ffmpeg z Debiana (GPL), model Whispera `small` w wersji dla faster-whisper (MIT) i biblioteki Pythona wymienione w `requirements.txt` (MIT, BSD, Apache 2.0, MPL 2.0, PSF). Szczegóły: [THIRD-PARTY.md](THIRD-PARTY.md) (po angielsku).
