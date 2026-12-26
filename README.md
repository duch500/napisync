<p align="center"><img src="app/static/logo.svg" width="110" alt="Napisync logo"></p>

# Napisync

**English** | [Polski](README.pl.md)

**[Manual: what every button does](docs/MANUAL.md)** | [Installation](docs/INSTALL.md) | [What's new](CHANGELOG.md)

Napisync checks whether the subtitles in your Sonarr and Radarr library are in sync with the audio. It shows what is off, fixes the timing when you click, and gives you short clips to judge when it isn't sure. It is a web app that you run yourself, in one Docker container.

> [!CAUTION]
> **Unaudited, your risk.** Code, tests and docs were written mostly by AI, the rest by the author, and tried on one home server. Before 1.0 the project audited itself, also with the help of AI; nobody from outside has audited it. Napisync changes files in your library: a mistake could damage subtitles, and “Cut CC” rewrites the video. Keep a backup of your own, and keep Napisync off the open internet. Read what you run. No warranty. More in [SECURITY.md](SECURITY.md).

> **Start with dry run.** It is on by default: Napisync only checks and reports until you switch it off.

| Library | One movie |
|---|---|
| ![List of movies with the state of their subtitles in each language](docs/img/library.png) | ![Page of a movie with results for its subtitles and the buttons Check and Fix](docs/img/item.png) |

The screenshots show a made-up library. More: [reviewing by ear](docs/img/review.png), [first steps](docs/img/first-steps.png), [on a phone](docs/img/phone.png).

## What it does

- Checks each subtitle language separately. Reads SRT, ASS, SSA and VTT files next to the video, and text subtitles inside it.
- Corrects subtitles that are early or late by a constant time, drift because of a wrong frame rate, or were made for a different cut.
- For uncertain results, makes five 10-second clips. You watch them, shift the subtitles if needed, and decide.
- If you connect Bazarr, can look for other subtitles or ask Bazarr for a translation.
- Finds closed captions (CC) hidden in the video stream. Some players show them on top of your subtitles.

Napisync doesn't create subtitles from speech, and it doesn't read picture subtitles (PGS, VobSub). For those it can only check the timing.

## What it never does on its own

- **It never changes a video by itself.** The only function that changes a video is “Cut CC”, and it runs only when you click it.
- **With the default settings, it changes no subtitles without a click.** “Fix timing without asking” and “Look for better subtitles in Bazarr” are switched off until you turn them on.
- **It never deletes subtitles in other languages.**
- **It never writes without a copy.** Before each change the original subtitles are saved outside the library, and you can undo the change in History. After “Cut CC” the original video stays next to the new one until you delete it.

Some things can't be undone: deleting the copies, an entry on Bazarr's blacklist, and a notification that has been sent.

## How it measures

Napisync listens to a few spots spread over the video, five by default. When the audio and the subtitles are in the same language, the Whisper speech recognition model writes down what is said, and Napisync compares the words and their times. When the languages differ, it compares the rhythm of speech with the moments when subtitles are on screen. The differences show whether the subtitles fit, are shifted, drift, or belong to another version. If the audio isn't enough, Napisync can compare them with subtitles in another language that are in sync; what is still uncertain goes to “Needs review”.

A few spots are a sample. When only a small part of a video is off, for example one scene or the first few minutes, they can miss it. With subtitles in a second language that are in sync, Napisync also compares all the lines from beginning to end, and such a part goes to “Needs review”.

Whisper runs on your own computer. The model `small` is already in the image.

## What has been tested

| | State |
|---|---|
| Polish and English subtitles | Tested by the author on a real library |
| Other subtitle languages | Only on made-up texts. [Reports are needed](https://github.com/duch500/napisync/issues/new?template=language.yml) |
| Sonarr 4, Radarr, Bazarr 1.6.2, Jellyfin 12 | Tested |
| Plex | Not tested by the author |
| Cutting CC out of the video (H.264 in MKV only) | Not yet tried on a real film |
| Image for linux/amd64 | Ready to download |
| ARM (Raspberry Pi and others) | No image |
| NVIDIA graphics card (`Dockerfile.cuda`) | Not tested, no ready image |

The pages are in English and Polish.

## Requirements

- Linux on a 64-bit Intel or AMD processor, with Docker and Docker Compose v2
- Sonarr 4 or Radarr

| | Minimum | Recommended |
|---|---|---|
| Processor | 1 core, checking takes about twice as long | 2 cores |
| Memory | 2 GB | 3 GB |
| Disk | 6 GB: 4 GB for the image, 2 GB for data | 10 GB, because copies of changed subtitles add up |

The recommended numbers of cores and memory are the default limits of the container; you can change them in `.env`. On a computer with 1 core you have to: set `NAPISYNC_CPUS=1` and `NAPISYNC_THREADS=1`, or Docker refuses to start the container. More than 2 cores make it hardly any faster. No graphics card is needed. Checking a file takes a few minutes.

## Quick start

You need two files. Run this as root, or put `sudo` before the commands:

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

- `mkdir -p` also creates missing parent folders
- `curl -f` stops on an error instead of saving an error page, `-L` follows redirects, `-O` keeps the file's name and `-o` sets another one
- `chown 1000:1000` gives the folder to the user the container runs as
- `chmod 700` lets only that user into the folder
- `chmod 600` lets only the owner read the file

In `.env` set:

- `NAPISYNC_DATA`: the folder for Napisync's data, here `/opt/napisync/data`
- `NAPISYNC_MEDIA`: the folder with your library on this computer. Napisync sees it as `/data`, read-only for now
- `NAPISYNC_UID` and `NAPISYNC_GID`: the user and group that can read your library. If you change them, use the same numbers in `chown`

Then start it (`-d` means in the background):

```bash
docker compose up -d
```

1. Open `http://192.168.1.10:6465`, with your server's address, and create an account.
2. “First steps” opens. Enter the address and API key of Sonarr or Radarr, check the folders, and choose the languages and working hours. If a folder isn't found, see [Paths](docs/INSTALL.md#paths).
3. Choose one movie or series, open it and press “Check”. The result appears on the same page.

What you click runs right away. Work in the background runs only from 10:00 to 19:00, unless you choose other hours.

The [installation guide](docs/INSTALL.md) covers writing to the library, webhooks, a reverse proxy, Bazarr, Jellyfin, updates and [common problems](docs/INSTALL.md#common-problems).

## Manual: every button and function

The **[manual](docs/MANUAL.md)** says about every button what it does, when it shows, whether it changes files, whether it wakes the disks and how to undo it, and about every setting what it changes and which value to choose. The same text is in the program, under “Help”, with a search box.

| I want to know | Chapter |
|---|---|
| where to begin, and what dry run is | [Where to begin](docs/MANUAL.md#ch-start) |
| what “Out of sync” or “Needs review” means | [What the states mean](docs/MANUAL.md#ch-states) |
| what the buttons of the library do | [The list of series and movies](docs/MANUAL.md#ch-library) |
| what “Check”, “Fix” and “More” do | [The page of a title](docs/MANUAL.md#ch-title) |
| how to judge and shift subtitles by ear | [Reviewing with clips](docs/MANUAL.md#ch-review) |
| how to undo a change | [History and undoing](docs/MANUAL.md#ch-history) |
| why something waits | [Tasks](docs/MANUAL.md#ch-tasks) |
| how to get other subtitles or a translation | [Bazarr](docs/MANUAL.md#ch-bazarr) |
| what to do about CC in the picture | [CC in the picture](docs/MANUAL.md#ch-cc) |
| what a setting changes | [Settings, section by section](docs/MANUAL.md#ch-settings) |

## Help and reports

[Issues](https://github.com/duch500/napisync/issues) are welcome, in English or Polish. Logs and subtitle samples may contain private data: remove keys, tokens, addresses, names and file paths you don't want to show. Don't upload copyrighted video. A few subtitle lines are usually enough.

Report security problems privately, as described in [SECURITY.md](SECURITY.md). If you want to change the code, read [CONTRIBUTING.md](CONTRIBUTING.md). Changes in each version are in [CHANGELOG.md](CHANGELOG.md).

## Support the project

Napisync is free, has no paid features and will never ask you for money while you use it. If it saved you an evening of fixing subtitles by hand, you can say thanks with a donation through [GitHub Sponsors](https://github.com/sponsors/duch500), once or monthly. It goes to the author of Napisync, not to the author of Subarr, and buys no support or priority.

A good bug report or a corrected translation helps just as much.

## Authors and licence

Napisync is a modified version of [Subarr](https://github.com/Jetring1992/Subarr) 0.18.1 by [Jetring1992](https://github.com/Jetring1992). It has been modified since December 2026 by [duch500](https://github.com/duch500); the full list of changes is in the git history. The project is not affiliated with or endorsed by the author of Subarr.

Licence: [GPL-3.0](LICENSE), the same as the original. There is no warranty.

The image also contains programs and libraries by others, under their own licences: ffmpeg from Debian (GPL), the Whisper model `small` in the version for faster-whisper (MIT), and the Python libraries listed in `requirements.txt` (MIT, BSD, Apache 2.0, MPL 2.0, PSF). Details: [THIRD-PARTY.md](THIRD-PARTY.md).
