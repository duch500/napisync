# Instalacja Napisync

[English](INSTALL.md) | **Polski**

[Wróć do README](../README.pl.md)

- [1. Pliki i ustawienia](#1-pliki-i-ustawienia)
- [2. Start](#2-start)
- [3. Pierwsze kroki i pierwszy plik](#3-pierwsze-kroki-i-pierwszy-plik)
- [4. Godziny pracy](#4-godziny-pracy)
- [5. Zapis w bibliotece](#5-zapis-w-bibliotece)
- [6. Webhooki](#6-webhooki)
- [7. Reverse proxy](#7-reverse-proxy)
- [8. Bazarr, Jellyfin, Plex i raport tygodniowy](#8-bazarr-jellyfin-plex-i-raport-tygodniowy)
- [9. Aktualizacja i powrót](#9-aktualizacja-i-powrót)
- [10. Kopie bazy](#10-kopie-bazy)
- [11. Własne budowanie obrazu](#11-własne-budowanie-obrazu)
- [Typowe problemy](#typowe-problemy)

**W skrócie:** kroki od 1 do 3 prowadzą do pierwszego wyniku i nic w bibliotece nie może się wtedy zmienić. Krok 5 pozwala Napisync zapisywać poprawki. Cała reszta jest opcjonalna.

### Czego potrzebujesz

- Linux na 64-bitowym procesorze Intel lub AMD
- Docker z Compose v2 (pokaże to `docker compose version`)
- Sonarr 4 lub Radarr

| | Minimum | Zalecane |
|---|---|---|
| Procesor | 1 rdzeń, sprawdzanie trwa około dwa razy dłużej | 2 rdzenie |
| Pamięć | 2 GB | 3 GB |
| Dysk (szacunkowo) | 6 GB: 4 GB na obraz, 2 GB na dane | 10 GB, z zapasem na kopie |

Zalecane rdzenie i pamięć to domyślne limity kontenera. Więcej niż 2 rdzenie prawie nic nie przyspieszają.

> [!IMPORTANT]
> Przy 1 rdzeniu ustaw w `.env` `NAPISYNC_CPUS=1` i `NAPISYNC_THREADS=1`, bo inaczej Docker nie uruchomi kontenera.

Polecenia poniżej uruchamiaj jako root albo dodaj przed nimi `sudo`. Adres `192.168.1.10` oznacza Twój serwer.

## 1. Pliki i ustawienia

Napisync potrzebuje tylko `docker-compose.yml` i `.env`:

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

- `mkdir -p` tworzy też brakujące foldery nadrzędne
- `curl -f` przy błędzie kończy pracę, zamiast zapisać stronę z błędem, `-L` podąża za przekierowaniami, `-O` zostawia nazwę pliku, a `-o` nadaje inną
- `chown 1000:1000` oddaje folder użytkownikowi, na którym działa kontener
- `chmod 700` wpuszcza do folderu tylko tego użytkownika, bo w bazie są klucze API. Napisync ustawia to też przy każdym starcie
- `chmod 600` pozwala czytać plik tylko właścicielowi, bo mogą w nim być klucze API
- `nano` otwiera plik w prostym edytorze: Ctrl+O zapisuje, Ctrl+X zamyka

</details>

W `.env` ustaw folder z biblioteką. Pozostałe wartości domyślne zwykle są dobre:

| Zmienna | Znaczenie |
|---|---|
| `NAPISYNC_MEDIA` | Wymagana. Folder z biblioteką na tym komputerze. W kontenerze to `/data` |
| `NAPISYNC_DATA` | Wymagana. Folder na bazę, kopie napisów i klipy. Tutaj `/opt/napisync/data` |
| `NAPISYNC_MEDIA_MODE` | `ro`: tylko odczyt, tak jest na początku. `rw`: Napisync może zapisywać |
| `NAPISYNC_UID`, `NAPISYNC_GID` | Użytkownik i grupa, na których działa kontener, domyślnie 1000. Muszą mieć prawo czytać bibliotekę |
| `TZ` | Strefa czasowa, na przykład `Europe/Warsaw`. Możesz ją też wybrać w pierwszych krokach |
| `NAPISYNC_BIND`, `NAPISYNC_PORT` | Adres i port na serwerze. Domyślnie wszystkie adresy i 6465 |
| `NAPISYNC_LOCAL_NAMES` | Własne nazwy, pod którymi otwierasz Napisync, oddzielone przecinkami. Potrzebne tylko do założenia konta pod taką nazwą albo do korzystania pod nią bez logowania |
| `NAPISYNC_CPUS`, `NAPISYNC_MEMORY`, `NAPISYNC_THREADS` | Limity: rdzenie, pamięć i wątki. Domyślnie 2, `3g` i 2. Nie ustawiaj więcej wątków niż rdzeni |
| `FORWARDED_ALLOW_IPS` | Adres Twojego reverse proxy, jeśli je masz. Zobacz [krok 7](#7-reverse-proxy) |

**Do kogo należy biblioteka?** Pokaże to `ls -ln /ścieżka/do/biblioteki` (`-n` pokazuje numery zamiast nazw). Trzecia i czwarta kolumna to użytkownik i grupa. Jeśli zmienisz `NAPISYNC_UID` lub `NAPISYNC_GID`, podaj te same numery w `chown`.

**Adresy i klucze API** Sonarra, Radarra, Bazarra i Jellyfina najłatwiej wpisać w przeglądarce. Możesz też podać je w `.env`. Wartość z tego pliku ma pierwszeństwo i wtedy nie zmienisz jej w przeglądarce. Wszystkie zmienne wymienia [instrukcja](INSTRUKCJA.md#ch-env).

### Ścieżki

Ścieżki plików Napisync dostaje od Sonarra i Radarra. Najłatwiej jest wtedy, gdy wszystkie programy widzą bibliotekę pod tą samą ścieżką.

| Biblioteka na serwerze | W Sonarrze i Radarrze | `NAPISYNC_MEDIA` | Co zrobić |
|---|---|---|---|
| `/mnt/media`, w środku `movies` i `tv` | `/data/movies`, `/data/tv` | `/mnt/media` | Nic, ścieżki się zgadzają |
| `/mnt/media`, w środku `movies` i `tv` | `/movies`, `/tv` | `/mnt/media` | Wpisz `/movies=/data/movies` i `/tv=/data/tv` |

Takie pary wpisujesz w pierwszych krokach, w kroku „Foldery”, albo później w Ustawienia → Połączenia → Ścieżki. Każda jest w osobnej linii: ścieżka w Sonarrze lub Radarrze, `=`, ścieżka w Napisync. Jeśli gdzie indziej jest folder o tej samej nazwie, pierwsze kroki podpowiedzą, co wpisać. Podczas skanu biblioteki Napisync próbuje też sam znaleźć brakujące foldery.

Jeśli filmy i seriale leżą w folderach bez wspólnego folderu nadrzędnego, dopisz drugą linię pod `volumes:` w `docker-compose.yml`, na przykład `- "/mnt/disk2/tv:/tv:ro"`.

## 2. Start

```bash
docker compose config -q
docker compose up -d
docker compose ps
```

- `config -q` sprawdza ustawienia i wypisuje tylko błędy. Bez `-q` wypisze całą konfigurację razem z kluczami
- `up -d` pobiera obraz i uruchamia kontener w tle
- `ps` pokazuje stan. Po około minucie powinno tam być `healthy`

## 3. Pierwsze kroki i pierwszy plik

1. Otwórz `http://192.168.1.10:6465`. Nowa instalacja zaczyna po angielsku, a język wybierasz pod formularzem. Załóż konto z hasłem, które ma co najmniej 8 znaków. Na tym etapie użyj adresu IP lub lokalnej nazwy serwera. Pod inną nazwą, na przykład `napisync.example.com`, Napisync najpierw poprosi o wpisanie jej do `NAPISYNC_LOCAL_NAMES` w `.env`.
2. Otworzą się „Pierwsze kroki”:
   - **Sonarr i Radarr:** adres i klucz API. Wystarczy jeden z tych programów. Klucz jest w Sonarrze lub Radarrze, w Settings → General. Podaj adres serwera, a nie `localhost`, bo wewnątrz kontenera oznacza on samego Napisync.
   - **Foldery:** Napisync sprawdza, czy widzi główne foldery. Na początku powinno być „Znaleziony, tylko do odczytu”.
   - **Języki:** napisy, które chcesz sprawdzać, i dźwięk, który napisów nie wymaga.
   - **Godziny pracy:** kiedy Napisync może pracować w tle, oraz strefa czasowa.

   ![Pierwsze kroki: adresy i klucze Sonarra i Radarra](img/first-steps.pl.png)

3. Wybierz film lub serial, otwórz go i kliknij „Sprawdź”. Potrwa to kilka minut. To, co dzieje się teraz, widać na górze strony i w „Zadaniach”.

Co znaczy wynik:

| Wynik | Co zrobić |
|---|---|
| „Zgodne” | Nic |
| „Rozjechane” | Kliknij „Napraw”. Przy włączonym dry run poprawka jest tylko przygotowywana |
| „Do oceny” | Kliknij „Oceń”: Napisync przygotuje krótkie klipy, a Ty zdecydujesz |
| „Nie do naprawienia” | Napisy są do czegoś innego. Poszukaj innych |

[Wszystkie stany](INSTRUKCJA.md#ch-states) wyjaśnia instrukcja. „Szczegóły pomiaru” pokazują zmierzone miejsca.

**Monitorowanie.** Nowa instalacja niczego nie monitoruje. Kliknij „Monitoruj” przy tytułach, których Napisync ma pilnować: ich obecne i nowe pliki sprawdzi w godzinach pracy. Gdy szybkie sprawdzenie monitorowanego tytułu nie daje pewności, Napisync raz słucha też całego filmu. Pierwsze kroki możesz otworzyć ponownie pod adresem `/welcome`.

## 4. Godziny pracy

Skany i sprawdzanie w tle działają domyślnie od 10:00 do 19:00, żeby nie budzić dysków w nocy. Zmienisz to w Ustawienia → Harmonogram. Puste pole oznacza całą dobę.

Poza tymi godzinami nadal działają przyciski na stronie filmu, serialu i pliku. „Synchronizuj” od razu odświeża listę tytułów, ale pliki przegląda w godzinach pracy.

Gdy folder biblioteki zniknie, będzie pusty albo nie odpowie w 10 sekund, zadania czekają, a wyniki zostają.

## 5. Zapis w bibliotece

Na początku biblioteka jest tylko do odczytu, a dry run jest włączony. Zanim to zmienisz, obejrzyj wyniki. Do zapisu potrzebne są obie zmiany:

> [!WARNING]
> Od tej chwili Napisync może zmieniać pliki w Twojej bibliotece. Miej własną kopię.

1. W `.env` ustaw `NAPISYNC_MEDIA_MODE=rw` i uruchom `docker compose up -d`. Użytkownik z `NAPISYNC_UID` musi mieć prawo zapisu w bibliotece.
2. W Ustawienia → Naprawianie wyłącz „Dry run” i zapisz.

Samo wyłączenie dry run nie zmienia żadnego pliku. Jeśli wcześniej kliknięto „Napraw”, poprawki czekają w Historii na liście „Do zastosowania” i tam je zatwierdzasz.

Co zapisuje Napisync:

- Plik z napisami obok filmu jest poprawiany w miejscu, pod tą samą nazwą.
- Napisy wbudowane w film zostają bez zmian. Poprawione trafiają do nowego pliku, na przykład `Film.Poprawione Napisync.pl.srt`.
- Oryginał trafia do folderu `originals` w `NAPISYNC_DATA` i zostaje tam, dopóki go nie usuniesz w Ustawienia → Kopie. W Historii możesz kliknąć „Cofnij”. Cofanie działa też w dry run, ale wymaga prawa zapisu w bibliotece.
- Pliki, które przyniósł Bazarr, a Napisync odrzucił, leżą przez 30 dni w folderze `rejected` w `NAPISYNC_DATA` (najwyżej 200 MB, najstarsze znikają pierwsze), na wypadek gdyby któryś był Twój.

### Praca bez pytania

Te przełączniki w Ustawieniach są domyślnie wyłączone. Włącz je dopiero wtedy, gdy zobaczysz, że wyniki dla Twoich plików są trafne. Działają tylko w monitorowanych tytułach.

| Przełącznik | Co robi bez kliknięcia |
|---|---|
| „Naprawiaj czasy bez pytania” | Poprawia stałe przesunięcie do 30 sekund i znane pomyłki w liczbie klatek, zmierzone w co najmniej 4 miejscach |
| „Rozstrzygaj wątpliwe bez pytania” | Zapisuje poprawkę znalezioną po odsłuchu całego filmu: inny montaż, inną prędkość, linie przesunięte każda o inną wartość. Tylko wtedy, gdy przejdzie ona kontrolę na liniach z całego filmu |
| „Szukaj lepszych napisów w Bazarrze” | Zastępuje napisy nie do naprawienia innymi, tylko jeśli tamte pasują |

### Wycinanie CC z filmu

**„Wytnij CC”** zmienia film, dlatego działa tylko po kliknięciu i przy wyłączonym dry run. Obsługuje obraz H.264 w plikach MKV. Potrzebuje tyle wolnego miejsca, ile zajmuje film, i jeszcze 2 GB. Oryginał zostaje w ukrytym folderze `.subarr-backup` obok filmu, dopóki nie klikniesz „Wygląda dobrze, usuń oryginał”. Autor wypróbował tę funkcję na jednym prawdziwym odcinku: dobrze się odtwarza i przewija. Zacznij od pliku, który możesz zastąpić.

## 6. Webhooki

Dzięki webhookowi nowe pliki trafiają do kolejki bez czekania na skan. Są sprawdzane nadal w godzinach pracy i tylko dla monitorowanych tytułów.

1. W Napisync otwórz Ustawienia → Połączenia → Webhooki i kliknij „Utwórz token”. Skopiuj go od razu, bo później go nie zobaczysz.
2. W Sonarrze lub Radarrze otwórz Settings → Connect → **+** → Webhook i włącz **Show Advanced**.
3. URL: `http://192.168.1.10:6465/api/webhook/sonarr`, a dla Radarra `/api/webhook/radarr`. Metoda: POST.
4. W Headers dodaj `X-Webhook-Token` ze skopiowanym tokenem.
5. Zaznacz **On File Import** i **On File Upgrade**, kliknij **Test** i zapisz.

Udany test widać w Napisync na stronie „Aktywność”.

## 7. Reverse proxy

Napisync potrzebuje własnego adresu, na przykład `napisync.example.com`. Nie działa w podfolderze takim jak `example.com/napisync`. Przykład dla nginx:

```nginx
location / {
    proxy_pass http://192.168.1.10:6465;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

- `X-Forwarded-For $remote_addr` zastępuje to, co przysłał klient, więc nikt nie podszyje się pod inny adres
- dzięki `X-Forwarded-Proto` Napisync wie, że połączenie używa HTTPS

**Potem powiedz Napisync o proxy.** W `.env` ustaw `FORWARDED_ALLOW_IPS` na jego adres, nigdy na `*`, i uruchom `docker compose up -d`.

Jeśli proxy działa na tym samym serwerze albo w Dockerze, Napisync może widzieć adres z sieci Dockera. Żeby go poznać, otwórz stronę przez proxy i sprawdź adresy na początku linii w `docker compose logs --tail 20 napisync` (`--tail 20` pokazuje ostatnie 20 linii).

> [!CAUTION]
> Nie wystawiaj Napisync do internetu, nawet za proxy. Więcej jest w [SECURITY.md](../SECURITY.md) (po angielsku).

**Logowanie przez proxy.** Ruch przez proxy zawsze wymaga logowania. Jedyny wyjątek to sposób logowania „Zewnętrzne (reverse proxy)”: wyłącza on logowanie w samym Napisync, więc użytkownika musi sprawdzić proxy.

Ustawienie „Poza siecią lokalną” nie wymaga logowania w domu:

- Działa tylko pod adresem IP, lokalną nazwą (`nas`, `nas.lan`, `nas.local`) i nazwami z Ustawienia → Bezpieczeństwo → „Nazwy serwera”.
- Proxy musi wysyłać `X-Forwarded-For`, jak wyżej. Bez tego goście z zewnątrz wyglądają jak lokalni.
- W sieci lokalnej sposób logowania, nazwy serwera i klucz API zmienia się wtedy tylko z hasłem.

## 8. Bazarr, Jellyfin, Plex i raport tygodniowy

Wszystko to jest opcjonalne i ustawisz to w Ustawieniach.

- **Bazarr:** adres i klucz API (w Bazarrze: Settings → General → Security). „Inne napisy” pokazują listę z Bazarra, z której wybierasz. „Przetłumacz z angielskiego” działa, gdy angielskie napisy są zgodne. Tłumacza wybierasz w Bazarrze. Napisync pobiera i tłumaczy napisy tylko przy wyłączonym dry run. Gdy klikniesz „Poszukaj w Bazarrze”, złe napisy pobrane przez Bazarra trafią na jego czarną listę.
- **Jellyfin:** nowe napisy widać po około minucie. „Test” sprawdza też, czy Jellyfin zna pliki pod tymi samymi ścieżkami. Jeśli nie, wpisz ścieżki w Ustawienia → Połączenia → Ścieżki.
- **Plex:** adres i token. Autor tego nie sprawdzał.
- **Raport tygodniowy:** w Ustawienia → Powiadomienia podaj adres [Apprise](https://github.com/caronc/apprise), na przykład `discord://id/token` z dwiema częściami adresu webhooka z Discorda. Raport przychodzi w sobotę o 19:00.

## 9. Aktualizacja i powrót

Najpierw przeczytaj [listę zmian](../CHANGELOG.md) (po angielsku).

> [!NOTE]
> **Z wersji 1.1 do 1.2:** biblioteki nie trzeba skanować od nowa. Dobre wyniki zostają. Tylko wątpliwe, w monitorowanych tytułach, są w godzinach pracy oglądane jeszcze raz, a ich filmy są do tego raz czytane z dysku. W `.env` nie ma nowych zmiennych. Baza dostaje nową budowę, więc do powrotu potrzebna jest kopia danych.

### Aktualizacja

Zatrzymaj kontener i skopiuj dane:

```bash
cd /opt/napisync
docker compose stop
cp -a data data-before-update
cp -a docker-compose.yml docker-compose.yml.old
```

`cp -a` kopiuje całe foldery i zachowuje właścicieli oraz prawa. W danych są też oryginały zmienionych napisów. Jeśli została tam kopia z poprzedniej aktualizacji, najpierw ją usuń albo wybierz inną nazwę.

Pobierz nowy `docker-compose.yml` poleceniem `curl -fLO` z [kroku 1](#1-pliki-i-ustawienia) albo zmień wersję w jego linii `image:`. Własne zmiany w tym pliku, na przykład dodany folder, wprowadź ponownie. Plik `.env` zostaje, a o nowych zmiennych mówi lista zmian. Potem:

```bash
docker compose pull
docker compose up -d
```

`pull` pobiera obraz. Wersję widać potem na dole menu bocznego. Baza jest aktualizowana przy pierwszym starcie, a przed zmianą jej budowy Napisync robi jeszcze jedną kopię.

### Powrót

Zatrzymaj kontener, przywróć stary `docker-compose.yml` i kopię danych, a potem uruchom Napisync:

```bash
docker compose down
mv docker-compose.yml.old docker-compose.yml
mv data data-newer
mv data-before-update data
docker compose up -d
```

`down` zatrzymuje i usuwa kontener, ale nie dane. Starsza wersja nie uruchomi się z bazą o nowszej budowie, dlatego przywróć też kopię danych. Jeśli po aktualizacji zmieniano napisy, zachowaj `data-newer`: tam są oryginały z tego czasu.

## 10. Kopie bazy

Raz dziennie Napisync zapisuje sprawdzoną kopię bazy w folderze `backups` w `NAPISYNC_DATA`, pod nazwą `subarr-RRRRMMDD.db`. Trzyma ostatnie 7. Leżą na tym samym dysku co dane i nie zawierają oryginałów napisów, więc we własnych kopiach uwzględnij cały folder `NAPISYNC_DATA`.

Żeby wrócić do jednej z nich, wpisz jej datę zamiast `RRRRMMDD`:

```bash
cd /opt/napisync
docker compose stop
mv data/subarr.db data/subarr.db.bad
rm -f data/subarr.db-wal data/subarr.db-shm
cp -p data/backups/subarr-RRRRMMDD.db data/subarr.db
docker compose start
```

- `rm -f` usuwa pliki tymczasowe starej bazy i nie zgłasza błędu, gdy ich nie ma
- `cp -p` zachowuje właściciela pliku

## 11. Własne budowanie obrazu

```bash
git clone https://github.com/duch500/napisync.git
cd napisync
install -m 600 .env.example .env
nano .env
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

`install -m 600` kopiuje plik i pozwala go czytać tylko właścicielowi. Dwie opcje `-f` łączą dwa pliki: drugi mówi Dockerowi, żeby zbudował obraz z kodu. Budowanie pobiera biblioteki i dwa modele Whispera. Folder na dane utwórz tak jak w [kroku 1](#1-pliki-i-ustawienia).

`Dockerfile.cuda` jest przeznaczony dla kart NVIDIA i wymaga NVIDIA Container Toolkit. Nie był sprawdzony i nie ma dla niego gotowego obrazu ani pliku Compose.

## Typowe problemy

Zacznij od „Aktywności” i „Logów” w Napisync albo od `docker compose logs --tail 100 napisync`. Ustawienia → Diagnostyka sprawdza ffmpeg, Whispera i dostęp do biblioteki.

### Strona się nie otwiera albo kontener ciągle uruchamia się od nowa

Zajrzyj do logów. „Permission denied” albo „unable to open database file” oznacza, że folder z danymi nie należy do użytkownika z `.env`. Napraw to poleceniem `chown -R 1000:1000 /opt/napisync/data` (`-R` obejmuje też zawartość), ze swoim UID i GID, a potem uruchom `docker compose up -d`.

### Docker pisze „range of CPUs is from 0.01 to 1.00”

Komputer ma 1 rdzeń, a `.env` prosi o 2. Ustaw `NAPISYNC_CPUS=1` i `NAPISYNC_THREADS=1`.

### Napisync nie znajduje folderu

Sonarr lub Radarr widzi bibliotekę pod inną ścieżką. Porównaj ścieżkę z pierwszych kroków z opisem w części [Ścieżki](#ścieżki). Co widzi kontener, pokaże `docker compose exec napisync ls /data`.

### Folder jest pusty albo „Library unavailable” / „Biblioteka niedostępna” nie znika po powrocie udziału sieciowego

Sprawdź, czy udział jest podłączony na serwerze, i uruchom `docker compose restart`. Docker mógł zapamiętać stare zamontowanie.

### Brak prawa do odczytu lub zapisu

Porównaj właściciela z `ls -ln` z `NAPISYNC_UID` i `NAPISYNC_GID`. Ten użytkownik musi móc czytać pliki i wchodzić do każdego folderu. Do zapisu potrzebne jest też `NAPISYNC_MEDIA_MODE=rw`. Po zmianie w `.env` nie wystarczy `docker compose restart`, uruchom `docker compose up -d`.

### Nic się nie dzieje

Otwórz „Zadania”. Poza godzinami pracy zadania w tle czekają. Kliknij „Sprawdź” przy jednym pliku albo zmień godziny w Ustawienia → Harmonogram i sprawdź strefę czasową. Tytuły, które nie są monitorowane, w ogóle nie są sprawdzane w tle. Zobacz też, czy praca w tle nie jest wstrzymana.

### Procesor pracuje godzinami, „Słucham całego filmu”

To normalne po pierwszych sprawdzeniach i po aktualizacji do 1.2. Napisync słucha po kolei filmów z wątpliwym wynikiem, każdego raz i tylko w godzinach pracy. Możesz kliknąć „Wstrzymaj pracę w tle” w menu bocznym albo wyłączyć „Przy wątpliwościach słuchaj całego filmu” w Ustawienia → Naprawianie.

### „Sonarr nie przyjął klucza API”

Skopiuj klucz jeszcze raz z Settings → General w Sonarrze lub Radarrze, bez spacji. Jeśli pola w Napisync nie da się edytować, klucz pochodzi z `.env`.

### „Sonarr nie odpowiada”

Podaj adres serwera i port, na przykład `http://192.168.1.10:8989`, a nie `localhost`. Jeśli w Sonarrze jest ustawione URL Base, dopisz je na końcu adresu.

### „Brak napisów”, chociaż plik jest

Jego nazwa musi zaczynać się od nazwy filmu, na przykład `Film.mkv` i `Film.pl.srt`. Napisy forced są domyślnie pomijane.

### Przyciski zmieniające pliki są wyszarzone albo „Napraw” niczego nie zapisuje

Dry run jest włączony. Zobacz [Zapis w bibliotece](#5-zapis-w-bibliotece).

### Test webhooka kończy się błędem 401

Brakuje nagłówka `X-Webhook-Token` albo jest w nim stary token. Utwórz nowy i wpisz go w obu programach, Sonarrze i Radarrze, bo stary przestaje działać.

Jeśli to nie pomoże, [załóż zgłoszenie](https://github.com/duch500/napisync/issues/new/choose). Zanim wkleisz logi, usuń z nich prywatne dane.
