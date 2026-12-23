<p align="center"><img src="app/static/logo.svg" width="110" alt="Logo Napisync"></p>

# Napisync

Napisync sprawdza, czy napisy w bibliotece Sonarra i Radarra pasują do dźwięku. Mierzy przesunięcie w kilku miejscach filmu, naprawia pewne przypadki, a niepewne zostawia do oceny człowiekowi. Powstaje z myślą o polskich napisach.

> **Wersja w budowie.** Domyślnie działa tryb próbny (dry run): Napisync tylko sprawdza i raportuje. Do czasu wersji stałej montuj bibliotekę tylko do odczytu.

*English: Napisync is a fork of [Subarr](https://github.com/Jetring1992/Subarr) focused on Polish subtitles. It checks subtitle timing against the original audio and starts in report-only mode. Documentation is in Polish.*

## Co różni Napisync od Subarra

- Polskie kodowania (Windows-1250, ISO-8859-2) są rozpoznawane, a przy wątpliwościach plik nie jest zapisywany.
- Odniesieniem jest oryginalna ścieżka dźwiękowa, a nie lektor ani dubbing.
- Automatyczna naprawa obejmuje tylko stałe przesunięcie i znane pary fps, przy co najmniej 4 zgodnych punktach.
- Dry run blokuje zapis w jednym miejscu, także dla zadań, które już czekały w kolejce.
- Przed każdą zmianą powstaje kopia oryginału poza biblioteką. Każdą zmianę napisów można cofnąć, bajt w bajt.
- Praca w tle odbywa się tylko w wybranych godzinach, żeby nie budzić dysków.
- Plik wideo zmienia się tylko w jednym przypadku: gdy klikniesz „Wytnij CC”. Oryginał zostaje obok filmu, dopóki go nie usuniesz. Usuwanie ścieżek i generowanie napisów Whisperem są wyłączone.

## Instalacja

Potrzebne są Docker z Compose oraz Sonarr lub Radarr. Kroki opisuje [docs/INSTALACJA.md](docs/INSTALACJA.md).

## Testy

```bash
pip install -r requirements.txt
tools/run_tests.sh
```

Wymagany jest Linux z `ffmpeg` i `espeak-ng`. Whisper jest w testach symulowany, więc model nie jest pobierany.

## Autorzy i licencja

Napisync jest zmodyfikowaną wersją programu [Subarr](https://github.com/Jetring1992/Subarr) 0.18.1, którego autorem jest [Jetring1992](https://github.com/Jetring1992). Zmiany od grudnia 2026 r. wprowadza [duch500](https://github.com/duch500), pełna lista jest w historii git. Projekt nie jest powiązany z autorem Subarra ani przez niego wspierany.

Całość jest udostępniana na licencji [GPL-3.0](LICENSE), tak jak oryginał, bez żadnej gwarancji.
