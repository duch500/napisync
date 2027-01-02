<p align="center"><img src="app/static/logo.svg" width="96" alt="Napisync logo"></p>

<h1 align="center">Napisync</h1>

<p align="center"><b>English</b> | <a href="README.pl.md">Polski</a></p>

<p align="center"><a href="#quick-start">Quick start</a> · <a href="docs/INSTALL.md">Installation</a> · <a href="docs/MANUAL.md">Manual</a> · <a href="CHANGELOG.md">What's new</a></p>

Subtitles that come two seconds late, or drift further off with every scene, spoil a film. Napisync finds them in your Sonarr and Radarr library and corrects the timing, so that each line appears when it is spoken.

It is a web app that you run yourself, in one Docker container. The speech recognition runs on your own computer, and no graphics card is needed.

**Bug reports, ideas and fixes are very welcome**: [here is how](#bugs-ideas-and-fixes-are-welcome).

![The same scene twice. On the left the subtitles come 2.4 seconds late, so each line appears while somebody else is talking. On the right, after the correction, each line appears with the person who says it.](docs/img/before-after.gif)

<sub>A drawing, not a film. The bars below the picture show when somebody speaks and when a line is on the screen.</sub>

> [!TIP]
> **It starts by only looking.** “Dry run” is on by default: Napisync checks and reports, and changes no file until you switch it off.

> [!CAUTION]
> **Unaudited, your risk.** Most of the code, tests and docs were written by AI, under the author's direction. The author decided what it does, approved each stage, and tested it on a real library of about 800 videos. Before 1.0 the project audited itself, also with the help of AI; nobody from outside has audited it. Napisync changes files in your library: a mistake could damage subtitles, and “Cut CC” rewrites the video. Keep a backup of your own, and keep Napisync off the open internet. Read what you run. No warranty. More in [SECURITY.md](SECURITY.md).

## What it does for you

- **Finds what is off.** It checks every subtitle language on its own and shows the result for each film and episode.
- **Corrects the timing.** Late or early by the same time, drifting because of a wrong frame rate, made for another cut of the film, or several of these at once.
- **Asks when it isn't sure.** You watch a few 10-second clips, shift the subtitles if needed, and decide.
- **Looks after new files.** Titles you choose to monitor are checked during the hours you allow, so that the disks can sleep at night.
- **Works with Bazarr, if you use it.** Bazarr is a program that downloads subtitles. Napisync can ask it for others or for a translation, and measures what comes.
- **Guards good subtitles.** It tells you when another program has swapped them, and brings them back with one click.
- **Finds hidden captions (CC)** in the picture data, which some players show on top of your subtitles.

It reads SRT, ASS, SSA and VTT files next to the video, and text subtitles inside it. It doesn't create subtitles from speech, and it can't read picture subtitles (PGS, VobSub): for those it only checks the timing.

## See it at work

Open a title, press “Check”, then “Fix”, and compare before and after:

![Recording of the program: a film is opened, “Check” finds Polish subtitles that are 2.2 seconds late, “Fix” corrects them, and the page “Before and after” shows the difference](docs/img/check-and-fix.gif)

<sub>The real program with a made-up library. The waiting is shortened: checking a real file takes a few minutes.</sub>

| Library | One film |
|---|---|
| ![List of films with the state of their subtitles in each language](docs/img/library.png) | ![Page of a film with the result for each language and the measured spots](docs/img/item.png) |
| **Reviewing with short clips** | **First steps** |
| ![Review page: a clip with subtitles in two languages, bars for speech and lines, and buttons to decide](docs/img/review.png) | ![First steps: the addresses and keys of Sonarr and Radarr](docs/img/first-steps.png) |

<details>
<summary>More: accepting small differences, and Napisync on a phone</summary>

A slider says how far off subtitles may be for you, and one button accepts all those that fit. The files don't change.

![Recording of the program: a slider is moved to 0.7 seconds, five episodes fit, and one click accepts them](docs/img/small-differences.gif)

<img src="docs/img/phone.png" width="300" alt="The list of films on a phone">

</details>

## How it works

![Diagram: Sonarr and Radarr say what is in the library. A quick check listens to 5 short spots. In doubt, Napisync listens to the whole film once and compares every line. The result: in sync, out of sync, can't be fixed, or needs review.](docs/img/how-it-works.svg)

1. **Quick check.** Napisync listens to five short spots of the film. Whisper, a speech recognition model, writes down the words, and Napisync compares when they are said with when the lines appear.
2. **The whole film, only in doubt.** For titles you monitor, it listens to all of the film once and compares every line. This finds any number of cuts, a wrong speed and another cut at the same time, and lines that are each off by their own amount.
3. **You decide what happens.** By default you press “Fix”. If you like the results, you can let Napisync work by itself.

<details>
<summary>More about measuring</summary>

- When the subtitles are in another language than the film, Napisync compares the rhythm of speech with the moments when lines are on the screen. If subtitles in a second language are in sync, it compares the two line by line.
- “In sync” means at most 0.3 seconds late and at most 0.7 seconds early. You can change both.
- A few spots are a sample. When only one scene is off, the quick check can miss it.
- A correction is confirmed before it is saved: at other spots of the film or, after listening to the whole film, on lines that weren't used to work it out.
- What was heard in a whole film is kept, so other subtitles for the same film can be compared without reading it again.
- Anime isn't listened to as a whole.
- Everything runs on your computer. The two Whisper models it needs, `small` and `base`, are already in the image, and so is TinyASR (below: [Whisper or TinyASR](#whisper-or-tinyasr)).

</details>

**How well does it do?** On the author's own library of about 800 videos, “Needs review” went from 137 to 4 in the two days after version 1.2 started listening to whole films. 216 subtitle files there are now corrected. That is one library, not a promise.

### Whisper or TinyASR

One of two speech recognizers listens. You choose it in Settings > Whisper > **Engine for checking**. Whisper is the default. Changing the engine doesn't make Napisync check the library again.

| | Whisper (`small`) | TinyASR |
|---|---|---|
| 5 spots of an episode, i5-6500 on 2 cores | 69 s | 19 s |
| Memory while listening | about 1 GB | about 125 MB |
| Lines in their place after hearing the whole film, 18 films and episodes with known good subtitles | 79% | 92% |
| Languages | almost 100 | English, Spanish, Italian, Portuguese, Polish, Czech, Slovak |
| NVIDIA graphics card | yes | no, the processor only |
| Writing and translating subtitles | yes | no, Whisper always does it |

Both turned down subtitles for another film equally well (0 of 100 accepted). TinyASR comes from Telegram, under the Apache 2.0 licence.

**What does "Model for checking" do then?**

- With **Whisper** as the engine, it is the size of Whisper that listens. `small` is a good compromise. `base` is faster but hears fewer words. Bigger models are downloaded on first use and are several times slower on a processor.
- With **TinyASR** as the engine, this model listens only to what TinyASR can't: films in other languages, Japanese for example. When a whole film is heard, a part where TinyASR caught too few words is listened to again, always by Whisper `small`.

On a processor we recommend TinyASR, with a graphics card Whisper. The image for NVIDIA cards has no TinyASR.

## Autopilot, if you want it

All of these are **off** until you switch them on in Settings:

| Setting | What it does without a click |
|---|---|
| “Fix timing without asking” | Corrects the simple cases: the same shift everywhere, or a known wrong frame rate |
| “Settle doubtful ones without asking” | Saves the correction found by listening to the whole film, if it passes the test. What is left goes to “Needs review” |
| “Look for better subtitles in Bazarr” | Asks Bazarr for others when the subtitles belong to another film or episode, and keeps them only if they fit |

They work only for titles you monitor, and only with dry run off. Fix a few files by hand first.

## What it never does by itself

- **It never changes a video.** Only “Cut CC” does that, and only when you click it. The original stays next to the new video until you delete it.
- **With the default settings, it changes no subtitles without a click.**
- **It never deletes subtitles in other languages.**
- **It never writes without a copy.** Before each change the original subtitles are saved outside the library, and you can undo the change in History.

A few things can't be undone: deleting the copies, an entry on Bazarr's blacklist, and a notification that has been sent.

## Quick start

**You need:** Linux on a 64-bit Intel or AMD processor, Docker with Compose v2, and Sonarr 4 or Radarr.

| | Minimum | Recommended |
|---|---|---|
| Processor | 1 core, checking takes about twice as long | 2 cores |
| Memory | 2 GB | 3 GB |
| Disk | 6 GB: 4 GB for the image, 2 GB for data | 10 GB, because copies of changed subtitles add up |

**1. Get the two files.** Run this as root, or put `sudo` before the commands:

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
<summary>What these commands do</summary>

- `mkdir -p` creates the folder, with missing parent folders
- `curl -f` stops on an error instead of saving an error page, `-L` follows redirects, `-O` keeps the file's name and `-o` sets another one
- `chown 1000:1000` gives the folder to the user the container runs as
- `chmod 700` lets only that user into the folder
- `chmod 600` lets only the owner read the file
- `nano` opens the file in a simple editor: Ctrl+O saves, Ctrl+X closes

</details>

**2. Fill in `.env`.** Two lines matter most:

| Variable | What to enter |
|---|---|
| `NAPISYNC_MEDIA` | The folder with your films and series on this computer. Napisync sees it as `/data`, read-only for now |
| `NAPISYNC_UID`, `NAPISYNC_GID` | The user and group that can read your library, usually 1000. If you change them, use the same numbers in `chown` |

On a computer with 1 core also set `NAPISYNC_CPUS=1` and `NAPISYNC_THREADS=1`, or Docker refuses to start the container.

**3. Start it** (`-d` means in the background):

```bash
docker compose up -d
```

**4. Open it.** Go to `http://192.168.1.10:6465`, with your server's address, and create an account. “First steps” asks for the address and API key of Sonarr or Radarr, the folders, the languages and the working hours. If a folder isn't found, see [Paths](docs/INSTALL.md#paths).

**5. Check one film you know well.** Open it and press “Check”. The result appears on the same page.

What you click runs right away. Work in the background runs only from 10:00 to 19:00, unless you choose other hours. When you trust the results, the [installation guide](docs/INSTALL.md#5-writing-to-the-library) shows how to let Napisync save corrections.

> [!NOTE]
> **Updating from 1.1?** Your library doesn't have to be scanned again: good results stay. See [Updating](docs/INSTALL.md#9-updating-and-going-back).

## What has been tested

| | State |
|---|---|
| Polish and English subtitles | Tested by the author on a real library |
| Other subtitle languages | Only on made-up texts. [Reports are needed](https://github.com/duch500/napisync/issues/new?template=language.yml) |
| Sonarr 4, Radarr, Bazarr 1.6.2, Jellyfin 12 | Tested |
| Plex | Not tested by the author |
| Cutting CC out of the video (H.264 in MKV only) | Tried by the author on one real episode, which plays and seeks well |
| Image for linux/amd64 | Ready to download |
| ARM (Raspberry Pi and others) | No image |
| NVIDIA graphics card (`Dockerfile.cuda`) | Not tested, no ready image |

The pages are in English and Polish.

## Documentation

| I want to | Read |
|---|---|
| install, update, connect Bazarr or Jellyfin, use a reverse proxy | [Installation guide](docs/INSTALL.md) |
| solve a problem | [Common problems](docs/INSTALL.md#common-problems) |
| know what a button does, whether it changes files and how to undo it | [Manual](docs/MANUAL.md), also in the program under “Help” |
| understand “Out of sync” or “Needs review” | [What the states mean](docs/MANUAL.md#ch-states) |
| judge and shift subtitles by ear | [Reviewing with clips](docs/MANUAL.md#ch-review) |
| undo a change | [History and undoing](docs/MANUAL.md#ch-history) |
| get other subtitles or a translation | [Bazarr](docs/MANUAL.md#ch-bazarr) |
| get rid of CC in the picture | [CC in the picture](docs/MANUAL.md#ch-cc) |
| choose the right value for a setting | [Settings, section by section](docs/MANUAL.md#ch-settings) |
| see what changed | [CHANGELOG.md](CHANGELOG.md) |

## Bugs, ideas and fixes are welcome

You don't have to be a programmer to help. English and Polish are both fine.

| You have | Where to go |
|---|---|
| a bug, or subtitles that Napisync judged wrongly | [Report it](https://github.com/duch500/napisync/issues/new/choose) |
| an idea, or something that is unclear or takes too many clicks | [Tell it in Discussions](https://github.com/duch500/napisync/discussions) |
| results for a language other than Polish and English | [Language report](https://github.com/duch500/napisync/issues/new?template=language.yml) |
| a fix in the code, the docs or a translation | [Open a pull request](https://github.com/duch500/napisync/pulls); [CONTRIBUTING.md](CONTRIBUTING.md) says how |

Before you paste logs or subtitles, remove keys, tokens, addresses, names and file paths you don't want to show. Don't upload copyrighted video. A few subtitle lines are usually enough.

Report security problems privately, as described in [SECURITY.md](SECURITY.md).

## Support the project

Napisync is free, has no paid features and will never ask you for money while you use it. If it saved you an evening of fixing subtitles by hand, you can say thanks through [GitHub Sponsors](https://github.com/sponsors/duch500), once or monthly. The money goes to the author of Napisync, not to the author of Subarr, and buys no support or priority.

A good bug report or a corrected translation helps just as much.

## Authors and licence

Napisync is a modified version of [Subarr](https://github.com/Jetring1992/Subarr) 0.18.1 by [Jetring1992](https://github.com/Jetring1992). It has been modified since December 2026 by [duch500](https://github.com/duch500); the full list of changes is in the git history. The project is not affiliated with or endorsed by the author of Subarr.

Licence: [GPL-3.0](LICENSE), the same as the original. There is no warranty.

The image also contains programs and libraries by others, under their own licences: ffmpeg from Debian (GPL), the Whisper models `small` and `base` in the version for faster-whisper (MIT), TinyASR with its models (Apache 2.0), and the Python libraries listed in `requirements.txt` (MIT, BSD, Apache 2.0, MPL 2.0, PSF). Details: [THIRD-PARTY.md](THIRD-PARTY.md).
