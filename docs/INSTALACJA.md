# Instalacja

Potrzebne są: Linux z Dockerem i Docker Compose, Sonarr v4 lub Radarr, około 4 GB miejsca na obraz. Pierwsze budowanie pobiera z internetu biblioteki i model Whisper `small`.

## 1. Pobranie i konfiguracja

```bash
git clone https://github.com/duch500/napisync.git
cd napisync
mkdir -p /opt/napisync/data
chown 1000:1000 /opt/napisync/data
install -m 600 .env.example .env
nano .env
```

- `mkdir -p`: tworzy też brakujące foldery nadrzędne
- `chown 1000:1000`: oddaje folder użytkownikowi, na którym działa kontener
- `install -m 600`: kopiuje plik i daje dostęp tylko właścicielowi

W `.env` ustaw co najmniej `NAPISYNC_DATA` i `NAPISYNC_MEDIA`. Biblioteka jest w kontenerze widoczna jako `/data`. Jeśli Sonarr widzi ją pod inną ścieżką, Napisync spróbuje sam dobrać mapowanie, a w razie potrzeby dodasz je w ustawieniach.

## 2. Start

```bash
docker compose config -q
docker compose up -d --build
docker compose ps
```

- `config -q`: sprawdza konfigurację, bez wypisywania sekretów
- `up -d --build`: buduje obraz i uruchamia go w tle

Otwórz `http://adres-serwera:6465`, wybierz język stron pod formularzem i załóż konto. Kreator poprowadzi Cię przez połączenie z Sonarrem lub Radarrem, dostęp do folderów, języki napisów i godziny pracy. Potem wybierz jeden tytuł i naciśnij „Sprawdź”.

## 3. Godziny pracy

Skany i sprawdzanie w tle działają domyślnie od 10 do 19, żeby nie budzić dysków w nocy. Poza tymi godzinami działają przyciski przy pojedynczym filmie, serialu lub pliku. „Synchronizuj” od razu odświeża listę tytułów, a pliki przegląda w godzinach pracy.

Gdy folder biblioteki zniknie, będzie pusty albo nie odpowie w 10 sekund, zadania czekają, a wyniki zostają. Jeśli po powrocie NAS-a ostrzeżenie nie znika, uruchom kontener ponownie: Docker mógł zapamiętać stare zamontowanie.

## 4. Webhook

1. Napisync → Ustawienia → Połączenia → Webhooki → **Utwórz token**. Skopiuj go od razu, później go nie zobaczysz.
2. Sonarr lub Radarr → Settings → Connect → **+** → Webhook. Włącz **Show Advanced**.
3. URL: `http://adres-serwera:6465/api/webhook/sonarr` (Radarr: `/radarr`), metoda POST.
4. Headers: `X-Webhook-Token` i skopiowany token.
5. Zaznacz **On File Import** i **On File Upgrade**, potem **Test**.

## 5. Reverse proxy (nginx)

W `.env` ustaw `FORWARDED_ALLOW_IPS` na adres proxy, nie na `*`. Fragment konfiguracji:

```nginx
location / {
    proxy_pass http://adres-serwera:6465;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

`X-Forwarded-For $remote_addr` zastępuje to, co przysłał klient, więc nikt nie podszyje się pod inny adres. Ruch przez proxy zawsze wymaga logowania, także przy ustawieniu „Poza siecią lokalną”.

## 6. Zapis w bibliotece

Na początku biblioteka jest tylko do odczytu, a dry run włączony. Do zapisu potrzebne są obie zmiany: `NAPISYNC_MEDIA_MODE=rw` w `.env` i wyłączenie dry run w ustawieniach. Najpierw sprawdź wyniki.

## 7. Bazarr, Jellyfin i raport

- **Bazarr:** adres i klucz API w ustawieniach. „Inne napisy” i „Przetłumacz z angielskiego” działają tylko po kliknięciu i po wyłączeniu dry run. Tłumacza wybierasz w Bazarrze. Darmowy Tłumacz Google blokuje zbyt częste zapytania, więc przy całym filmie może odmówić. Gemini liczy zapytania na klucz: jeśli ten sam klucz ma inny program albo skrypt, limit jest wspólny.
- **Jellyfin:** nowe napisy widać po około minucie. „Test” sprawdza też, czy Jellyfin zna pliki pod tymi samymi ścieżkami.
- **Raport:** podaj adres Apprise w Powiadomieniach (Discord: `discord://id/token` z adresu webhooka). Raport przychodzi w sobotę o 19:00.

## 8. Aktualizacja i powrót

Przed aktualizacją zatrzymaj kontener i skopiuj folder `NAPISYNC_DATA`. Powrót to poprzednia wersja plików i ta kopia, jeśli lista zmian mówi o zmianie w bazie.

Napisync codziennie zapisuje też sprawdzoną kopię bazy w `NAPISYNC_DATA/backups` (`subarr-RRRRMMDD.db`, ostatnie 7). Żeby do niej wrócić, zatrzymaj kontener, usuń `subarr.db-wal` i `subarr.db-shm`, a kopię zapisz jako `subarr.db`.
