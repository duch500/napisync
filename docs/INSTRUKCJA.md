# Instrukcja Napisync

[English](MANUAL.md) | **Polski**

[Wróć do README](../README.pl.md) | [Instalacja](INSTALACJA.md)

Co robi każdy przycisk i każde ustawienie. Ten sam tekst jest w programie, w menu pod „Pomoc”, razem z wyszukiwarką.

> [!TIP]
> Pierwszy raz tutaj? Przeczytaj [rozdział 1](#ch-start) i [rozdział 2](#ch-states). Reszta służy do zaglądania w razie potrzeby.

Obrazki pokazują zmyśloną bibliotekę.

<!-- Made by tools/build_manual.py from app/help.py. Change it there, not here. -->

<a id="contents"></a>

## Spis treści

1. [Od czego zacząć, dry run i zapis](#ch-start)
2. [Co znaczą stany](#ch-states)
3. [Lista seriali i filmów, zaznaczanie wielu](#ch-library)
4. [Strona tytułu: serial, sezon, odcinek, „Więcej”](#ch-title)
5. [Ocena na klipach i przesuwanie](#ch-review)
6. [Przed i po, Historia, cofanie, lista „Do zastosowania”](#ch-history)
7. [Zadania: kolejność, pauza, zatrzymanie](#ch-tasks)
8. [Bazarr: inne napisy, ludzkie i maszynowe tłumaczenia](#ch-bazarr)
9. [CC w obrazie](#ch-cc)
10. [Ustawienia, dział po dziale](#ch-settings)
11. [Konto, komunikaty i ostrzeżenia](#ch-account)
12. [Czego nie da się cofnąć](#ch-final)

<a id="ch-start"></a>

## 1. Od czego zacząć, dry run i zapis

![Pierwsze kroki: adresy i klucze Sonarra i Radarra](img/first-steps.pl.png)

<details>
<summary>W tym rozdziale</summary>

- Przyciski pierwszych kroków: [Dalej](#b-next), [Wstecz](#b-back), [Sprawdź ponownie](#b-folders-again), [Wybierz film / Wybierz serial / Połącz Sonarra lub Radarra](#b-first-title)

</details>

Napisync sprawdza, czy napisy pojawiają się w tej samej chwili, w której padają słowa. Gdy tak nie jest, może poprawić ich czasy. Gdy nie ma pewności, pyta Ciebie.

### Pierwszy plik

1. W „Pierwszych krokach” połącz Sonarra lub Radarra, sprawdź foldery, wybierz języki i godziny pracy.
2. Otwórz „Seriale” albo „Filmy” i wybierz jeden tytuł, który dobrze znasz.
3. Kliknij [„Sprawdź”](#b-check) przy odcinku lub filmie. Trwa to kilka minut. Na górze strony widać, co jest robione.
4. Obejrzyj wynik. Rozdział [Co znaczą stany](#ch-states) mówi, co zrobić z każdym z nich.
5. Gdy zaufasz wynikom, kliknij [„Monitoruj”](#b-monitor) przy tytułach, których Napisync ma pilnować.

<a id="ch-dryrun"></a>

### Dry run: samo patrzenie

Nowa instalacja ma włączony **dry run**, czyli pracę na sucho. Napisync sprawdza wtedy napisy i mówi, co by zrobił, ale nie zmienia żadnego pliku w bibliotece i niczego nie zamawia w Bazarrze. Na górze każdej strony widać „Dry run”. Po wyłączeniu w tym samym miejscu jest „Live”.

Przy włączonym dry run [„Napraw”](#b-fix) nadal wylicza poprawkę i ją sprawdza. Zamiast ją zapisać, Napisync wpisuje ją na listę „Do zastosowania” w „Historii”. Jedyne, co wolno zapisać w dry run, to cofnięcie wcześniejszych zmian.

<a id="ch-writing"></a>

### Pozwolenie na zapis

Są dwie blokady i trzeba zdjąć obie:

- **W pliku .env:** `NAPISYNC_MEDIA_MODE=rw`, a potem `docker compose up -d`. Bez tego kontener w ogóle nie może pisać w bibliotece.
- **W Ustawieniach:** wyłącz [„Dry run”](#s-dry_run) i kliknij „Zapisz”.

Samo wyłączenie dry run nie zmienia żadnego pliku. Poprawki z listy „Do zastosowania” czekają dalej, dopóki ich nie zatwierdzisz.

<a id="ch-difference"></a>

### Monitoruj, Sprawdź, Napraw: czym to się różni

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

Pliki bez kliknięcia może zmieniać jeszcze jeden przełącznik: [„Usuwaj śmieciowe kody z plików”](#s-clean_codes). Na początku też jest wyłączony.

### Przyciski pierwszych kroków

<a id="b-next"></a>

#### Dalej

Zapisuje to, co wpisano w tym kroku, i otwiera następny. W pierwszym kroku próbuje się połączyć i zapisuje dane tylko wtedy, gdy połączenie działa.

- **Kiedy go widać:** W każdym kroku poza ostatnim. Pierwsze kroki możesz otworzyć ponownie w dowolnej chwili pod adresem `/welcome`.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Wróć o krok albo zmień to w Ustawieniach.

<a id="b-back"></a>

#### Wstecz

Otwiera poprzedni krok. To, co wpisano tutaj bez kliknięcia „Dalej”, przepada.

- **Kiedy go widać:** Od drugiego kroku.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-folders-again"></a>

#### Sprawdź ponownie

Sprawdza jeszcze raz, czy Napisync widzi główne foldery Sonarra i Radarra, ze ścieżkami wpisanymi poniżej. Ścieżek nie zapisuje: robi to „Dalej”.

- **Kiedy go widać:** W kroku „Foldery”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Tak. Otwiera główne foldery.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-first-title"></a>

#### Wybierz film / Wybierz serial / Połącz Sonarra lub Radarra

Otwiera listę filmów lub seriali, żeby wybrać pierwszy tytuł. Gdy nic nie jest połączone, prowadzi do pierwszego kroku.

- **Kiedy go widać:** W ostatnim kroku.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

[↑ Wróć do spisu treści](#contents)

<a id="ch-states"></a>

## 2. Co znaczą stany

Każdy język pliku ma swój własny stan, więc polskie napisy mogą być zgodne, a angielskie nie.

<a id="ch-measuring"></a>

### Jak Napisync mierzy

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

Zielony to dobrze, pomarańczowy wymaga działania, niebieski wymaga obejrzenia, czerwony to błąd, szary nic nie mówi. W menu „Rozjechane” liczą też „Nie do naprawienia”, a „Do oceny” liczą też „Tylko obrazkowe” i „Błąd”. „W trakcie podmiany” to pliki, dla których Bazarr czegoś szuka.

[↑ Wróć do spisu treści](#contents)

<a id="ch-library"></a>

## 3. Lista seriali i filmów, zaznaczanie wielu

![Lista filmów: okładki, a pod nimi stan napisów w każdym języku](img/library.pl.png)

<details>
<summary>W tym rozdziale</summary>

- Nad listą: [Synchronizuj](#b-sync), [Sprawdź wszystko](#b-check-library), [Zaznacz / Zakończ](#b-select), [Filtry, na przykład „Rozjechane 3”](#b-filter)
- Pasek zaznaczonych tytułów: [Zaznacz wszystkie / Wyczyść](#b-select-all), [Monitoruj / Monitorowane / Nie monitoruj](#b-monitor), [Sprawdź ponownie](#b-check-selected), [Napraw / Wszystkie języki / Tylko](#b-fix-selected), [Poszukaj w Bazarrze](#b-bazarr-selected)

</details>

„Seriale” pochodzą z Sonarra, a „Filmy” z Radarra. Każda okładka ma linię dla każdego języka: co jest nie tak albo na przykład „8 z 8”, gdy wszystko jest dobrze. Zakładka w rogu oznacza, że tytuł jest monitorowany. „Naprawione, obejrzyj” oznacza, że Napisync zmienił coś, czego jeszcze nie zatwierdzono.

Nad listą możesz szukać, sortować i pokazać tylko monitorowane tytuły albo tylko jeden stan. Trzy filtry nie są stanami: „CC w obrazie” ([rozdział](#ch-cc)), „Podmienione” ([„Pilnuj”](#b-guard)) i „Uwagi do treści”. Uwaga to wskazówka, na przykład że część linii nie jest przetłumaczona albo litery są uszkodzone. Nic się z jej powodu nie zmienia.

### Wiele tytułów naraz

Kliknij „Zaznacz”, a potem okładki. Pojawi się pasek z przyciskami. W widoku „Lista” pola wyboru są przy tytułach cały czas. Przyciski, które sprawdzają lub szukają, dla najwyżej 10 tytułów działają od razu, a dla większej liczby czekają na godziny pracy.

### Nad listą

<a id="b-sync"></a>

#### Synchronizuj

Od razu pobiera aktualną listę tytułów z Sonarra i Radarra. Do kolejki trafia skan plików monitorowanych tytułów. Szuka on nowych i zmienionych plików i zleca ich sprawdzenie.

- **Kiedy go widać:** Zawsze, nad listą.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Lista tytułów: nie. Skan: tak, dlatego czeka na godziny pracy.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-check-library"></a>

#### Sprawdź wszystko

Zleca jednorazowe sprawdzenie każdego pliku każdego tytułu z listy, także niemonitorowanych. Jeśli coś wyszukano lub włączono filtr, tylko pokazanych tytułów. Duża biblioteka zajmie za pierwszym razem całe dni: każdy plik to kilka minut. Ignorowane pliki są pomijane, tak samo jak te, które nie zmieniły się od ostatniego pomiaru.

- **Kiedy go widać:** Zawsze, nad listą. Jest szary, gdy lista jest pusta.
- **Zmienia pliki:** Samo sprawdzanie: nie. W monitorowanych tytułach nadal działają przełączniki z Ustawień, na przykład „Naprawiaj czasy bez pytania”.
- **Budzi dyski:** Tak, ale pracuje tylko w godzinach pracy.
- **Jak cofnąć:** Usuń grupę z kolejki na stronie „Zadania”. Wyniki, które już są, zostają.

<a id="b-select"></a>

#### Zaznacz / Zakończ

Włącza i wyłącza zaznaczanie. Gdy jest włączone, kliknięcie okładki zaznacza tytuł, zamiast go otwierać. Na stronie serialu przy każdym sezonie i odcinku pojawia się pole, a pole sezonu zaznacza wszystkie jego odcinki.

- **Kiedy go widać:** Zawsze, nad listą, a na stronie serialu nad sezonami. W trakcie zaznaczania na przycisku jest „Zakończ”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-filter"></a>

#### Filtry, na przykład „Rozjechane 3”

Pokazuje tylko tytuły z tym stanem. Liczba mówi, ile ich jest. Tytuł się liczy, gdy ma ten stan choć jeden jego plik.

- **Kiedy go widać:** Pod polem wyszukiwania. Na telefonie to lista do wyboru.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Wybierz „Wszystkie”.

### Pasek zaznaczonych tytułów

<a id="b-select-all"></a>

#### Zaznacz wszystkie / Wyczyść

Zaznacza wszystkie pokazane tytuły albo żaden.

- **Kiedy go widać:** Na pasku, który pojawia się przy zaznaczaniu.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-monitor"></a>

#### Monitoruj / Monitorowane / Nie monitoruj

„Monitoruj” oddaje tytuł pod opiekę Napisync: w godzinach pracy sprawdzi on wszystkie pliki, a później każdy nowy lub zmieniony. „Monitorowane” pokazuje, że to jest włączone, a kliknięcie wyłącza. „Nie monitoruj” robi to samo dla wszystkich zaznaczonych tytułów. Wyniki zostają.

- **Kiedy go widać:** Na stronie tytułu, na pasku zaznaczonych tytułów i jako zakładka w widoku „Lista”.
- **Zmienia pliki:** Samo nie. Ale tylko w monitorowanych tytułach działają „Naprawiaj czasy bez pytania”, „Rozstrzygaj wątpliwe bez pytania”, „Szukaj lepszych napisów w Bazarrze” i „Usuwaj śmieciowe kody z plików”, jeśli je włączono.
- **Budzi dyski:** „Monitoruj” tak: od razu sprawdza, jakie pliki są na dysku. Samo mierzenie czeka na godziny pracy.
- **Jak cofnąć:** Kliknij jeszcze raz.

<a id="b-check-selected"></a>

#### Sprawdź ponownie

Sprawdza te pliki zaznaczonych tytułów, które są nowe albo zmieniły się od ostatniego pomiaru. Sprawdza też pliki, które były ignorowane.

- **Kiedy go widać:** Na pasku zaznaczonych tytułów.
- **Zmienia pliki:** Tak samo jak [„Sprawdź”](#b-check).
- **Budzi dyski:** Tak. Do 10 tytułów od razu, więcej w godzinach pracy.
- **Jak cofnąć:** Usuń zadania na stronie „Zadania”.

<a id="b-fix-selected"></a>

#### Napraw / Wszystkie języki / Tylko

Działa jak [„Napraw pewne”](#b-fix-sure) dla wszystkich zaznaczonych tytułów: tylko pliki, w których pomiar nie zostawia wątpliwości. Przy kilku językach wybierasz wszystkie albo jeden. Potem komunikat mówi, ile zostało do obejrzenia osobno.

- **Kiedy go widać:** Na pasku zaznaczonych tytułów.
- **Zmienia pliki:** Tak, plik napisów. Najpierw oryginał trafia do kopii. Przy włączonym dry run nic nie jest zapisywane: poprawka trafia na listę [„Do zastosowania”](#ch-history).
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** „Cofnij całą partię” w Historii.

<a id="b-bazarr-selected"></a>

#### Poszukaj w Bazarrze

Szuka innych napisów w zaznaczonych tytułach, tylko dla języków, w których ich brakuje, nie da się ich naprawić albo są obrazkami. Jak przebiega szukanie: [„Poszukaj w Bazarrze”](#b-bazarr).

- **Kiedy go widać:** Na pasku zaznaczonych tytułów, gdy Bazarr jest połączony.
- **Zmienia pliki:** Tak, gdy coś pasuje. Oryginał trafia do kopii. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii. Wpis na czarnej liście Bazarra zostaje.

[↑ Wróć do spisu treści](#contents)

<a id="ch-title"></a>

## 4. Strona tytułu: serial, sezon, odcinek, „Więcej”

![Strona filmu: jeden język poprawiony, drugi zgodny, niżej zmierzone miejsca](img/item.pl.png)

<details>
<summary>W tym rozdziale</summary>

- Cały tytuł i sezon: [Sprawdź wszystko / Sprawdź film / Sprawdź cały sezon](#b-check-title), [Sprawdź od nowa](#b-check-scratch), [Sprawdź zaznaczone](#b-check-episodes), [Napraw zaznaczone](#b-fix-episodes), [Napraw pewne / Wszystkie języki / Tylko](#b-fix-sure), [Poszukaj w Bazarrze](#b-bazarr-many), [Szukaj ludzkich tłumaczeń](#b-human-many), [Rozwiń wszystkie / Zwiń wszystkie](#b-expand)
- Jeden odcinek lub film: [Sprawdź](#b-check), [Napraw](#b-fix), [Oceń](#b-review), [Przed i po](#b-before-after), [Użyj drugiego pliku, jest zgodny](#b-other-file), [Więcej](#b-more)
- Menu „Więcej” przy jednym języku: [Posłuchaj i przesuń](#b-listen), [Zaakceptuj te z listy](#b-accept), [Wycofaj akceptację](#b-accept-back), [Cofnij ocenę](#b-forget), [Pilnuj](#b-guard), [Nie pilnuj](#b-guard-off), [Przywróć dobre](#b-guard-restore), [Zostaw nowe](#b-guard-new), [Wróć do poprzedniej wersji / Przywróć cofniętą wersję](#b-back-version), [Poszukaj w Bazarrze / Znajdź inne napisy](#b-bazarr), [Sprawdź teraz ponownie](#b-ask-again), [Ponawiaj / Zacznij ponawiać](#b-keep-asking), [Przestań ponawiać](#b-stop-asking), [Nie szukaj](#b-search-off), [Inne napisy / Wybierz z listy](#b-other), [Szukaj ludzkiego tłumaczenia](#b-human), [Usuń z listy (ludzkie tłumaczenia)](#b-human-off), [Przetłumacz z angielskiego / Przetłumacz](#b-translate), [Odłóż ten plik](#b-aside), [Ignoruj / Zostaw jak jest](#b-ignore), [Sprawdzaj znowu](#b-unignore)
- Na dole strony: [Anime: Automatycznie / Zawsze anime / Nigdy](#b-anime)

</details>

Na górze są przyciski dla całego tytułu. Każdy sezon ma takie same przyciski dla swoich odcinków. Niżej każdy plik ma jeden przycisk „Sprawdź” i wiersz dla każdego języka: stan, zdanie, które go wyjaśnia, i to, co możesz zrobić.

To, co tu klikniesz, rusza od razu, także poza godzinami pracy i przy wstrzymanej pracy w tle. Naraz działa jedno zadanie, więc jeśli coś już trwa, Twoje poczeka na koniec tamtego.

Gdy w jednym języku są dwa pliki napisów lub więcej, każdy jest pokazany osobno, bo odtwarzacz może wybrać dowolny. „Kolejny plik” to ten, którego Napisync nie używa.

„Szczegóły pomiaru” pokazują każde zmierzone miejsce. „Różnica” z plusem oznacza, że napisy są tam spóźnione, a z minusem, że są za wcześnie.

### Cały tytuł i sezon

<a id="b-check-title"></a>

#### Sprawdź wszystko / Sprawdź film / Sprawdź cały sezon

Sprawdza po kolei pliki tytułu lub sezonu, ale tylko te, które tego wymagają: nowe, takie, w których od ostatniego pomiaru zmienił się film albo napisy, a po zmianie ustawień pomiaru wszystkie. Strona mówi potem, ile pominięto.

Pomiar całego sezonu to kilka godzin, a przejrzenie sezonu bez zmian kilka sekund. Sprawdza też pliki, które były ignorowane. „Sprawdź film” zawsze mierzy.

- **Kiedy go widać:** Na górze strony („Sprawdź wszystko” albo „Sprawdź film”) i w każdym sezonie („Sprawdź cały sezon”).
- **Zmienia pliki:** Tak samo jak [„Sprawdź”](#b-check).
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** Usuń zadania na stronie „Zadania”. Wyniki, które już są, zostają.

<a id="b-check-scratch"></a>

#### Sprawdź od nowa

Mierzy od nowa wszystkie pliki tytułu lub sezonu, także te bez zmian. Rzadko jest potrzebne, na przykład gdy nie ufasz wynikom. Napisy ocenione przez Ciebie zachowują tę ocenę.

- **Kiedy go widać:** Na stronie serialu, obok „Sprawdź wszystko” i „Sprawdź cały sezon”.
- **Zmienia pliki:** Tak samo jak [„Sprawdź”](#b-check).
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** Usuń zadania na stronie „Zadania”.

<a id="b-check-episodes"></a>

#### Sprawdź zaznaczone

Sprawdza te zaznaczone odcinki, które są nowe albo zmieniły się od ostatniego pomiaru. Pozostałe pomija. Sprawdza też odcinki, które były ignorowane. Żeby zmierzyć odcinek mimo wszystko, kliknij przy nim „Sprawdź”.

- **Kiedy go widać:** Na pasku zaznaczonych odcinków.
- **Zmienia pliki:** Tak samo jak [„Sprawdź”](#b-check).
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** Usuń zadania na stronie „Zadania”.

<a id="b-fix-episodes"></a>

#### Napraw zaznaczone

Ustala, które z zaznaczonych odcinków trzeba poprawić, i poprawia je:

- napisy, które na pewno są rozjechane, są poprawiane,
- odcinki jeszcze niezmierzone są najpierw mierzone, a poprawiane, jeśli wynik nie zostawia wątpliwości,
- zgodne zostają bez zmian,
- niepewne zostają bez zmian, a komunikat podaje, ile ich jest wśród już zmierzonych.

Przy kilku językach wybierasz wszystkie albo jeden.

- **Kiedy go widać:** Na pasku zaznaczonych odcinków.
- **Zmienia pliki:** Tak, pliki napisów, które na pewno są rozjechane. W trybie dry run poprawki trafiają tylko na listę „Do zastosowania”.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** „Cofnij” w „Historii”, także dla wszystkich naraz.

<a id="b-fix-sure"></a>

#### Napraw pewne / Wszystkie języki / Tylko

Poprawia czasy we wszystkich plikach, w których pomiar nie zostawia wątpliwości. Liczba mówi, ile jest takich plików. Gdy są w więcej niż jednym języku, otwiera się lista: wszystkie języki albo tylko jeden. Języki, których nie wybierzesz, zostają bez zmian.

Przypadek jest pewny, gdy usłyszano słowa (albo napisy porównano z napisami w innym języku, których słowa usłyszano), zgadzają się co najmniej 4 miejsca, a błąd jest prosty: wszędzie to samo przesunięcie, najwyżej o 30 sekund, albo znana pomyłka w liczbie klatek. Napisy do innej wersji filmu, w których przesunięcie skacze, liczą się tylko wtedy, gdy Napisync [posłuchał całego filmu](#s-listen_whole), a poprawka przeszła tam kontrolę.

Poprawka jest sprawdzana w innych miejscach, tak samo jak przy „Napraw”.

- **Kiedy go widać:** Gdy jest choć jeden taki plik. Pozostałe są policzone obok jako „Do obejrzenia osobno”: otwórz je, posłuchaj i użyj „Napraw” przy nich.
- **Zmienia pliki:** Tak, plik napisów. Najpierw oryginał trafia do kopii. Przy włączonym dry run nic nie jest zapisywane: poprawka trafia na listę [„Do zastosowania”](#ch-history).
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** „Cofnij całą partię” w Historii albo pojedynczo przy każdym pliku.

<a id="b-bazarr-many"></a>

#### Poszukaj w Bazarrze

Prosi Bazarra o inne napisy dla wszystkich plików, w których jakiś język nie ma napisów, nie da się ich naprawić albo są tylko obrazkowe. Jak przebiega szukanie: [„Poszukaj w Bazarrze”](#b-bazarr).

Języki tych plików w stanie „Rozjechane” albo „Do oceny” zostają bez zmian.

- **Kiedy go widać:** Gdy są takie pliki, a Bazarr jest połączony.
- **Zmienia pliki:** Tak, gdy coś pasuje. Oryginał trafia do kopii. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii. Wpis na czarnej liście Bazarra zostaje.

<a id="b-human-many"></a>

#### Szukaj ludzkich tłumaczeń

Wpisuje wszystkie tłumaczenia maszynowe z tego sezonu lub tytułu na listę i szuka w Bazarrze napisów przetłumaczonych przez ludzi. Najpierw tyle, na ile pozwala dzisiejszy limit pobrań, reszta w następnych dniach. Zobacz [„Szukaj ludzkiego tłumaczenia”](#b-human).

- **Kiedy go widać:** Gdy są tłumaczenia maszynowe, a Bazarr jest połączony.
- **Zmienia pliki:** Tak, tam, gdzie pasuje ludzkie tłumaczenie. Gdzie indziej zostają obecne napisy. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Usuń wszystkie”](#b-human-clear) na stronie „Zadania” przerywa szukanie. [„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii.

<a id="b-expand"></a>

#### Rozwiń wszystkie / Zwiń wszystkie

Otwiera albo zamyka wszystkie sezony na stronie. W tej instrukcji otwiera wszystkie opisy.

- **Kiedy go widać:** Gdy jest więcej niż jeden sezon.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

### Jeden odcinek lub film

<a id="b-check"></a>

#### Sprawdź

Mierzy teraz ten plik i pokazuje wynik. Zawsze sprawdza wszystkie języki, bo porównuje je ze sobą. Szuka też [CC w obrazie](#ch-cc).

Kilka minut to normalny czas. Napisy ocenione przez Ciebie zachowują tę ocenę, dopóki pliki się nie zmienią. Ignorowane napisy są sprawdzane ponownie.

- **Kiedy go widać:** Przy każdym odcinku i pliku filmu.
- **Zmienia pliki:** Samo nie. W monitorowanym tytule, przy wyłączonym dry run, po sprawdzeniu działają przełączniki włączone w Ustawieniach: „Naprawiaj czasy bez pytania”, „Rozstrzygaj wątpliwe bez pytania”, „Szukaj lepszych napisów w Bazarrze”, „Usuwaj śmieciowe kody z plików”. W tytule niemonitorowanym tylko podaje wynik.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-fix"></a>

#### Napraw

Poprawia czasy w tym jednym języku. Słowa zostają bez zmian.

1. Napisync bierze ostatni pomiar. Gdy plik lub ustawienia się od tego czasu zmieniły albo wcześniejsza poprawka się nie sprawdziła, mierzy jeszcze raz.
2. Wylicza poprawkę: przesunięcie, rozciągnięcie (gdy pomylono liczbę klatek) albo różne przesunięcia dla różnych części filmu. Złą prędkość i różne części naraz da się poprawić, gdy są zgodne napisy w innym języku albo gdy Napisync [posłuchał całego filmu](#s-listen_whole).
3. Słucha w innych miejscach, czy poprawione napisy pasują i są wyraźnie lepsze niż przedtem. Po odsłuchu całego filmu nie jest to potrzebne: poprawka została już wypróbowana na liniach z całego filmu.
4. Dopiero wtedy je zapisuje.

Jeśli punkt 3 się nie uda, nic się nie zmienia. Zostaje stan „Rozjechane” i zdanie, które mówi dlaczego.

Plik obok filmu zachowuje nazwę. Dla napisów wbudowanych w film powstaje obok nowy plik, na przykład `Film.Poprawione Napisync.pl.srt`, a sam film zostaje bez zmian.

- **Kiedy go widać:** Przy języku w stanie „Rozjechane”.
- **Zmienia pliki:** Tak, plik napisów. Najpierw oryginał trafia do kopii. Przy włączonym dry run nic nie jest zapisywane: poprawka trafia na listę [„Do zastosowania”](#ch-history).
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii.

<a id="b-review"></a>

#### Oceń

Otwiera stronę, na której oglądasz krótkie klipy z napisami i decydujesz samodzielnie. Jeśli klipów jeszcze nie ma, kliknięcie zleca ich przygotowanie. [Więcej o tym](#ch-review).

- **Kiedy go widać:** Przy stanie „Do oceny”. Na stronie „Rozjechane” z menu także przy stanach „Rozjechane” i „Nie do naprawienia”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Tak, gdy trzeba przygotować klipy.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-before-after"></a>

#### Przed i po

Pokazuje film z napisami sprzed zmiany i obecnymi, więc możesz je porównać. Jeśli klipów jeszcze nie ma, kliknięcie zleca ich przygotowanie.

- **Kiedy go widać:** Po naprawie, przesunięciu albo nowych napisach z Bazarra. Przycisk jest zielony, dopóki nie zatwierdzisz zmiany.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Tak, gdy trzeba przygotować klipy.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-other-file"></a>

#### Użyj drugiego pliku, jest zgodny

Zabiera obecny plik napisów sprzed filmu i używa drugiego w tym języku, który jest zgodny. Potem plik jest sprawdzany ponownie.

- **Kiedy go widać:** Gdy w jednym języku są dwa pliki, używany nie jest dobry, a drugi jest zgodny.
- **Zmienia pliki:** Tak. Plik przechodzi z biblioteki do kopii. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii.

<a id="b-more"></a>

#### Więcej

Otwiera menu z rzadszymi czynnościami. Opisuje je następna część.

- **Kiedy go widać:** Przy każdym języku.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

### Menu „Więcej” przy jednym języku

<a id="b-listen"></a>

#### Posłuchaj i przesuń

Otwiera tę samą stronę co „Oceń”. Możesz sprawdzić napisy na słuch i przesunąć je ręcznie, niezależnie od ich stanu.

- **Kiedy go widać:** Przy wszystkich napisach, które mają tekst, chyba że jest już przycisk „Oceń”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Tak, gdy trzeba przygotować klipy.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-accept"></a>

#### Zaakceptuj te z listy

Suwakiem wybierasz, o ile napisy mogą się różnić. Lista pokazuje tylko te, które się mieszczą, a przycisk oznacza je wszystkie jako zgodne. Pliki się nie zmieniają.

- **Kiedy go widać:** Na listach „Do oceny” i „Rozjechane”, gdy jest z czego wybierać.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Wycofaj akceptację”.

<a id="b-accept-back"></a>

#### Wycofaj akceptację

Wszystko, co zostało zaakceptowane suwakiem, wraca tam, gdzie było.

- **Kiedy go widać:** Na tych samych listach, gdy coś w ten sposób zaakceptowano.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Zaakceptuj je ponownie.

<a id="b-forget"></a>

#### Cofnij ocenę

Zapomina, że te napisy uznano za pasujące, i mierzy plik od nowa.

- **Kiedy go widać:** Gdy te napisy oceniono jako pasujące.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** Oceń je ponownie.

<a id="b-guard"></a>

#### Pilnuj

Mówi, że te napisy są dobre. Napisync trzyma ich kopię we własnym folderze i zauważa, gdy inny program zmieni albo usunie plik. Wtedy strona i powiadomienie („Plik do oceny”) o tym mówią, a jedno kliknięcie przywraca dobre. Nic nie wraca samo.

Po co to: Bazarr przez kilka dni po pobraniu szuka lepszych napisów i umie sam przesuwać napisy. Nie pyta, czy ktoś w tym czasie poprawił plik.

- Ocena, że napisy pasują, też włącza pilnowanie.
- Gdy Napisync poprawi albo przesunie pilnowane napisy, od tej chwili pilnuje poprawionych.
- Gdy zlecisz ich podmianę albo tłumaczenie lub w tym miejscu pojawi się inny film, pilnowanie się kończy.
- Pilnowane są też tytuły niemonitorowane. Napisync zagląda przy każdym skanie, w godzinach pracy, i dopóki nic się nie zmieniło, patrzy tylko na rozmiary i daty.

Na pasku zaznaczonych odcinków przycisk obejmuje napisy zgodne, które są w pliku obok filmu.

- **Kiedy go widać:** W „Więcej”, gdy napisy są dobre i są w pliku obok filmu, oraz na pasku zaznaczonych odcinków.
- **Zmienia pliki:** Nie, robi tylko kopię dla siebie.
- **Budzi dyski:** Tak, czyta plik napisów.
- **Jak cofnąć:** „Nie pilnuj”.

<a id="b-guard-off"></a>

#### Nie pilnuj

Napisync przestaje pilnować tych napisów. Plik zostaje taki, jaki jest.

- **Kiedy go widać:** W „Więcej”, dopóki napisy są pilnowane.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Pilnuj”.

<a id="b-guard-restore"></a>

#### Przywróć dobre

Przywraca pilnowaną wersję bajt po bajcie, razem z jej wynikiem. Jeśli inny program podmienia napisy raz po raz, wyłącz albo skróć ulepszanie w Bazarrze: Settings > Subtitles.

- **Kiedy go widać:** Gdy inny program zmienił pilnowane napisy.
- **Zmienia pliki:** Tak. Obecna wersja trafia do kopii. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii.

<a id="b-guard-new"></a>

#### Zostaw nowe

Dobra jest teraz wersja z innego programu: Napisync pilnuje jej, a starą kopię usuwa.

- **Kiedy go widać:** Gdy inny program zmienił pilnowane napisy.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Tak, czyta plik napisów.
- **Jak cofnąć:** Stara wersja może jeszcze być w kopiach w „Historii”.

<a id="b-back-version"></a>

#### Wróć do poprzedniej wersji / Przywróć cofniętą wersję

Cofa ostatnią zmianę tych napisów. Okno najpierw pokazuje, co jest teraz i co by wróciło. Po cofnięciu w tym samym miejscu jest „Przywróć cofniętą wersję”, która odwraca cofnięcie.

„… mimo zmian” pojawia się, gdy po naprawie ktoś zmienił plik poza Napisync. Tamta wersja trafia do kopii.

- **Kiedy go widać:** Gdy Napisync zmienił te napisy, a kopia nadal istnieje.
- **Zmienia pliki:** Tak, także w dry run. Potem stan to „Ignorowane”, żeby nikt nie poprawił pliku ponownie. Kliknij „Sprawdź”, żeby Napisync znów się nim zajął.
- **Budzi dyski:** Tak. Zapisuje w bibliotece.
- **Jak cofnąć:** „Przywróć cofniętą wersję”.

<a id="b-bazarr"></a>

#### Poszukaj w Bazarrze / Znajdź inne napisy

Szuka innych napisów w tym języku i próbuje ich po kolei, aż któreś będą pasować.

1. Jeśli obecne pobrał Bazarr, trafiają na jego czarną listę. Bazarr je usuwa, nigdy więcej ich nie wybierze i szuka innych.
2. Napisync mierzy to, co przyszło. Jeśli nie zgadzają się tylko czasy, poprawia je.
3. Pierwsze pasujące zostają. Jeśli nie ma żadnych, wracają poprzednie.

Próbuje najwyżej [3 na plik](#s-bazarr_candidates) i trzyma się [dziennego limitu](#s-bazarr_daily_limit). Gdy nic nie pasuje, stan to „Nie do naprawienia”, nawet jeśli wcześniej było „Rozjechane”. Kliknij „Sprawdź”, żeby odzyskać wynik pomiaru i przycisk „Napraw”.

Gdy dzienny limit się skończył albo dostawca odpoczywa, szukanie czeka, zwykle do następnego dnia. Stan zostaje wtedy taki, jaki był, i nadal możesz kliknąć „Napraw”. Dla kilku odcinków naraz: „Zaznacz” na stronie serialu, potem „Poszukaj w Bazarrze”. Szuka wtedy tylko w językach, w których napisów brakuje albo nie da się ich naprawić.

- **Kiedy go widać:** W „Więcej”, gdy stan nie jest dobry. Na stronie oceny jako „Znajdź inne napisy”, po kliknięciu „To nie są napisy do tego filmu”.
- **Zmienia pliki:** Tak, gdy coś pasuje. Oryginał trafia do kopii. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii. Wpis na czarnej liście zostaje. Możesz go usunąć w Bazarrze.

<a id="b-ask-again"></a>

#### Sprawdź teraz ponownie

Widoczne, gdy Bazarr nie mógł zapytać któregoś dostawcy napisów, bo ten odpoczywa. Bez kliknięcia Napisync próbuje ponownie następnego dnia.

Kliknięcie pyta Bazarra, czy dostawca nadal odpoczywa. Jeśli wrócił, szukanie rusza od razu. Jeśli nie, komunikat mówi, kto odpoczywa i co Bazarr podaje o jego powrocie, a plik czeka dalej. Samo pytanie nie zużywa limitu pobrań i nie rusza dysków.

- **Kiedy go widać:** Przy języku, który czeka na dostawcę, i na pasku zaznaczonych odcinków, gdy są takie pliki.
- **Zmienia pliki:** Tak, gdy dostawca wrócił i coś pasuje. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tylko gdy ruszy szukanie.
- **Jak cofnąć:** [„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii.

<a id="b-keep-asking"></a>

#### Ponawiaj / Zacznij ponawiać

To samo co [„Sprawdź teraz ponownie”](#b-ask-again), ale kilka razy: wybierasz, ile razy (od 1 do 15) i co ile (od 5 minut do 2 godzin). Działa też poza godzinami pracy i po północy, bo tak wybierasz, i przetrwa restart. Gdy dostawca wróci, rusza szukanie. Po ostatniej próbie plik czeka do następnego dnia.

Niezależnie od liczby czekających plików Bazarr dostaje jedno krótkie pytanie za wszystkie.

- **Kiedy go widać:** Przy języku, który czeka na dostawcę, i na pasku zaznaczonych odcinków, gdy są takie pliki.
- **Zmienia pliki:** Tak, gdy dostawca wróci i coś pasuje. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tylko gdy ruszy szukanie, a to może wypaść w nocy.
- **Jak cofnąć:** „Przestań ponawiać”.

<a id="b-stop-asking"></a>

#### Przestań ponawiać

Kończy „Ponawiaj”. Pliki znów czekają do następnego dnia.

- **Kiedy go widać:** Przy języku, przy którym trwa ponawianie, i w menu „Ponawiaj” na pasku zaznaczonych odcinków.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Ponawiaj”.

<a id="b-search-off"></a>

#### Nie szukaj

Odwołuje czekające szukanie w Bazarrze. Obecne napisy zostają.

- **Kiedy go widać:** Przy języku, który czeka na Bazarra. Udana naprawa sama odwołuje szukanie.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Poszukaj w Bazarrze”.

<a id="b-other"></a>

#### Inne napisy / Wybierz z listy

Otwiera stronę z listą tego, co może znaleźć Bazarr. Napisy wybierasz samodzielnie. Dla języków innych niż angielski jest tam też tłumaczenie z angielskiego. [Więcej o tym](#ch-bazarr).

- **Kiedy go widać:** W „Więcej”, gdy Bazarr jest połączony. Na stronie oceny jako „Wybierz z listy”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-human"></a>

#### Szukaj ludzkiego tłumaczenia

Szuka w Bazarrze napisów przetłumaczonych przez człowieka, żeby zastąpić to tłumaczenie maszynowe. Każde są mierzone i w razie potrzeby poprawiane. Inne tłumaczenia maszynowe są pomijane. Jeśli nic nie pasuje, obecne napisy zostają. Na czarną listę nic nie trafia.

- **Kiedy go widać:** W „Więcej”, gdy napisy są tłumaczeniem maszynowym, a Bazarr jest połączony.
- **Zmienia pliki:** Tak, gdy coś pasuje. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii.

<a id="b-human-off"></a>

#### Usuń z listy (ludzkie tłumaczenia)

Napisync przestaje szukać ludzkiego tłumaczenia tych napisów. Obecne zostają.

- **Kiedy go widać:** W „Więcej”, dopóki te napisy czekają na liście.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Szukaj ludzkiego tłumaczenia”.

<a id="b-translate"></a>

#### Przetłumacz z angielskiego / Przetłumacz

Zleca Bazarrowi przetłumaczenie angielskich napisów tego filmu. Nowe przejmują czasy angielskich, dlatego tamte muszą najpierw być zgodne. To tłumaczenie maszynowe i może zawierać błędy. Tłumacza wybierasz w Bazarrze: Google Translate działa bez klucza, Gemini wymaga klucza API, a Lingarr to osobny program. Okno podaje nazwę tłumacza, zanim się zgodzisz. Gdy w Bazarrze brakuje klucza lub adresu, mówi, gdzie go wpisać. Czy klucz działa, okaże się dopiero przy tłumaczeniu. Może to potrwać nawet godzinę.

- **Kiedy go widać:** W „Więcej” przy językach innych niż angielski i na stronie „Inne napisy”. Bazarr musi być połączony.
- **Zmienia pliki:** Tak. Poprzednie napisy trafiają do kopii. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii.

<a id="b-aside"></a>

#### Odłóż ten plik

Przenosi jeden z kilku plików napisów w tym samym języku poza bibliotekę, żeby odtwarzacz nie mógł go wybrać. Ostatniego pliku w języku nie da się odłożyć. Potem plik jest sprawdzany ponownie.

- **Kiedy go widać:** Gdy w języku jest więcej niż jeden plik: w „Więcej” i przy „Kolejny plik”.
- **Zmienia pliki:** Tak. Plik przechodzi do kopii. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Cofnij”](#b-undo) w Historii odkłada go z powrotem.

<a id="b-ignore"></a>

#### Ignoruj / Zostaw jak jest

Mówi Napisync, żeby zostawił te napisy w spokoju. Sprawdzenia je pomijają, także w monitorowanych tytułach, a poprawka czekająca na liście „Do zastosowania” znika.

- **Kiedy go widać:** W „Więcej”. Na stronie oceny jako „Zostaw jak jest”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Sprawdzaj znowu” w „Więcej”.

<a id="b-unignore"></a>

#### Sprawdzaj znowu

Kończy ignorowanie i od razu sprawdza plik.

- **Kiedy go widać:** W „Więcej”, gdy stan to „Ignorowane”.
- **Zmienia pliki:** Tak samo jak [„Sprawdź”](#b-check).
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** „Ignoruj”.

### Na dole strony

<a id="b-anime"></a>

#### Anime: Automatycznie / Zawsze anime / Nigdy

Ustala, czy ten tytuł jest traktowany jak anime: „Automatycznie”, „Zawsze anime” lub „Nigdy”. Napisy do anime są zwykle tłumaczone z japońskiego, więc Napisync porównuje ich czasy z oryginalnym dźwiękiem, bez piosenek i napisów na ekranie. Zmiana działa od następnego sprawdzenia.

- **Kiedy go widać:** Przy animacjach, tytułach japońskich i rozpoznanych jako anime.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Kliknij jeszcze raz.

[↑ Wróć do spisu treści](#contents)

<a id="ch-review"></a>

## 5. Ocena na klipach i przesuwanie

![Ocena: klip z napisami w dwóch językach, paski mowy i linii oraz przyciski decyzji](img/review.pl.png)

<details>
<summary>W tym rozdziale</summary>

- Klipy i odtwarzacz: [Przygotuj klipy / Odśwież klipy](#b-clips-make), [Odtwórz / Zatrzymaj](#b-play), [Klipy, na przykład „1. 5:20”](#b-clip)
- Przesuwanie: [Cały film / Początek / Koniec](#b-part), [−0,5 s, −0,1 s, +0,1 s, +0,5 s](#b-nudge), [Wyzeruj](#b-reset)
- Twoja decyzja: [Napisy pasują / Zapisz to przesunięcie](#b-rate-ok), [To nie są napisy do tego filmu](#b-rate-wrong), [Zdecyduję później](#b-later)

</details>

Gdy Napisync nie ma pewności, decyzja należy do Ciebie. Na stronie oceny jest do pięciu 10-sekundowych klipów z całego filmu, a napisy są rysowane na obrazie.

1. Kliknij „Odtwórz” i patrz na osobę, która mówi. Linia powinna pojawić się, gdy zaczyna mówić.
2. Przejdź przez kilka klipów: z początku, ze środka i z końca. Błąd często rośnie w stronę końca.
3. Jeśli linie się spóźniają, przesuń je przyciskami z minusem. Jeśli są za wcześnie, użyj przycisków z plusem. Zmianę widać od razu.
4. Gdy pasuje, kliknij duży zielony przycisk.

Pod obrazem są paski: „Mowa” pokazuje, kiedy ktoś mówi, a pozostałe, kiedy linie są na ekranie. Gdy paski leżą jeden pod drugim, napisy pasują. Kliknięcie paska przenosi w to miejsce.

Gdy na ocenę czekają dwa języki, link podpowiada, który ocenić najpierw: ten, w którym nakręcono film, a jeśli go nie ma, angielski. Napisync porówna z nim drugi i często nie trzeba go już oceniać.

Klipy to tylko kopie w danych Napisync. Film zostaje bez zmian, a z tej strony nic nie jest zapisywane, dopóki nie klikniesz zielonego przycisku.

<a id="ch-slider"></a>

### Wiele drobnych różnic naraz

Nie każdą drobną różnicę warto oglądać. Strony „Do oceny” i „Rozjechane” z menu mają suwak „Małe różnice”. Wybierz, o ile napisy mogą się dla Ciebie różnić, od 0,3 do 1,5 sekundy. Lista skróci się do tych, które się mieszczą, a [„Zaakceptuj te z listy”](#b-accept) oznaczy je wszystkie jako zgodne. Pliki się nie zmieniają, a [„Wycofaj akceptację”](#b-accept-back) przywraca je na listę.

### Klipy i odtwarzacz

<a id="b-clips-make"></a>

#### Przygotuj klipy / Odśwież klipy

Wycina z filmu krótkie fragmenty i pobiera linie napisów wokół nich. „Odśwież klipy” robi to ponownie, gdy napisy się zmieniły.

- **Kiedy go widać:** Na stronie oceny lub zmiany, gdy klipów nie ma albo są nieaktualne.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Usuń klipy”](#b-clips-clear) w Ustawieniach.

<a id="b-play"></a>

#### Odtwórz / Zatrzymaj

Uruchamia lub zatrzymuje klip. Tak samo działa kliknięcie obrazu.

- **Kiedy go widać:** Na obrazie.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie. Klip pochodzi z danych Napisync.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-clip"></a>

#### Klipy, na przykład „1. 5:20”

Otwiera ten klip. Czas mówi, z którego miejsca filmu pochodzi.

- **Kiedy go widać:** Pod nagłówkiem „Klipy po 10 s”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

### Przesuwanie

<a id="b-part"></a>

#### Cały film / Początek / Koniec

Wybiera, co przesuwają przyciski. „Cały film”: wszystkie linie o tyle samo. „Początek” albo „Koniec”: tylko ten koniec, a linie pomiędzy przesuwają się stopniowo. Użyj tego, gdy napisy pasują na początku, a potem coraz mniej.

- **Kiedy go widać:** Na stronie oceny, gdy jest więcej niż jeden klip.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-nudge"></a>

#### −0,5 s, −0,1 s, +0,1 s, +0,5 s

Przesuwa linie na tej stronie o pół sekundy albo o jedną dziesiątą: minus to wcześniej, plus to później. Najwyżej o 30 sekund. Nic nie jest jeszcze zapisywane.

- **Kiedy go widać:** Na stronie oceny.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Wyzeruj”.

<a id="b-reset"></a>

#### Wyzeruj

Usuwa Twoje przesunięcie na tej stronie.

- **Kiedy go widać:** Po przesunięciu linii.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

### Twoja decyzja

<a id="b-rate-ok"></a>

#### Napisy pasują / Zapisz to przesunięcie

Bez przesunięcia na przycisku jest „Napisy pasują”. Stan zmienia się na „Zgodne”, a późniejsze sprawdzenia nie ruszają Twojej oceny, dopóki pliki się nie zmienią. Z tymi napisami można potem porównać inne języki.

Po przesunięciu linii jest na nim „Zapisz to przesunięcie”, a kliknięcie zapisuje poprawione napisy. Napisync nie mierzy ich ponownie: tu decydują Twoje oczy.

- **Kiedy go widać:** Na stronie oceny, gdy klipy są gotowe.
- **Zmienia pliki:** „Napisy pasują”: nie. „Zapisz to przesunięcie”: tak, a oryginał trafia do kopii. W dry run przesunięcie trafia na listę „Do zastosowania”.
- **Budzi dyski:** Przy zapisie przesunięcia tak. Po ocenie inne języki mogą zostać zmierzone ponownie.
- **Jak cofnąć:** „Cofnij ocenę” w „Więcej”, a przy przesunięciu „Cofnij” w Historii.

<a id="b-rate-wrong"></a>

#### To nie są napisy do tego filmu

Pokazuje, co można zrobić, gdy w filmie mówią co innego, niż jest w napisach: „Znajdź inne napisy”, „Wybierz z listy”, „Zostaw jak jest”. Samo kliknięcie jeszcze nic nie robi.

- **Kiedy go widać:** Na stronie oceny.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-later"></a>

#### Zdecyduję później

Nic nie zmienia i otwiera następny plik czekający na ocenę.

- **Kiedy go widać:** Na stronie oceny.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

[↑ Wróć do spisu treści](#contents)

<a id="ch-history"></a>

## 6. Przed i po, Historia, cofanie, lista „Do zastosowania”

![Przed i po: ten sam klip ze starymi i nowymi czasami napisów](img/change.pl.png)

<details>
<summary>W tym rozdziale</summary>

- Lista „Do zastosowania”: [Zastosuj / Zastosuj wszystkie](#b-apply), [Usuń z listy / Wyczyść listę (poprawki)](#b-drop)
- Zmiany: [Cofnij / Cofnij mimo zmian / Przywróć cofnięte](#b-undo), [Cofnij całą partię](#b-undo-batch), [Cofnij (zmianę ustawień)](#b-undo-setting), [Zatwierdź](#b-approve), [Edytuj](#b-edit), [Przed / Po](#b-versions)

</details>

Przed każdą zmianą Napisync kopiuje oryginał do swoich danych, poza bibliotekę. „Historia” pokazuje wszystkie zmiany, od najnowszej, i prawie każdą można cofnąć. Są tam też zmiany ustawień.

### Lista „Do zastosowania”

Przy włączonym dry run „Napraw” niczego nie zapisuje. Gotowa poprawka trafia na tę listę, na górze „Historii”. Gdy ją obejrzysz i wyłączysz dry run, kliknij „Zastosuj”. Napisync zmierzy wtedy plik jeszcze raz, na wypadek gdyby się zmienił.

### Po cofnięciu

Cofnięte napisy dostają stan „Ignorowane”. Inaczej Napisync mógłby je poprawić przy następnym sprawdzeniu. Jeśli mają być sprawdzane, kliknij „Sprawdź”.

Cofanie działa też w dry run. Biblioteka musi być wtedy otwarta do zapisu.

### Lista „Do zastosowania”

<a id="b-apply"></a>

#### Zastosuj / Zastosuj wszystkie

Poprawia plik i sprawdza poprawkę, tak jak „Napraw”. Jeśli plik się zmienił, najpierw mierzy go jeszcze raz. Przesunięcie zrobione ręcznie zapisuje takie, jakie jest, jeśli napisy się nie zmieniły. „Zastosuj wszystkie” robi to dla całej listy.

- **Kiedy go widać:** Przy poprawkach na liście, gdy dry run jest wyłączony.
- **Zmienia pliki:** Tak, plik napisów. Najpierw oryginał trafia do kopii.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii.

<a id="b-drop"></a>

#### Usuń z listy / Wyczyść listę (poprawki)

Usuwa z listy jedną poprawkę albo wszystkie. Napisy zostają bez zmian, w stanie „Rozjechane”.

- **Kiedy go widać:** Przy poprawkach na liście.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Kliknij ponownie „Napraw” przy pliku.

### Zmiany

<a id="b-undo"></a>

#### Cofnij / Cofnij mimo zmian / Przywróć cofnięte

Przywraca plik dokładnie taki, jaki był przed tą zmianą. Okno najpierw pokazuje obie wersje. Jeśli plik ma kilka zmian, cofaj od najnowszej.

„Cofnij mimo zmian” oznacza, że ktoś od tamtej pory zmienił plik poza Napisync. Tamta wersja trafia do kopii. „Przywróć cofnięte” odwraca cofnięcie, a plik jest potem sprawdzany ponownie.

- **Kiedy go widać:** W „Historii” i na stronie „Przed i po”, dopóki istnieje kopia.
- **Zmienia pliki:** Tak, także w dry run. Stan zmienia się na „Ignorowane”.
- **Budzi dyski:** Tak. Zapisuje w bibliotece.
- **Jak cofnąć:** „Przywróć cofnięte”.

<a id="b-undo-batch"></a>

#### Cofnij całą partię

Cofa wszystko, co zmieniono jednym kliknięciem, na przykład cały sezon po „Napraw pewne”.

- **Kiedy go widać:** Nad zmianami, które należą do siebie.
- **Zmienia pliki:** Tak, także w dry run.
- **Budzi dyski:** Tak. Zapisuje w bibliotece.
- **Jak cofnąć:** Cofnięcie też ma taki przycisk.

<a id="b-undo-setting"></a>

#### Cofnij (zmianę ustawień)

Przywraca ustawienia sprzed tej zmiany. Klucze, tokeny i adresy powiadomień nie są zapamiętywane, więc tak nie wrócą.

- **Kiedy go widać:** Przy zmianach ustawień. Jeśli to samo ustawienie zmieniono później jeszcze raz, najpierw cofnij późniejszą zmianę.
- **Zmienia pliki:** Nie. Ale jeśli wyłącza dry run, Napisync znów może zapisywać. Okno o tym uprzedza.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Cofnij także to albo zmień ustawienie.

<a id="b-approve"></a>

#### Zatwierdź

Zapamiętuje, że ta zmiana jest obejrzana. Tytuł nie ma już znacznika „Naprawione, obejrzyj”. Pliki zostają bez zmian.

- **Kiedy go widać:** Na stronie „Przed i po”, dopóki nie klikniesz.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie trzeba. Samą zmianę nadal możesz cofnąć.

<a id="b-edit"></a>

#### Edytuj

Otwiera stronę oceny, na której możesz jeszcze trochę przesunąć poprawione napisy.

- **Kiedy go widać:** Na stronie „Przed i po”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Tak, gdy trzeba przygotować klipy.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-versions"></a>

#### Przed / Po

Pokazuje film ze starymi albo z nowymi napisami.

- **Kiedy go widać:** Nad obrazem na stronie „Przed i po”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

[↑ Wróć do spisu treści](#contents)

<a id="ch-tasks"></a>

## 7. Zadania: kolejność, pauza, zatrzymanie

<details>
<summary>W tym rozdziale</summary>

- Przyciski: [Wstrzymaj / Wznów pracę w tle](#b-pause), [Zatrzymaj](#b-stop), [Wyczyść kolejkę](#b-clear-queue), [Usuń wszystkie (grupę zadań)](#b-clear-lane), [Usuń wszystkie (ludzkie tłumaczenia)](#b-human-clear), [Usuń wszystkie (szukania w Bazarrze)](#b-search-clear), [Następne](#b-job-next), [Najpierw](#b-first), [Usuń (zadanie)](#b-job-remove)

</details>

Napisync robi jedno zadanie naraz. Reszta czeka w kolejce, w tej kolejności:

1. **„Kliknięte przez Ciebie”**: pojedyncze pliki. Działają o każdej porze.
2. **„Dużo plików naraz”**: sezon, tytuł lub zaznaczenie, które kliknięto. Też działają o każdej porze.
3. **„Synchronizacja”**: czytanie list i szukanie nowych plików. Tylko w godzinach pracy.
4. **„Sprawdzanie i naprawy”**: monitorowane tytuły. Tylko w godzinach pracy.

Nowe kliknięcie nigdy nie przerywa zadania, które trwa. „Ile to jeszcze potrwa” to szacunek na podstawie tego, ile takie zadania trwały ostatnio.

**Po restarcie** sprawdzenia, które czekały, ruszają dalej. Naprawy, pobrania, tłumaczenia i wycinanie CC nie zaczynają się same, żeby nic nie wykonało się dwa razy. Kliknij je ponownie.

### Przyciski

<a id="b-pause"></a>

#### Wstrzymaj / Wznów pracę w tle

Wstrzymuje skany i kolejkę z harmonogramu, dopóki nie klikniesz „Wznów”. Zadanie, które trwa, dokończy się. To, co klikniesz, nadal działa. Restart kończy pauzę.

- **Kiedy go widać:** Na stronie „Zadania” i na dole menu.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Kliknij jeszcze raz.

<a id="b-stop"></a>

#### Zatrzymaj

Kończy trwające zadanie przy najbliższym kroku. Nic niedokończonego nie zostanie zapisane, a gotowe pliki zostają gotowe.

- **Kiedy go widać:** Na stronie „Zadania”, gdy coś trwa.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Uruchom zadanie ponownie.

<a id="b-clear-queue"></a>

#### Wyczyść kolejkę

Usuwa wszystko, co czeka, także listę ludzkich tłumaczeń do znalezienia. Trwające zadanie działa dalej. Sprawdzenia monitorowanych tytułów wrócą z następnym skanem, ale to, co kliknięto, trzeba kliknąć jeszcze raz.

- **Kiedy go widać:** Na stronie „Zadania”. Jest szary, gdy nic nie czeka.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Kliknij zadania ponownie.

<a id="b-clear-lane"></a>

#### Usuń wszystkie (grupę zadań)

„Usuń wszystkie” usuwa z kolejki całą grupę. Przyciski z nazwą i liczbą, na przykład „Sprawdzenie: 12 ✕”, usuwają tylko zadania tego rodzaju.

- **Kiedy go widać:** Na stronie „Zadania”, przy każdej grupie.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Kliknij zadania ponownie.

<a id="b-human-clear"></a>

#### Usuń wszystkie (ludzkie tłumaczenia)

Napisync przestaje szukać ludzkich tłumaczeń, przy wszystkich plikach. Obecne napisy zostają.

- **Kiedy go widać:** Na stronie „Zadania”, przy „Ludzkie tłumaczenia do znalezienia”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Szukaj ludzkich tłumaczeń” przy sezonie lub tytule.

<a id="b-search-clear"></a>

#### Usuń wszystkie (szukania w Bazarrze)

Odwołuje wszystkie szukania w Bazarrze, które czekają na dostawcę albo na limit pobrań następnego dnia. Obecne napisy zostają.

- **Kiedy go widać:** Na stronie „Zadania”, przy „Szukania w Bazarrze, które czekają”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Poszukaj w Bazarrze” przy pliku, sezonie lub tytule.

<a id="b-job-next"></a>

#### Następne

Przesuwa to zadanie na sam początek. Ruszy jako następne, bez względu na godziny pracy i pauzę.

- **Kiedy go widać:** Na stronie „Zadania”, przy każdym zadaniu, które nie jest już pierwsze.
- **Zmienia pliki:** Tylko jeśli robi to samo zadanie.
- **Budzi dyski:** Gdy zadanie ruszy, może.
- **Jak cofnąć:** Przesuń na początek inne zadanie.

<a id="b-first"></a>

#### Najpierw

Ustawia wszystko, co czeka przy tym tytule lub sezonie, przed innymi dużymi zleceniami. Pojedyncze pliki, które klikniesz, nadal idą przodem. Godziny pracy już go nie wstrzymują.

- **Kiedy go widać:** Pod nagłówkiem „Ile to jeszcze potrwa”, na stronie „Zadania” i na stronie tytułu, gdy coś innego poszłoby przed nim.
- **Zmienia pliki:** Tylko jeśli robią to same zadania.
- **Budzi dyski:** Gdy zadania ruszą, mogą.
- **Jak cofnąć:** Kliknij „Najpierw” przy innym tytule.

<a id="b-job-remove"></a>

#### Usuń (zadanie)

Usuwa z kolejki to jedno zadanie. Plik wraca do stanu, który miał.

- **Kiedy go widać:** Na stronie „Zadania”, przy każdym zadaniu.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Kliknij zadanie ponownie.

[↑ Wróć do spisu treści](#contents)

<a id="ch-bazarr"></a>

## 8. Bazarr: inne napisy, ludzkie i maszynowe tłumaczenia

<details>
<summary>W tym rozdziale</summary>

- Strona „Inne napisy”: [Pobierz listę / Pobierz listę jeszcze raz](#b-offers), [Wybierz](#b-pick), [Języki na górze](#b-offers-lang)

</details>

Bazarr to osobny program, który pobiera napisy. Napisync może z niego korzystać, gdy go [połączysz](#s-bazarr_url), i mierzy to, co przyjdzie.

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

„Poszukaj w Bazarrze” wpisuje złe napisy na czarną listę Bazarra, jeśli pobrał je Bazarr. Napisync nie umie ich z niej zdjąć; możesz to zrobić w Bazarrze. Szukanie, które Napisync zaczyna sam, nigdy nie używa czarnej listy.

### Strona „Inne napisy”

<a id="b-offers"></a>

#### Pobierz listę / Pobierz listę jeszcze raz

Zleca Bazarrowi zapytanie wszystkich serwisów, co mają do tego filmu. Może to potrwać kilka minut, a lista pojawi się sama. Po restarcie przepada.

- **Kiedy go widać:** Na stronie „Inne napisy”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Może: Bazarr czasem czyta film.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-pick"></a>

#### Wybierz

Pobiera te napisy i zaczyna ich używać. Napisync je mierzy i w razie potrzeby poprawia czasy. Zostają nawet wtedy, gdy pomiar nie da jasnej odpowiedzi; stan to wtedy „Do oceny”. Liczy się to jako jedno z dziennych pobrań.

- **Kiedy go widać:** Przy każdej pozycji na liście.
- **Zmienia pliki:** Tak. Poprzednie napisy trafiają do kopii. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak. Czyta film z dysku.
- **Jak cofnąć:** [„Cofnij”](#b-undo) w Historii albo „Wróć do poprzedniej wersji” w „Więcej”. Oryginał jest w kopii.

<a id="b-offers-lang"></a>

#### Języki na górze

Otwiera tę samą stronę dla innego języka.

- **Kiedy go widać:** Gdy sprawdzany jest więcej niż jeden język.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

[↑ Wróć do spisu treści](#contents)

<a id="ch-cc"></a>

## 9. CC w obrazie

<details>
<summary>W tym rozdziale</summary>

- Przyciski: [Szukaj CC w obrazie](#b-cc-look), [Wytnij CC](#b-cc-cut), [Ignoruj CC](#b-cc-ignore), [Przestań ignorować](#b-cc-heed), [Wygląda dobrze, usuń oryginał](#b-cc-keep), [Przywróć oryginał](#b-cc-back)

</details>

Niektóre filmy, głównie nagrane z amerykańskiej telewizji, mają drugie napisy ukryte w danych obrazu. To closed captions, w skrócie CC. Nie ma ich na liście napisów, a niektóre odtwarzacze, na przykład Jellyfin w przeglądarce, pokazują je na tych, które wybierzesz. Wtedy dwa teksty nakładają się na siebie.

Napisync szuka ich przy każdym sprawdzeniu. Czyta po kilka sekund w czterech miejscach filmu. Jeśli są, na stronie tytułu widać „CC w obrazie” i ich język.

Język Napisync rozpoznaje po słowach, bo CC nie mają pewnej etykiety. Czyta w tym celu do czterech minut filmu. Jeśli widać „nieznany”, tekstu było za mało, program nie zna tego języka albo nie umie odczytać tego rodzaju CC.

### Wycinanie

**To jedyna funkcja, która zmienia film, i nigdy nie rusza sama.** Działa dla obrazu H.264 w plikach MKV. Tworzy obok filmu kopię bez CC, sprawdza, czy reszta jest taka sama, i dopiero wtedy podmienia plik. Obraz, dźwięk i inne napisy zostają bez zmian.

- Potrzebuje tyle wolnego miejsca, ile zajmuje film, i jeszcze 2 GB.
- Oryginał zostaje w ukrytym folderze `.subarr-backup` obok filmu, dopóki go nie usuniesz. Jeden film zajmuje więc przez jakiś czas dwa razy więcej miejsca.
- Filmu z drugim dowiązaniem do tego samego pliku (hardlink, używają ich programy do torrentów) Napisync nie rusza.

Zacznij od filmu, który w razie czego możesz zdobyć ponownie. Potem obejrzyj go i przewiń w kilku miejscach. Wtedy wybierz: „Wygląda dobrze, usuń oryginał” albo „Przywróć oryginał”.

### Przyciski

<a id="b-cc-look"></a>

#### Szukaj CC w obrazie

Szuka CC we wszystkich plikach zaznaczonych tytułów, bez mierzenia napisów.

- **Kiedy go widać:** Na pasku zaznaczonych tytułów.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Tak. Do 10 tytułów od razu, więcej w godzinach pracy.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-cc-cut"></a>

#### Wytnij CC

Wycina CC z filmu, tak jak opisano wyżej. Z liczbą: ze wszystkich takich plików sezonu lub tytułu, po kolei.

- **Kiedy go widać:** Przy pliku z „CC w obrazie”, gdy da się wyciąć. Przy sezonie i tytule, gdy takich plików jest co najmniej dwa. Na pasku zaznaczonych tytułów tylko wtedy, gdy lista jest przefiltrowana po „CC w obrazie”.
- **Zmienia pliki:** Tak, **film**. Oryginał zostaje obok. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak. Czyta i zapisuje cały film.
- **Jak cofnąć:** „Przywróć oryginał”, dopóki go nie usuniesz.

<a id="b-cc-ignore"></a>

#### Ignoruj CC

Napisync przestaje przypominać o CC w tym filmie. Plik znika z filtra „CC w obrazie”, z raportu tygodniowego i ze zbiorczego „Wytnij CC”. CC zostają w filmie, więc odtwarzacz nadal może je pokazywać. Gdy w jego miejscu pojawi się inny film, Napisync sprawdzi go od nowa.

- **Kiedy go widać:** Przy pliku z „CC w obrazie”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Przestań ignorować”, w tym samym miejscu.

<a id="b-cc-heed"></a>

#### Przestań ignorować

Znowu przypomina o CC w tym filmie.

- **Kiedy go widać:** Przy pliku z „CC w obrazie, ignorowane”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Kliknij ponownie „Ignoruj CC”.

<a id="b-cc-keep"></a>

#### Wygląda dobrze, usuń oryginał

Usuwa oryginalny film zachowany po wycięciu CC i zwalnia miejsce. Napisync najpierw sprawdza, czy nowy film jest na swoim miejscu.

- **Kiedy go widać:** Po wycięciu, na stronie tytułu i w „Historii”.
- **Zmienia pliki:** Tak, usuwa zachowany oryginał. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak.
- **Jak cofnąć:** **Tego nie da się cofnąć.**

<a id="b-cc-back"></a>

#### Przywróć oryginał

Przywraca oryginalny film. CC znów są w obrazie.

- **Kiedy go widać:** Po wycięciu, na stronie tytułu. W „Historii” ten przycisk to „Cofnij”.
- **Zmienia pliki:** Tak, film.
- **Budzi dyski:** Tak.
- **Jak cofnąć:** Wytnij CC ponownie.

[↑ Wróć do spisu treści](#contents)

<a id="ch-settings"></a>

## 10. Ustawienia, dział po dziale

<details>
<summary>W tym rozdziale</summary>

- Przyciski z wielu miejsc: [Zapisz](#b-save), [Kopiuj](#b-copy), [Anuluj / Zamknij](#b-window)
- Wygląd i język: [Język stron](#s-ui_language), [Motyw](#s-theme), [Animacje](#s-moves)
- Naprawianie: zapis: [Dry run](#s-dry_run), [Naprawiaj czasy bez pytania](#s-auto_fix), [Przy wątpliwościach słuchaj całego filmu](#s-listen_whole), [Rozstrzygaj wątpliwe bez pytania](#s-autopilot), [Monitoruj nowe seriale i filmy](#s-monitor_new)
- Naprawianie: Bazarr: [Szukaj lepszych napisów w Bazarrze](#s-bazarr_replace), [Dodawaj tytuły do Bazarra, gdy ich tam nie ma](#s-bazarr_set_profile), [Profil językowy w Bazarrze](#s-bazarr_profile), [Ile napisów próbować na plik](#s-bazarr_candidates), [Ile pobrań dziennie](#s-bazarr_daily_limit)
- Języki i napisy: [Sprawdzane języki](#s-languages), [Wyżej (strzałka)](#b-lang-up), [Usuń (język)](#b-lang-remove), [Dodaj język](#b-lang-add), [Dźwięk, który nie wymaga napisów](#s-home_language), [Plik bez języka w nazwie to pierwszy język z listy](#s-assume_untagged_sidecar), [Ufaj napisom z płyt (PGS, VobSub)](#s-trust_disc_subs), [Sprawdzaj też napisy wymuszone](#s-check_forced), [Usuwaj śmieciowe kody z plików](#s-clean_codes), [Traktuj anime inaczej](#s-anime_detect), [Dopuszczalna różnica, gdy jest tylko dubbing (sekundy)](#s-anime_dub_tolerance)
- Połączenia: [Sonarr: adres i klucz API](#s-sonarr_url), [Radarr: adres i klucz API](#s-radarr_url), [Bazarr: adres i klucz API](#s-bazarr_url), [Jellyfin: adres i klucz API](#s-jellyfin_url), [Plex: adres i token](#s-plex_url), [Test](#b-test), [Ścieżki: Sonarr i Radarr](#s-path_mappings), [Ścieżki: Jellyfin i Plex](#s-plex_path_mappings), [Webhooki: adresy i token](#s-webhook_token), [Utwórz token / Utwórz nowy token](#b-hook)
- Harmonogram: [Dni](#s-check_days), [Godziny](#s-check_hours), [Strefa czasowa](#s-time_zone), [Skan biblioteki co (minuty)](#s-scan_interval_min)
- Pomiar: kiedy napisy są zgodne: [Spóźnione najwyżej o (sekundy)](#s-accept_late), [Zbyt wczesne najwyżej o (sekundy)](#s-accept_early), [Zgodność punktów pomiaru (sekundy)](#s-sync_tolerance)
- Pomiar: próbki: [Miejsca sprawdzane w pliku](#s-check_clips), [Najmniej dobrych miejsc do wyniku](#s-min_clips), [Długość próbki (sekundy)](#s-clip_seconds), [Pomijaj początek i koniec (sekundy)](#s-skip_edges_sec)
- Pomiar: klipy do oceny: [Przygotowuj klipy z wyprzedzeniem](#s-clips_auto), [Najwyżej tyle miejsca (MB)](#s-clip_max_mb), [Trzymaj przez (dni)](#s-clip_max_days), [Usuń klipy](#b-clips-clear)
- Pomiar: Whisper: [Urządzenie](#s-whisper_device), [Silnik do sprawdzania](#s-speech_engine), [Model do sprawdzania](#s-check_model), [Wątki procesora](#s-cpu_threads), [Zwalniaj pamięć po (minuty bezczynności)](#s-whisper_idle_minutes)
- Kopie: [Usuń kopie filmów: Usuń](#b-backups-videos), [Usuń wszystkie kopie: Usuń wszystkie](#b-backups-all)
- Powiadomienia: [Adresy Apprise](#s-notify_urls), [Wyślij](#b-notify-test), [Wysyłaj raport](#s-weekly_report), [Wyślij raport teraz](#b-report-now), [Wiadomości o pojedynczych plikach](#s-notify_events)
- Bezpieczeństwo: [Sposób logowania](#s-auth_method), [Wymagaj logowania](#s-auth_required), [Nazwy serwera](#s-local_names), [Zmiana konta](#s-account), [Zmień konto](#b-account-change), [Klucz API](#s-api_key), [Utwórz nowy](#b-api-key-new)
- Diagnostyka: [Sprawdź działanie](#b-diagnostics)
- [Zmienne w pliku .env](#ch-env)

</details>

Zmiany na stronie „Ustawienia” liczą się dopiero po kliknięciu „Zapisz”. Wyjątki to motyw i animacje oraz przyciski, które coś tworzą lub usuwają. Każda zapisana zmiana jest w „Historii” i tam możesz ją cofnąć.

Pola z dopiskiem „Ustawione w pliku .env.” nie da się zmienić tutaj. Jak je zmienić: [zmienne w pliku .env](#ch-env).

Jeśli nie masz pewności, zostaw wartości domyślne. Na początku warto zajrzeć do języków i godzin pracy, a później do „Dry run”.

### Przyciski z wielu miejsc

<a id="b-save"></a>

#### Zapisz

Zapisuje naraz wszystkie działy strony. Jeśli któraś wartość jest niedozwolona, nic się nie zapisze, a komunikat wskaże pole. Za duża lub za mała liczba zmienia się na najbliższą dozwoloną.

- **Kiedy go widać:** Zawsze, na górze strony „Ustawienia”.
- **Zmienia pliki:** Nie, ale to, na co tu pozwolisz, decyduje, co Napisync może później zmieniać.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Cofnij” przy tej zmianie w „Historii”.

<a id="b-copy"></a>

#### Kopiuj

Kopiuje tekst obok, a na stronie „Logi” wszystkie pokazane linie.

- **Kiedy go widać:** Przy adresach, nowych kluczach i tokenach oraz na stronie „Logi”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-window"></a>

#### Anuluj / Zamknij

Zamyka okno i nic nie robi. Napisync pyta przed wszystkim, co duże lub nieodwracalne. Drugi przycisk w oknie wykonuje czynność. Klawisz Esc działa jak „Anuluj”.

- **Kiedy go widać:** W każdym oknie z pytaniem.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

### Wygląd i język

<a id="s-ui_language"></a>

#### Język stron

Język stron, powiadomień i raportu tygodniowego. Języki napisów to osobne ustawienie.

- **Domyślnie:** angielski.
- **Zalecane:** Język, w którym najwygodniej Ci czytać.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="s-theme"></a>

#### Motyw

Jasne lub ciemne strony. „Systemowy” robi to samo co telefon lub komputer.

- **Domyślnie:** Systemowy.
- **Kiedy zaczyna działać:** Od razu. Zapamiętuje to tylko ta przeglądarka.

<a id="s-moves"></a>

#### Animacje

Płynne przejścia i ruch przycisków.

- **Domyślnie:** włączone.
- **Wyłączone:** Strony zmieniają się bez ruchu. Przydatne, gdy stary telefon działa wolno.
- **Od czego zależy:** Gdy system prosi o mniej ruchu, animacji nie ma bez względu na ten wybór.
- **Kiedy zaczyna działać:** Od razu. Zapamiętuje to tylko ta przeglądarka.

### Naprawianie: zapis

<a id="s-dry_run"></a>

#### Dry run

Główna blokada. Dopóki jest włączona, Napisync nie zmienia żadnego pliku w bibliotece i niczego nie zamawia w Bazarrze.

- **Jak działa:** Każde miejsce, które zapisuje, pyta o tę blokadę tuż przed zapisem, więc zatrzymuje ona także zadania, które już były w kolejce. Wolno tylko cofać.
- **Domyślnie:** włączone.
- **Zalecane:** Włączone, dopóki nie obejrzysz wyników kilku tytułów i im nie zaufasz.
- **Włączone:** „Napraw” tylko wpisuje poprawkę na listę „Do zastosowania”. Przyciski Bazarra i CC są szare.
- **Wyłączone:** Napisync może zapisywać. W tej chwili nic się nie zmienia: poprawki z listy czekają na „Zastosuj”.
- **Od czego zależy:** Do zapisu potrzebne jest też `NAPISYNC_MEDIA_MODE=rw` w pliku .env.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="s-auto_fix"></a>

#### Naprawiaj czasy bez pytania

Napisync sam poprawia proste przypadki w monitorowanych tytułach, po sprawdzeniu, które je znalazło.

**Jak działa:** Proste znaczy:

- wszędzie to samo przesunięcie, najwyżej o 30 sekund, albo znana pomyłka w liczbie klatek
- zmierzone w co najmniej 4 miejscach, z samego dźwięku, a nie z porównania z innym językiem
- poprawione napisy przechodzą kontrolę w innych miejscach

Cała reszta dostaje stan „Rozjechane” i czeka na Ciebie, chyba że włączone jest też [„Rozstrzygaj wątpliwe bez pytania”](#s-autopilot). Oryginał zostaje w kopii, tak jak przy „Napraw”.

- **Domyślnie:** wyłączone.
- **Zalecane:** Wyłączone. Włącz, gdy naprawisz ręcznie kilkanaście plików i każdy wynik będzie dobry.
- **Włączone:** Napisy są poprawiane bez kliknięcia, także po „Sprawdź” w monitorowanym tytule.
- **Wyłączone:** Napisync tylko podaje wynik. „Napraw” klikasz samodzielnie.
- **Od czego zależy:** Wyłączony dry run i monitorowany tytuł. W dry run nic też samo nie trafia na listę „Do zastosowania”.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-listen_whole"></a>

#### Przy wątpliwościach słuchaj całego filmu

Gdy sprawdzenie w monitorowanym tytule kończy się stanem „Do oceny”, „Rozjechane” lub „Nie do naprawienia”, Napisync słucha całego filmu i porównuje każdą linię, a nie kilka krótkich fragmentów.

**Jak działa:** Znajduje to, czego nie widać po kilku fragmentach:

- dowolną liczbę części, gdy napisy są do innego montażu
- inną prędkość i inny montaż naraz
- napisy, w których każda linia jest przesunięta inaczej
- przesunięcia w tłumaczeniach, na podstawie poprawionych napisów w języku filmu albo rytmu mowy

Poprawkę liczy z co drugiej linii i sprawdza na pozostałych. Liczy się tylko wtedy, gdy dość wiele z nich trafia na miejsce. Dobrych wyników nigdy nie rusza i nic nie jest przez to mierzone ponownie.

- **Domyślnie:** włączone.
- **Zalecane:** Włączone.
- **Włączone:** Wątpliwe pliki dostają jeszcze jedno zadanie, po wszystkich sprawdzeniach. Film jest czytany z dysku raz, jednym ciągiem. To, co program usłyszał, zostaje, więc kolejne napisy do tego filmu nie wymagają czytania.
- **Wyłączone:** Wątpliwe pliki czekają na Ciebie po zwykłym sprawdzeniu.
- **Od czego zależy:** Godziny pracy. Anime jest pomijane.
- **Kiedy zaczyna działać:** W ciągu minuty po „Zapisz”, gdy kolejka sprawdzeń będzie pusta.

<a id="s-autopilot"></a>

#### Rozstrzygaj wątpliwe bez pytania

Zapisuje bez kliknięcia to, co znalazło „Przy wątpliwościach słuchaj całego filmu”.

**Jak działa:** Dla każdego wątpliwego pliku, w tej kolejności:

1. przesunięcie albo inna prędkość
2. dowolna liczba części
3. każda linia osobno
4. inne napisy z Bazarra, gdy włączone jest „Szukaj lepszych napisów w Bazarrze”

Wszystkie poprawki są najpierw liczone, a zapisywana jest tylko ta, która przejdzie kontrolę. Reszta trafia „Do oceny” z podanym powodem. Ta sama próba nie powtarza się, dopóki pliki się nie zmienią.

- **Domyślnie:** wyłączone.
- **Zalecane:** Wyłączone, dopóki kilku takich napraw nie sprawdzisz ręcznie. Potem włączone.
- **Włączone:** Zapisywane są też poprawki, które już są gotowe, bez ponownego słuchania. Gdy aktualizacja Napisync przyniesie lepszy sposób poprawiania, pliki poprawione w ten sposób są dopracowywane z zapisanego odsłuchu, bez czytania filmów.
- **Wyłączone:** Poprawka czeka: klikasz „Napraw”.
- **Od czego zależy:** Wyłączony dry run, monitorowany tytuł.
- **Kiedy zaczyna działać:** W ciągu minuty po „Zapisz”, gdy kolejka sprawdzeń będzie pusta.

<a id="s-monitor_new"></a>

#### Monitoruj nowe seriale i filmy

Tytuły, które od teraz dodasz do Sonarra lub Radarra, są od początku monitorowane.

- **Jak działa:** Gdy synchronizacja pierwszy raz znajdzie tytuł, włącza przy nim monitorowanie. Pliki są sprawdzane w godzinach pracy, nie natychmiast.
- **Domyślnie:** wyłączone.
- **Zalecane:** Na początku wyłączone. Włącz, jeśli Napisync ma pilnować całej biblioteki.
- **Włączone:** Każdy nowy tytuł jest sprawdzany sam.
- **Wyłączone:** „Monitoruj” klikasz przy wybranych tytułach.
- **Od czego zależy:** Tytuły, które już są na liście, się nie zmieniają. Do nich użyj „Zaznacz” i „Monitoruj”.
- **Kiedy zaczyna działać:** Od następnej synchronizacji po kliknięciu „Zapisz”.

### Naprawianie: Bazarr

<a id="s-bazarr_replace"></a>

#### Szukaj lepszych napisów w Bazarrze

Gdy sprawdzenie monitorowanego tytułu kończy się wynikiem „Nie do naprawienia”, Napisync sam prosi Bazarra o inne napisy.

- **Jak działa:** Mierzy to, co przyniesie Bazarr, i zostawia pierwsze, które pasują. W przeciwnym razie zostają stare. Nigdy nie używa czarnej listy. Nie dotyczy to plików w stanie „Brak napisów”: ich Bazarr szuka sam albo klikasz „Poszukaj w Bazarrze”. Nie dotyczy też stanu „Rozjechane”, chyba że włączone jest „Rozstrzygaj wątpliwe bez pytania”.
- **Domyślnie:** wyłączone.
- **Zalecane:** Na początku wyłączone. Włącz, gdy Bazarr jest połączony i ufasz wynikom.
- **Włączone:** Złe napisy są podmieniane bez kliknięcia, w ramach dziennego limitu.
- **Wyłączone:** „Poszukaj w Bazarrze” klikasz samodzielnie.
- **Od czego zależy:** Połączenie z Bazarrem, wyłączony dry run, monitorowany tytuł.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-bazarr_set_profile"></a>

#### Dodawaj tytuły do Bazarra, gdy ich tam nie ma

Przed szukaniem Napisync pilnuje, żeby Bazarr znał tytuł i miał dla niego profil językowy. Bez profilu Bazarr niczego nie znajdzie.

- **Domyślnie:** włączone.
- **Zalecane:** Włączone.
- **Włączone:** Tytuł bez profilu go dostaje. Od tej pory Bazarr sam też szuka do niego napisów. Napisync nie zabiera potem tego profilu.
- **Wyłączone:** Dla tytułów bez profilu szukanie kończy się niczym.
- **Od czego zależy:** Działa dla „Poszukaj w Bazarrze” i ludzkich tłumaczeń. „Inne napisy” nie ustawiają profilu.
- **Kiedy zaczyna działać:** Od następnego szukania po kliknięciu „Zapisz”.

<a id="s-bazarr_profile"></a>

#### Profil językowy w Bazarrze

Który profil dostają takie tytuły: jego nazwa albo numer w Bazarrze.

- **Domyślnie:** puste.
- **Zalecane:** Puste, jeśli masz jeden profil.
- **Puste:** Napisync bierze profil tylko z Twoim językiem, a jeśli takiego nie ma, najmniejszy, który go zawiera. Tak samo robi, gdy nie ma profilu o podanej nazwie.
- **Od czego zależy:** „Dodawaj tytuły do Bazarra, gdy ich tam nie ma”.
- **Kiedy zaczyna działać:** Od następnego szukania po kliknięciu „Zapisz”.

<a id="s-bazarr_candidates"></a>

#### Ile napisów próbować na plik

Ile napisów jedno szukanie pobiera i mierzy, zanim się podda.

- **Domyślnie:** 3.
- **Dozwolone:** od 1 do 10.
- **Zalecane:** 3.
- **Więcej:** Większa szansa, ale każda próba zużywa jedno z dziennych pobrań i kilka minut na pomiar.
- **Mniej:** Szybciej, ale wcześniej się poddaje.
- **Od czego zależy:** „Ile pobrań dziennie”.
- **Kiedy zaczyna działać:** Od następnego szukania po kliknięciu „Zapisz”.

<a id="s-bazarr_daily_limit"></a>

#### Ile pobrań dziennie

Ile napisów Napisync zamawia przez Bazarra w ciągu jednego dnia, dla wszystkich plików razem. Tego, co Bazarr pobiera sam, tu się nie liczy.

- **Jak działa:** Dzień zaczyna się o północy w Twojej strefie czasowej. Zlecenia ponad limit czekają na następny dzień. Tłumaczenia się nie liczą.
- **Domyślnie:** 20.
- **Dozwolone:** od 1 do 1000.
- **Zalecane:** Nie więcej, niż pozwalają Twoje serwisy z napisami. OpenSubtitles daje bez płatnego konta około 20 dziennie.
- **Więcej:** Więcej w ciągu dnia, ale serwisy mogą odmówić, a wtedy zabraknie też samemu Bazarrowi.
- **Mniej:** Zostawia pobrania na własne szukanie Bazarra.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

### Języki i napisy

<a id="s-languages"></a>

#### Sprawdzane języki

Języki, w których sprawdzane są napisy, od najważniejszego. W pierwszych krokach dwa pierwsze to „Pierwszy język” i „Drugi język”.

- **Jak działa:** Dwa pierwsze zawsze są mierzone z dźwiękiem. Kolejne są najpierw porównywane z tymi, które już są zgodne, co trwa krótko, a z dźwiękiem mierzone tylko wtedy, gdy to nie da wyraźnego „tak”.
- **Domyślnie:** tylko angielski.
- **Zalecane:** Języki, których naprawdę używasz. Jeśli do większości filmów masz napisy angielskie, angielski jako drugi język daje pewniejsze wyniki dla pozostałych.
- **Więcej:** Każdy język wydłuża sprawdzanie. Pliki już sprawdzone dostają w nowym języku stan „Niesprawdzone”, a monitorowane tytuły są sprawdzane ponownie.
- **Mniej:** Wyniki usuniętego języka są ukryte, nie skasowane. Pliki napisów zostają.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="b-lang-up"></a>

#### Wyżej (strzałka)

Przesuwa język o jedno miejsce w górę. Kolejność decyduje, które są mierzone z dźwiękiem.

- **Kiedy go widać:** Przy każdym języku na liście „Sprawdzane języki”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Przesuń inny w górę. Nic się nie liczy przed „Zapisz”.

<a id="b-lang-remove"></a>

#### Usuń (język)

Usuwa język z listy. Pliki napisów zostają na dysku.

- **Kiedy go widać:** Przy każdym języku na liście „Sprawdzane języki”. Ostatniego nie da się usunąć.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Dodaj język”. Jego wyniki wracają.

<a id="b-lang-add"></a>

#### Dodaj język

Dodaje na koniec listy język wybrany obok.

- **Kiedy go widać:** Pod listą „Sprawdzane języki”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Usuń go z listy.

<a id="s-home_language"></a>

#### Dźwięk, który nie wymaga napisów

Twój własny język. Film, w którym wszyscy w nim mówią, nie potrzebuje napisów, więc dostaje stan „Nie dotyczy”.

- **Jak działa:** Ten stan dostaje tytuł nakręcony w tym języku, film z dźwiękiem tylko w nim, a także film bez napisów w tym języku, ale z dubbingiem lub lektorem.
- **Domyślnie:** Brak: zawsze sprawdzaj.
- **Zalecane:** Twój język, jeśli jest też na liście sprawdzanych.
- **Puste:** Sprawdzany jest każdy film, a brak napisów zawsze jest zgłaszany.
- **Od czego zależy:** Działa tylko dla języka, który jest na liście sprawdzanych.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-assume_untagged_sidecar"></a>

#### Plik bez języka w nazwie to pierwszy język z listy

Co zrobić z plikiem takim jak `Film.srt`, którego nazwa nie mówi, jaki to język.

- **Domyślnie:** włączone.
- **Zalecane:** Włączone, jeśli takie pliki naprawdę są w pierwszym języku. W innym razie lepiej nadać im nazwy takie jak `Film.pl.srt`.
- **Włączone:** Plik jest używany, gdy sprawdzany język nie ma własnego pliku. Liczy się tylko dla pierwszego języka z listy. Pozostałe go nie używają.
- **Wyłączone:** Takie pliki są pomijane, a język ma stan „Brak napisów”, jeśli nie ma nic innego.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-trust_disc_subs"></a>

#### Ufaj napisom z płyt (PGS, VobSub)

Jak traktować napisy obrazkowe z Blu-ray i DVD. Nie mają tekstu, więc da się porównać z mową tylko rytm linii.

- **Domyślnie:** włączone.
- **Zalecane:** Włączone. Takie napisy prawie zawsze są dobre.
- **Włączone:** Są uznawane za dobre, chyba że szybki test pokaże wyraźną różnicę.
- **Wyłączone:** To, czego test nie potwierdzi, dostaje stan „Tylko obrazkowe” i czeka na Ciebie.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-check_forced"></a>

#### Sprawdzaj też napisy wymuszone

Napisy wymuszone tłumaczą tylko tabliczki i kwestie w obcym języku. W ich nazwie jest słowo „forced”.

- **Domyślnie:** wyłączone.
- **Zalecane:** Wyłączone.
- **Włączone:** Mogą zostać wybrane do sprawdzenia. Zwykle mają za mało linii, więc wynik to często „Do oceny”.
- **Wyłączone:** Są pomijane. Jeśli film ma tylko takie, liczy się jako „Brak napisów”.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-clean_codes"></a>

#### Usuwaj śmieciowe kody z plików

Niektóre pliki napisów zawierają kody takie jak `\h` albo `{\i1}`, które odtwarzacze pokazują jako tekst. To ustawienie usuwa je po sprawdzeniu.

- **Jak działa:** Tylko w plikach SRT i VTT obok filmu, w monitorowanych tytułach. Słowa i czasy zostają. Oryginał trafia do kopii.
- **Domyślnie:** wyłączone.
- **Zalecane:** Wyłączone. Włącz, jeśli widzisz takie kody na ekranie.
- **Włączone:** **Pliki zmieniają się bez kliknięcia**, także te zgodne. Możesz to cofnąć w „Historii”.
- **Wyłączone:** Kody zostają w plikach.
- **Od czego zależy:** Wyłączony dry run.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-anime_detect"></a>

#### Traktuj anime inaczej

Napisy do anime są zwykle tłumaczone z japońskiego, więc słowa angielskiego dubbingu do nich nie pasują. Przy anime Napisync porównuje tylko czasy, z oryginalnym dźwiękiem, i pomija piosenki oraz napisy na ekranie.

- **Jak działa:** Tytuł jest uznawany za anime, gdy Sonarr ma go jako „Anime”, ma tag lub gatunek anime albo jest japońską animacją.
- **Domyślnie:** włączone.
- **Zalecane:** Włączone.
- **Wyłączone:** Anime jest mierzone jak wszystko inne. Tytuły ustawione na „Zawsze anime” zostają anime.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-anime_dub_tolerance"></a>

#### Dopuszczalna różnica, gdy jest tylko dubbing (sekundy)

O ile mogą się różnić napisy do anime, gdy w filmie jest tylko dubbing do porównania.

- **Jak działa:** Kwestie dubbingu pasują do ruchu ust, a nie do oryginalnego tekstu, więc różnią się trochę nawet od dobrych napisów.
- **Domyślnie:** 0,75.
- **Dozwolone:** od 0,1 do 2,0.
- **Zalecane:** Zostaw wartość domyślną.
- **Więcej:** Więcej plików jest zgodnych, także takie, które trochę się różnią.
- **Mniej:** Dobre napisy mogą zostać uznane za rozjechane.
- **Od czego zależy:** Tylko dla tytułów traktowanych jak anime.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

### Połączenia

<a id="s-sonarr_url"></a>

#### Sonarr: adres i klucz API

Pod jakim adresem Napisync znajdzie Sonarra, na przykład `http://192.168.1.10:8989`, i klucz do niego. Klucz jest w Sonarrze: Settings → General. Napisync tylko czyta z Sonarra.

- **Jak działa:** Adres i klucz należą do siebie: nowy adres wymaga ponownego podania klucza, żeby zapisany klucz nigdy nie trafił na inny serwer.
- **Domyślnie:** puste.
- **Puste:** „Seriale” są puste albo zostaje stara lista.
- **Od czego zależy:** Podaj adres serwera, nie `localhost`: w kontenerze to sam Napisync.
- **Kiedy zaczyna działać:** Od razu po „Zapisz”: Napisync pobiera listę tytułów.

<a id="s-radarr_url"></a>

#### Radarr: adres i klucz API

To samo dla Radarra, w którym są filmy, na przykład `http://192.168.1.10:7878`.

- **Jak działa:** Adres i klucz należą do siebie: nowy adres wymaga ponownego podania klucza, żeby zapisany klucz nigdy nie trafił na inny serwer.
- **Domyślnie:** puste.
- **Puste:** „Filmy” są puste albo zostaje stara lista. Wystarczy jeden z tych dwóch programów.
- **Kiedy zaczyna działać:** Od razu po „Zapisz”: Napisync pobiera listę tytułów.

<a id="s-bazarr_url"></a>

#### Bazarr: adres i klucz API

Połączenie z Bazarrem, na przykład `http://192.168.1.10:6767`. Klucz jest w Bazarrze: Settings → General → Security.

- **Jak działa:** Adres i klucz należą do siebie: nowy adres wymaga ponownego podania klucza, żeby zapisany klucz nigdy nie trafił na inny serwer.
- **Domyślnie:** puste.
- **Puste:** Sprawdzanie i poprawianie czasów działają normalnie. Nie ma szukania innych napisów ani tłumaczenia.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="s-jellyfin_url"></a>

#### Jellyfin: adres i klucz API

Dzięki temu Jellyfin dowiaduje się o nowych i poprawionych napisach i pokazuje je po około minucie. Opisy tytułów pochodzą z Jellyfina, w języku, który tam jest ustawiony.

- **Jak działa:** Klucz tworzysz w Jellyfinie: Panel sterowania → Klucze API. Adres i klucz należą do siebie: nowy adres wymaga ponownego podania klucza, żeby zapisany klucz nigdy nie trafił na inny serwer.
- **Domyślnie:** puste.
- **Puste:** Jellyfin znajdzie napisy dopiero przy skanowaniu biblioteki.
- **Od czego zależy:** Jeśli Jellyfin widzi pliki pod innymi ścieżkami, wypełnij ścieżki dla „Jellyfin i Plex”.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="s-plex_url"></a>

#### Plex: adres i token

Zleca Plexowi przejrzenie folderu filmu po zmianie napisów. Autor nie próbował tego z prawdziwym Plexem.

- **Domyślnie:** puste.
- **Puste:** Plex znajdzie napisy przy skanowaniu biblioteki.
- **Od czego zależy:** Ścieżki dla „Jellyfin i Plex”, gdy Plex widzi pliki gdzie indziej.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="b-test"></a>

#### Test

Próbuje się połączyć z tym, co jest teraz w polach, zanim to zapiszesz. Przy Jellyfinie porównuje też ścieżki plików. Niczego nie zapisuje.

- **Kiedy go widać:** Przy kluczach Sonarra, Radarra, Bazarra i Jellyfina.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="s-path_mappings"></a>

#### Ścieżki: Sonarr i Radarr

Tłumaczy ścieżki, gdy Sonarr lub Radarr widzi bibliotekę w innym miejscu niż Napisync. Jedna linia na folder: ścieżka w Sonarrze, `=`, ścieżka w Napisync. W pierwszych krokach to pole nazywa się „Inne ścieżki”.

- **Jak działa:** Przykład: Sonarr podaje `/tv/Harbour`, a Napisync ma ten sam folder w `/data/tv/Harbour`. Linia to `/tv=/data/tv`. Skan sam też szuka brakujących folderów i dopisuje linię, gdy ma pewność; wpis o tym jest w „Aktywności”.
- **Domyślnie:** puste.
- **Zalecane:** Puste. Najlepiej, gdy wszystkie programy widzą bibliotekę pod tą samą ścieżką.
- **Puste:** Ścieżki są używane tak, jak podają je Sonarr i Radarr.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="s-plex_path_mappings"></a>

#### Ścieżki: Jellyfin i Plex

To samo dla Jellyfina i Plexa: ścieżka w Sonarrze lub Radarrze, `=`, ścieżka w Jellyfinie.

- **Domyślnie:** puste.
- **Zalecane:** Kliknij „Test” przy Jellyfinie: powie, czy ścieżki się zgadzają i jakie powinny być.
- **Puste:** Jellyfin i Plex dostają ścieżki z Sonarra i Radarra.
- **Od czego zależy:** Używane tylko, gdy Jellyfin lub Plex jest połączony.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="s-webhook_token"></a>

#### Webhooki: adresy i token

Dzięki webhookowi Sonarr i Radarr mówią Napisync o nowym pliku, więc nie trzeba czekać na następny skan. Tu są adresy do tego, a token to hasło, które muszą wysłać.

- **Jak działa:** W Sonarrze i Radarrze: Settings → Connect → Webhook. Wpisz adres, zaznacz On File Import i On File Upgrade, włącz Show Advanced i dodaj nagłówek `X-Webhook-Token` z tokenem.
- **Domyślnie:** brak tokenu.
- **Puste:** Webhooki są odrzucane. Nowe pliki znajduje skan.
- **Od czego zależy:** Nowe pliki i tak są sprawdzane tylko w monitorowanych tytułach i w godzinach pracy.
- **Kiedy zaczyna działać:** Od razu. „Zapisz” nie jest potrzebne.

<a id="b-hook"></a>

#### Utwórz token / Utwórz nowy token

Tworzy token do webhooków i pokazuje go jeden raz. Skopiuj go od razu. Nowy token zastępuje stary, który przestaje działać: wpisz nowy w Sonarrze i w Radarrze.

- **Kiedy go widać:** W dziale „Połączenia”, pod nagłówkiem „Webhooki”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Stary token nie wróci. Utwórz kolejny.

### Harmonogram

<a id="s-check_days"></a>

#### Dni

W które dni Napisync może pracować sam.

- **Domyślnie:** codziennie.
- **Zalecane:** Wszystkie dni.
- **Wyłączone:** W pozostałe dni robione jest tylko to, co klikniesz. Co najmniej jeden dzień musi zostać wybrany.
- **Od czego zależy:** „Godziny”.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="s-check_hours"></a>

#### Godziny

Godziny pracy: kiedy Napisync może sam skanować i sprawdzać. Na przykład `10-19` albo `22-6` przez noc.

- **Jak działa:** Pomiar zajmuje procesor i budzi dyski, więc mieści się w tych godzinach. Zadanie, które nie zdąży się skończyć, przerywa i zaczyna od nowa w następnym oknie. To, co klikniesz, działa o każdej porze.
- **Domyślnie:** 10-19.
- **Zalecane:** Godziny, w których dyski i tak pracują, a nikt nie potrzebuje pełnej mocy serwera.
- **Więcej:** Dłuższe okno: biblioteka będzie gotowa szybciej.
- **Mniej:** Krótsze okno: duża biblioteka potrwa dłużej.
- **Puste:** Napisync może pracować całą dobę.
- **Od czego zależy:** „Dni” i „Strefa czasowa”.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="s-time_zone"></a>

#### Strefa czasowa

Strefa dla godzin pracy, wszystkich godzin na stronach, raportu tygodniowego i dziennego limitu pobrań.

- **Domyślnie:** jak na serwerze.
- **Zalecane:** Strefa, w której mieszkasz. Obok pola widać, która jest godzina według Napisync.
- **Puste:** Strefa z `TZ` w pliku .env.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="s-scan_interval_min"></a>

#### Skan biblioteki co (minuty)

Jak często Napisync szuka nowych i zmienionych plików w monitorowanych tytułach.

- **Jak działa:** Skan sprawdza nazwy, rozmiary i daty plików, co budzi dyski. Mierzone są potem tylko pliki nowe lub zmienione.
- **Domyślnie:** 360.
- **Dozwolone:** od 15 do 10080.
- **Zalecane:** 360, czyli 6 godzin. Z webhookami wystarczy nawet raz dziennie (1440).
- **Więcej:** Dyski budzą się rzadziej, ale zmiany są zauważane później.
- **Mniej:** Zmiany są zauważane szybciej, a dyski budzą się częściej.
- **Od czego zależy:** Skan czeka na godziny pracy.
- **Kiedy zaczyna działać:** Krótszy czas w ciągu minuty po „Zapisz”, dłuższy po następnym skanie.

### Pomiar: kiedy napisy są zgodne

<a id="s-accept_late"></a>

#### Spóźnione najwyżej o (sekundy)

Napisy, które pojawiają się najwyżej o tyle po słowach, nadal są zgodne.

- **Domyślnie:** 0,3.
- **Dozwolone:** od 0,1 do 2,0.
- **Zalecane:** Zostaw wartość domyślną.
- **Więcej:** Mniej plików ma stan „Rozjechane”, ale część linii będzie widocznie spóźniona. Łatwiej też przechodzi kontrola poprawki.
- **Mniej:** Więcej plików wymaga naprawy. Pomiar w jednym miejscu ma dokładność około 0,2 s, więc bardzo małe wartości zgłaszają błędy, których nie ma.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-accept_early"></a>

#### Zbyt wczesne najwyżej o (sekundy)

Napisy, które pojawiają się najwyżej o tyle przed słowami, nadal są zgodne.

- **Jak działa:** Granica jest szersza niż dla spóźnionych, bo linie trochę zbyt wczesne czyta się bez kłopotu. Tak robi się wiele dobrych napisów.
- **Domyślnie:** 0,7.
- **Dozwolone:** od 0,1 do 2,0.
- **Zalecane:** Zostaw wartość domyślną.
- **Więcej:** Mniej plików ma stan „Rozjechane”, ale napisy mogą zdradzić puentę.
- **Mniej:** Dobre napisy, które zaczynają się trochę wcześniej, mogą zostać zgłoszone.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-sync_tolerance"></a>

#### Zgodność punktów pomiaru (sekundy)

Jak blisko siebie muszą być zmierzone miejsca, żeby Napisync uznał, że wie, co jest nie tak.

- **Jak działa:** Przykład: spóźnienie 2,0, 2,1 i 1,9 sekundy w trzech miejscach się zgadza, więc to przesunięcie o 2 sekundy. 2,0, 0,5 i 3,5 się nie zgadza, więc nim nie jest. Gdy porównywany jest tylko rytm mowy, wartość wynosi co najmniej 0,5.
- **Domyślnie:** 0,35.
- **Dozwolone:** od 0,1 do 2,0.
- **Zalecane:** Zostaw wartość domyślną.
- **Więcej:** Więcej wyników i mniej ocen, ale są mniej pewne.
- **Mniej:** Więcej plików trafia do stanu „Do oceny”.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

### Pomiar: próbki

<a id="s-check_clips"></a>

#### Miejsca sprawdzane w pliku

W ilu miejscach filmu Napisync słucha.

- **Jak działa:** Są rozłożone równo po całym filmie, tam, gdzie napisy mają dużo tekstu. Gdy w jakimś miejscu nikt nie mówi, próbuje obok. Jeśli pierwsze miejsca nie pokażą, że wszystko jest dobrze, słucha w kolejnych, nawet około trzy razy tylu.
- **Domyślnie:** 5.
- **Dozwolone:** od 3 do 10.
- **Zalecane:** 5.
- **Więcej:** Pewniejszy wynik, ale każde sprawdzenie trwa dłużej.
- **Mniej:** Szybciej, ale łatwiej przeoczyć błąd w jednej części filmu. Przy mniej niż 4 dobrych miejscach nic nie jest pewne, więc „Napraw pewne” znajdzie mniej.
- **Od czego zależy:** „Najmniej dobrych miejsc do wyniku” nie może być większe.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-min_clips"></a>

#### Najmniej dobrych miejsc do wyniku

Miejsce jest dobre, gdy naprawdę dało się je zmierzyć. Gdy dobrych jest mniej, stan to „Do oceny”.

- **Domyślnie:** 3.
- **Dozwolone:** od 2 do 8.
- **Zalecane:** 3.
- **Więcej:** Wyniki są pewniejsze, ale więcej plików trafia do oceny, głównie filmy, w których mało mówią.
- **Mniej:** Mniej ocen, ale dwa miejsca to mało.
- **Od czego zależy:** Jeśli jest większe niż „Miejsca sprawdzane w pliku”, zmniejszy się przy zapisie.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-clip_seconds"></a>

#### Długość próbki (sekundy)

Jak długo Napisync słucha w jednym miejscu, gdy porównuje słowa.

- **Domyślnie:** 30.
- **Dozwolone:** od 15 do 60.
- **Zalecane:** 30.
- **Więcej:** Więcej słów w każdym miejscu, więc mniej z nich odpada, ale sprawdzanie trwa dłużej.
- **Mniej:** Szybciej, ale słów do porównania może być za mało.
- **Od czego zależy:** Gdy dźwięk i napisy są w różnych językach, próbka ma zawsze 120 sekund, bez względu na to ustawienie.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-skip_edges_sec"></a>

#### Pomijaj początek i koniec (sekundy)

Jaka część na początku i na końcu jest pomijana przy wyborze miejsc. Zwykle jest tam muzyka i napisy końcowe.

- **Jak działa:** Nigdy nie jest to więcej niż jedna dziesiąta filmu. W odcinku trwającym 20 minut to 120 sekund.
- **Domyślnie:** 120.
- **Dozwolone:** od 0 do 600.
- **Zalecane:** Zostaw wartość domyślną.
- **Więcej:** Przydatne przy filmach z długą czołówką. Łatwiej przeoczyć błędy przy końcach.
- **Mniej:** Napisync słucha też blisko końców. 0 niczego nie pomija.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

### Pomiar: klipy do oceny

<a id="s-clips_auto"></a>

#### Przygotowuj klipy z wyprzedzeniem

Przygotowuje klipy na stronę oceny zaraz po sprawdzeniu, które kończy się stanem „Do oceny”.

- **Domyślnie:** wyłączone.
- **Zalecane:** Włączone, jeśli oceniasz wiele plików z rzędu. W innym razie wyłączone.
- **Włączone:** „Oceń” otwiera się od razu, ale klipy powstają też dla plików, do których nigdy nie zajrzysz.
- **Wyłączone:** Klipy powstają po kliknięciu „Oceń”. Trzeba chwilę poczekać, a dyski mogą się obudzić.
- **Od czego zależy:** Godziny pracy. W tytułach niemonitorowanych nie dzieje się to po „Sprawdź”.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-clip_max_mb"></a>

#### Najwyżej tyle miejsca (MB)

Ile miejsca mogą zająć wszystkie klipy razem w danych Napisync.

- **Domyślnie:** 1024.
- **Dozwolone:** od 50 do 50000.
- **Zalecane:** Zostaw wartość domyślną.
- **Więcej:** Starsze klipy zostają dłużej.
- **Mniej:** Starsze klipy znikają szybciej, od najstarszych. Można je przygotować ponownie.
- **Kiedy zaczyna działać:** Przy następnych klipach albo przy codziennym porządkowaniu.

<a id="s-clip_max_days"></a>

#### Trzymaj przez (dni)

Po tylu dniach klipy są usuwane. Tak samo zapamiętane teksty napisów wbudowanych w filmy, które przyspieszają ponowne sprawdzanie.

- **Domyślnie:** 14.
- **Dozwolone:** od 1 do 365.
- **Zalecane:** Zostaw wartość domyślną.
- **Więcej:** Zostają dłużej i zajmują więcej miejsca.
- **Mniej:** Znikają szybciej. Można je przygotować ponownie.
- **Kiedy zaczyna działać:** Przy codziennym porządkowaniu.

<a id="b-clips-clear"></a>

#### Usuń klipy

Usuwa wszystkie klipy z danych Napisync. Filmów w bibliotece nie rusza.

- **Kiedy go widać:** W dziale „Pomiar i klipy”.
- **Zmienia pliki:** Tylko klipy.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Przygotuj klipy” robi je ponownie.

### Pomiar: Whisper

<a id="s-whisper_device"></a>

#### Urządzenie

Whisper to program, który zamienia mowę na słowa. Może działać na procesorze (`cpu`) albo na karcie graficznej NVIDIA (`cuda`).

- **Jak działa:** `auto` bierze kartę, jeśli ją znajdzie, a w innym razie procesor.
- **Domyślnie:** auto.
- **Zalecane:** auto.
- **Od czego zależy:** `cuda` wymaga karty i obrazu zbudowanego pod nią. Bez tego sprawdzanie kończy się błędem.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-speech_engine"></a>

#### Silnik do sprawdzania

Który program słucha próbek i całych filmów, gdy sprawdzane są napisy: Whisper czy TinyASR (od Telegrama).

- **Jak działa:** TinyASR zna angielski, hiszpański, włoski, portugalski, polski, czeski i słowacki. Inne języki i całe pisanie napisów idą do Whispera. Gdy w części filmu usłyszy za mało słów, tę część jeszcze raz słucha Whisper `small`.
- **Domyślnie:** Whisper.
- **Zalecane:** TinyASR na procesorze. Na 50 filmach był kilka razy szybszy od Whispera `small`, zużywał około 125 MB pamięci zamiast około 1 GB, a więcej linii trafiało na swoje miejsce. Whisper z kartą graficzną.
- **Od czego zależy:** TinyASR jest w obrazie na procesor, a nie w tym na karty NVIDIA. Zmiana nie sprawia, że Napisync sprawdza bibliotekę od nowa.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-check_model"></a>

#### Model do sprawdzania

Która wersja Whispera słucha próbek.

- **Domyślnie:** small.
- **Zalecane:** small. Jest już w obrazie.
- **Więcej:** `medium` i modele `large` rozpoznają więcej słów, ale na procesorze są kilka razy wolniejsze i potrzebują więcej pamięci.
- **Mniej:** `base` i `tiny` są szybsze, ale słyszą mniej słów, więc więcej plików trafia do oceny.
- **Od czego zależy:** Każdy model poza `small` i `base` jest raz pobierany z internetu, przy pierwszym użyciu.
- **Kiedy zaczyna działać:** Od następnego sprawdzenia po kliknięciu „Zapisz”. Wyniki, które już są, zostają, dopóki plik nie zostanie sprawdzony ponownie.

<a id="s-cpu_threads"></a>

#### Wątki procesora

Ile części pracy Whisper robi jednocześnie.

- **Domyślnie:** 0.
- **Dozwolone:** od 0 do 64.
- **Zalecane:** 0. Wtedy liczy się liczba z `NAPISYNC_THREADS` w pliku .env.
- **Więcej:** Pomaga tylko do liczby rdzeni, których może używać kontener. Więcej spowalnia.
- **Mniej:** Przy 1 sprawdzanie jest wolniejsze, a inne programy mają więcej mocy.
- **Od czego zależy:** `NAPISYNC_CPUS` w pliku .env.
- **Kiedy zaczyna działać:** Przy następnym uruchomieniu Whispera, po okresie bezczynności.

<a id="s-whisper_idle_minutes"></a>

#### Zwalniaj pamięć po (minuty bezczynności)

Whisper trzyma swój model w pamięci. Gdy przez tyle czasu nie ma nic do roboty, jest zamykany, a pamięć się zwalnia.

- **Domyślnie:** 5.
- **Dozwolone:** od 1 do 240.
- **Zalecane:** 5.
- **Więcej:** Następne sprawdzenie rusza o kilka sekund szybciej, ale pamięć jest zajęta.
- **Mniej:** Pamięć zwalnia się szybciej.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

### Kopie

Oryginały napisów leżą w folderze `originals` w danych Napisync i zostają, dopóki ich nie usuniesz. „Dostęp do biblioteki” mówi, czy Napisync może tam pisać; sprawdza się to przy skanach monitorowanych tytułów.

<a id="b-backups-videos"></a>

#### Usuń kopie filmów: Usuń

Usuwa oryginały filmów, na przykład po „Wytnij CC”. Oryginał zostaje, gdy brakuje nowego filmu albo jest on uszkodzony.

- **Kiedy go widać:** W dziale „Kopie”, przy „Usuń kopie filmów”.
- **Zmienia pliki:** Tak, usuwa zachowane oryginały. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak.
- **Jak cofnąć:** **Tego nie da się cofnąć.**

<a id="b-backups-all"></a>

#### Usuń wszystkie kopie: Usuń wszystkie

Usuwa oryginały wszystkich zmian: napisów i filmów. Potem nie da się cofnąć żadnej dotychczasowej zmiany. Pliki w bibliotece zostają takie, jakie są teraz.

- **Kiedy go widać:** W dziale „Kopie”, przy „Usuń wszystkie kopie”.
- **Zmienia pliki:** Tak, usuwa zachowane oryginały. Przycisk działa tylko przy wyłączonym dry run.
- **Budzi dyski:** Tak.
- **Jak cofnąć:** **Tego nie da się cofnąć.**

### Powiadomienia

<a id="s-notify_urls"></a>

#### Adresy Apprise

Dokąd wysyłać wiadomości: Discord, Telegram, ntfy, e-mail i inne. Jeden adres na linię, w zapisie programu Apprise, na przykład `discord://…`.

- **Jak działa:** Taki adres zawiera tajny token, więc po zapisaniu widać tylko jego koniec. Tych linii nie zmieniaj. Żeby wymienić adres, usuń linię i wpisz nowy.
- **Domyślnie:** puste.
- **Puste:** Nic nie jest wysyłane i nie ma raportu tygodniowego.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="b-notify-test"></a>

#### Wyślij

Zapisuje ustawienia i wysyła próbną wiadomość na wszystkie adresy.

- **Kiedy go widać:** Przy „Próbna wiadomość”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Wysłanej wiadomości nie da się cofnąć.

<a id="s-weekly_report"></a>

#### Wysyłaj raport

W sobotę o 19:00 przychodzi podsumowanie: co naprawiono, co czeka na Ciebie, czego brakuje. Jeśli serwer był wtedy wyłączony, przyjdzie później, najpóźniej w niedzielę.

- **Domyślnie:** włączone.
- **Zalecane:** Włączone.
- **Wyłączone:** Bez raportu. Nadal możesz wysłać go ręcznie.
- **Od czego zależy:** Adres w „Adresy Apprise”. Nie budzi dysków.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="b-report-now"></a>

#### Wyślij raport teraz

Wysyła raport z obecnymi liczbami na zapisane adresy.

- **Kiedy go widać:** Przy „Raport na teraz”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Wysłanej wiadomości nie da się cofnąć.

<a id="s-notify_events"></a>

#### Wiadomości o pojedynczych plikach

Wiadomości, które przychodzą od razu: „Naprawione napisy”, „Plik do oceny”, „Nie udało się naprawić”. Każda ma osobny przełącznik.

- **Domyślnie:** żadne.
- **Zalecane:** Wyłączone albo tylko „Nie udało się naprawić”. Resztę powie raport tygodniowy.
- **Włączone:** Jedna wiadomość na każdy plik. Przy sprawdzaniu dużej biblioteki może ich być dużo.
- **Od czego zależy:** Adres w „Adresy Apprise”.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

### Bezpieczeństwo

<a id="s-auth_method"></a>

#### Sposób logowania

Jak się logujesz. „Formularz” to strona logowania Napisync. „Okno przeglądarki (Basic)” to małe okno przeglądarki. „Zewnętrzne (reverse proxy)” wyłącza własne logowanie Napisync.

- **Domyślnie:** Formularz.
- **Zalecane:** Formularz.
- **Od czego zależy:** „Zewnętrzne (reverse proxy)” wybierz tylko wtedy, gdy inny program przed Napisync sprawdza, kto wchodzi, i nikt nie dostanie się bezpośrednio do portu. W innym razie **wejdzie każdy z sieci**.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="s-auth_required"></a>

#### Wymagaj logowania

Czy logowanie jest potrzebne także w Twojej sieci domowej.

- **Jak działa:** Przy „Poza siecią lokalną” urządzenia w domu wchodzą bez hasła, gdy otwierają Napisync przez adres IP, lokalną nazwę taką jak `nas.lan` albo jedną z nazw w „Nazwy serwera”.
- **Domyślnie:** Zawsze.
- **Zalecane:** Zawsze. W innym razie każde urządzenie w domu, także telefon gościa, może zmieniać napisy i ustawienia.
- **Od czego zależy:** Przez reverse proxy logowanie jest potrzebne zawsze. Bez logowania zmiana tych ustawień wymaga obecnego hasła w „Zmiana konta”.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="s-local_names"></a>

#### Nazwy serwera

Własne nazwy, pod którymi otwierasz Napisync w domu, oddzielone przecinkami, na przykład `napisync.example.com`.

- **Jak działa:** Chroni to przed obcymi stronami, które udają, że są w domu. Adresy IP i nazwy takie jak `nas` czy `nas.lan` są znane bez tego.
- **Domyślnie:** puste.
- **Puste:** Dobre prawie dla każdego.
- **Od czego zależy:** Ma znaczenie tylko przy „Poza siecią lokalną”.
- **Kiedy zaczyna działać:** Od razu po kliknięciu „Zapisz”.

<a id="s-account"></a>

#### Zmiana konta

Nazwa i hasło, którymi się logujesz. Do każdej zmiany potrzebne jest obecne hasło.

- **Jak działa:** Hasło jest zapisane w postaci, z której nie da się go odczytać. Jeśli je zapomnisz, nie da się go pokazać.
- **Domyślnie:** None.
- **Zalecane:** Długie hasło, którego nie używasz nigdzie indziej. Co najmniej 8 znaków.
- **Kiedy zaczyna działać:** Po kliknięciu „Zmień konto”, nie „Zapisz”.

<a id="b-account-change"></a>

#### Zmień konto

Zapisuje nową nazwę i hasło. Wszystkie inne przeglądarki muszą zalogować się ponownie.

- **Kiedy go widać:** W dziale „Bezpieczeństwo”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Zmień jeszcze raz. Stare hasło nie jest pamiętane.

<a id="s-api_key"></a>

#### Klucz API

Klucz dla własnych skryptów, wysyłany w nagłówku `X-Api-Key`. Kto go ma, może w Napisync wszystko, bez hasła.

- **Jak działa:** Napisync tworzy klucz przy pierwszym starcie. Strona pokazuje tylko jego koniec.
- **Domyślnie:** tworzy się sam.
- **Zalecane:** Jeśli nie masz skryptów, nie jest Ci potrzebny.
- **Kiedy zaczyna działać:** Od razu. „Zapisz” nie jest potrzebne.

<a id="b-api-key-new"></a>

#### Utwórz nowy

Tworzy nowy klucz API i pokazuje go jeden raz. Stary od razu przestaje działać.

- **Kiedy go widać:** W dziale „Bezpieczeństwo”, przy „Klucz API”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Stary klucz nie wróci.

### Diagnostyka

<a id="b-diagnostics"></a>

#### Sprawdź działanie

Sprawdza, czy działa wszystko, czego potrzebuje Napisync: ffmpeg, Whisper, karta graficzna i foldery najwyżej trzech tytułów. Zacznij tutaj, gdy coś nie działa.

- **Kiedy go widać:** W dziale „Diagnostyka”.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Tak. Zagląda do folderów.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="ch-env"></a>

### Zmienne w pliku .env

Niektóre rzeczy muszą być znane, zanim Napisync wystartuje, więc nie ma ich na stronie „Ustawienia”. Są w pliku `.env` obok `docker-compose.yml` na serwerze.

Po zmianie uruchom w tym folderze `docker compose up -d`. `docker compose restart` nie wystarczy: uruchamia Napisync ze starymi wartościami. Wartość stąd ma pierwszeństwo przed tą z Ustawień.

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `NAPISYNC_DATA` | `/opt/napisync/data` | Wymagana. Folder na dane Napisync: bazę, oryginały zmienionych napisów, klipy. Uwzględnij go w swoich kopiach zapasowych. |
| `NAPISYNC_MEDIA` | `/mnt/media` | Wymagana. Folder z filmami i serialami na serwerze. Napisync widzi go jako `/data`. |
| `NAPISYNC_MEDIA_MODE` | `ro` | `ro`: Napisync może tylko czytać bibliotekę. `rw`: może też zapisywać, gdy dry run jest wyłączony. |
| `NAPISYNC_UID` | `1000` | Numer użytkownika, na którym działa Napisync. Musi on móc czytać bibliotekę, a do napraw także w niej pisać. |
| `NAPISYNC_GID` | `1000` | To samo dla grupy. |
| `TZ` | `Etc/UTC` | Strefa czasowa, na przykład `Europe/Warsaw`. Pierwszeństwo ma ta z Ustawień. |
| `NAPISYNC_BIND` | `0.0.0.0` | Adres serwera, pod którym odpowiada Napisync. `0.0.0.0` oznacza wszystkie, `127.0.0.1` tylko sam serwer, na przykład za reverse proxy. |
| `NAPISYNC_PORT` | `6465` | Liczba po dwukropku w adresie strony. Zmień ją, gdy używa jej już coś innego. |
| `NAPISYNC_CPUS` | `2` | Ilu rdzeni procesora Napisync może najwyżej używać. Więcej niż 2 prawie nie przyspiesza. Jeśli podasz więcej, niż ma komputer, Docker go nie uruchomi. |
| `NAPISYNC_MEMORY` | `3g` | Ile pamięci może najwyżej zająć. Minimum to 2 GB: przy mniejszej Whisper może się przerywać. |
| `NAPISYNC_THREADS` | `2` | Ilu wątków używa Whisper, dopóki „Wątki procesora” w Ustawieniach to 0. Nie więcej niż rdzeni. |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Adres Twojego reverse proxy, jeśli go masz. Tylko temu adresowi Napisync wierzy, kto odwiedza stronę. Nigdy nie wpisuj `*`. |
| `NAPISYNC_LOCAL_NAMES` | puste | To samo co [„Nazwy serwera”](#s-local_names) w Ustawieniach. Tutaj potrzebne tylko wtedy, gdy chcesz pod taką nazwą założyć konto. |
| `SONARR_URL` | puste | Adres Sonarra, zamiast pola w Ustawieniach. |
| `SONARR_API_KEY` | puste | Klucz Sonarra. |
| `RADARR_URL` | puste | Adres Radarra. |
| `RADARR_API_KEY` | puste | Klucz Radarra. |
| `BAZARR_URL` | puste | Adres Bazarra. |
| `BAZARR_API_KEY` | puste | Klucz Bazarra. |
| `JELLYFIN_URL` | puste | Adres Jellyfina. |
| `JELLYFIN_API_KEY` | puste | Klucz Jellyfina. |

[↑ Wróć do spisu treści](#contents)

<a id="ch-account"></a>

## 11. Konto, komunikaty i ostrzeżenia

<details>
<summary>W tym rozdziale</summary>

- Przyciski: [Zapisz i przejdź dalej](#b-setup), [Zaloguj](#b-login), [Wyloguj](#b-logout), [Menu](#b-menu), [Listy według stanu](#b-tab), [Usuń je z Napisync](#b-confirm-gone), [Odczytaj listę od nowa](#b-confirm-new), [Wróć do Napisync](#b-error-back)

</details>

Napisync ma jedno konto. Zakładasz je przy pierwszym uruchomieniu. Po 5 błędnych hasłach w ciągu 5 minut prosi o odczekanie. Logowanie w jednej przeglądarce działa 30 dni.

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
- **„nie może zapisać pliku obok filmu”**: biblioteka jest tylko do odczytu. Zobacz [Pozwolenie na zapis](#ch-writing).

### Przyciski

<a id="b-setup"></a>

#### Zapisz i przejdź dalej

Zakłada konto, loguje i otwiera pierwsze kroki.

- **Kiedy go widać:** Tylko raz, przy pierwszym uruchomieniu.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Konto możesz zmienić w Ustawieniach.

<a id="b-login"></a>

#### Zaloguj

Otwiera Napisync w tej przeglądarce.

- **Kiedy go widać:** Na stronie logowania.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** „Wyloguj”.

<a id="b-logout"></a>

#### Wyloguj

Wylogowuje, od razu we wszystkich przeglądarkach.

- **Kiedy go widać:** Na dole menu, gdy logujesz się formularzem.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Zaloguj się ponownie.

<a id="b-menu"></a>

#### Menu

Pokazuje lub chowa menu.

- **Kiedy go widać:** Na górze po lewej, a na telefonie także na dole po prawej.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Kliknij jeszcze raz.

<a id="b-tab"></a>

#### Listy według stanu

Przełącza między listami: „Rozjechane”, „Brak napisów”, „Do oceny”, „W trakcie podmiany”, „Naprawione”. Liczby mówią, ile napisów jest na każdej.

- **Kiedy go widać:** Na górze tych list.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

<a id="b-confirm-gone"></a>

#### Usuń je z Napisync

Potwierdza, że brakujących tytułów naprawdę nie ma już w Sonarrze lub Radarrze. Napisync zapomina je razem z wynikami.

- **Kiedy go widać:** W ostrzeżeniu „nie podaje”.
- **Zmienia pliki:** Nie. Pliki na dysku zostają.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Wyników nie da się przywrócić. Jeśli tytuły wrócą do Sonarra lub Radarra, trzeba je sprawdzić ponownie.

<a id="b-confirm-new"></a>

#### Odczytaj listę od nowa

Bierze nową listę z Sonarra lub Radarra. Napisync zapomina wyniki tytułów, których numery się zmieniły, i to, które z nich były monitorowane.

- **Kiedy go widać:** W ostrzeżeniu „ma inne tytuły pod numerami”.
- **Zmienia pliki:** Nie. Wcześniejsze zmiany nadal można cofnąć.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Wyników nie da się przywrócić. Najpierw upewnij się, że adres w Ustawieniach jest dobry.

<a id="b-error-back"></a>

#### Wróć do Napisync

Opuszcza stronę z błędem i otwiera listę seriali.

- **Kiedy go widać:** Gdy na stronie coś poszło nie tak.
- **Zmienia pliki:** Nie.
- **Budzi dyski:** Nie.
- **Jak cofnąć:** Nie ma czego cofać.

[↑ Wróć do spisu treści](#contents)

<a id="ch-final"></a>

## 12. Czego nie da się cofnąć

Prawie wszystko da się cofnąć w „Historii”. Tych rzeczy nie:

- **Usunięcie oryginału filmu** przez „Wygląda dobrze, usuń oryginał” albo „Usuń kopie filmów”.
- **Usunięcie wszystkich kopii** w Ustawieniach. Potem nie da się cofnąć żadnej wcześniejszej zmiany.
- **Wpis na czarnej liście Bazarra** po „Poszukaj w Bazarrze”. Napisync go nie zdejmie, ale możesz to zrobić w Bazarrze.
- **Profil językowy**, który Napisync nadał tytułowi w Bazarrze. Możesz go zmienić w Bazarrze.
- **Dzienne pobrania**, które już zużyto.
- **Powiadomienia**, które już wysłano.
- **Stare klucze, tokeny i hasła** po utworzeniu nowych. Trzeba utworzyć kolejne.
- **Wyniki tytułów** usuniętych przez „Usuń je z Napisync” albo „Odczytaj listę od nowa”. Pliki zostają i możesz je sprawdzić ponownie.

Kopie Napisync nie chronią przed awarią dysku. Rób własną kopię biblioteki i folderu z `NAPISYNC_DATA`.

[↑ Wróć do spisu treści](#contents)
