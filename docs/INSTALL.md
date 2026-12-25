# Installing Napisync

**English** | [Polski](INSTALACJA.md)

[Back to the README](../README.md)

- [1. Files and settings](#1-files-and-settings)
- [2. Start](#2-start)
- [3. First steps and the first file](#3-first-steps-and-the-first-file)
- [4. Working hours](#4-working-hours)
- [5. Writing to the library](#5-writing-to-the-library)
- [6. Webhooks](#6-webhooks)
- [7. Reverse proxy](#7-reverse-proxy)
- [8. Bazarr, Jellyfin, Plex and the weekly report](#8-bazarr-jellyfin-plex-and-the-weekly-report)
- [9. Updating and going back](#9-updating-and-going-back)
- [10. Copies of the database](#10-copies-of-the-database)
- [11. Building it yourself](#11-building-it-yourself)
- [Common problems](#common-problems)

You need Linux on a 64-bit Intel or AMD processor, Docker with Compose v2, Sonarr 4 or Radarr, and about 6 GB of disk space (an estimate: 4 GB for the image, 2 GB for data; 10 GB leaves room for copies). By default the container uses at most 2 processor cores and 3 GB of memory. The minimum is 1 core, with checking about twice as slow, and 2 GB of memory. With 1 core set `NAPISYNC_CPUS=1` and `NAPISYNC_THREADS=1` in `.env`.

Run the commands as root, or put `sudo` before them. The address `192.168.1.10` stands for your server.

## 1. Files and settings

Napisync needs only `docker-compose.yml` and `.env`:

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
- `chmod 700` lets only that user into the folder, because the database holds API keys. Napisync also sets this at every start
- `chmod 600` lets only the owner read the file: it may hold API keys

| Variable | Meaning |
|---|---|
| `NAPISYNC_DATA` | Required. Folder for the database, copies of subtitles and clips. Here `/opt/napisync/data` |
| `NAPISYNC_MEDIA` | Required. Folder with the library on this computer. In the container it is `/data` |
| `NAPISYNC_MEDIA_MODE` | `ro`: read-only, the default. `rw`: Napisync may write |
| `NAPISYNC_UID`, `NAPISYNC_GID` | User and group the container runs as, 1000 by default. They must be able to read the library |
| `TZ` | Time zone, for example `Europe/London`. You can also choose it in the first steps |
| `NAPISYNC_BIND`, `NAPISYNC_PORT` | Address and port on the server. By default all addresses and 6465 |
| `NAPISYNC_LOCAL_NAMES` | Your own names Napisync is opened under, separated by commas. Needed only to create the account under such a name, or to use Napisync there without a login |
| `NAPISYNC_CPUS`, `NAPISYNC_MEMORY`, `NAPISYNC_THREADS` | Limits: cores, memory and threads. Don't set more threads than cores |

Check who owns your library with `ls -ln /path/to/library` (`-n` shows numbers instead of names). The third and fourth columns are the user and the group. If you change `NAPISYNC_UID` or `NAPISYNC_GID`, use the same numbers in `chown`.

You can enter the addresses and API keys of Sonarr, Radarr, Bazarr and Jellyfin in the browser. A value in `.env` comes first, and then you can't change it in the browser.

### Paths

Napisync gets file paths from Sonarr and Radarr. It is easiest when all of them see the library under the same path.

| Library on the server | In Sonarr and Radarr | `NAPISYNC_MEDIA` | What to do |
|---|---|---|---|
| `/mnt/media`, with `movies` and `tv` inside | `/data/movies`, `/data/tv` | `/mnt/media` | Nothing, the paths match |
| `/mnt/media`, with `movies` and `tv` inside | `/movies`, `/tv` | `/mnt/media` | Enter `/movies=/data/movies` and `/tv=/data/tv` |

Enter such pairs in the “Folders” step of the first steps, or later in Settings → Connections → Paths, one per line: path in Sonarr or Radarr, `=`, path in Napisync. If there is a folder of the same name elsewhere, the first steps tell you what to enter. During a library scan Napisync also tries to find missing folders itself.

If movies and series are in folders with no common parent, add a second line under `volumes:` in `docker-compose.yml`, for example `- "/mnt/disk2/tv:/tv:ro"`.

## 2. Start

```bash
docker compose config -q
docker compose up -d
docker compose ps
```

- `config -q` checks the settings and prints only errors. Without `-q` it prints the whole configuration, with the keys
- `up -d` downloads the image and starts the container in the background
- `ps` shows the state. After about a minute it should say `healthy`

## 3. First steps and the first file

1. Open `http://192.168.1.10:6465`. You can choose English or Polish below the form. Create an account: the password needs at least 8 characters. For this step use the IP address or a local name of the server. Under another name, such as `napisync.example.com`, Napisync asks for `NAPISYNC_LOCAL_NAMES` in `.env` first.
2. “First steps” opens:
   - **Sonarr and Radarr:** address and API key. One of the programs is enough. You find the key in Sonarr or Radarr, in Settings → General. Use the server's address, not `localhost`: inside the container that means Napisync itself.
   - **Folders:** Napisync checks whether it can see the main folders. “Found, read-only” is right at the start.
   - **Languages:** the subtitles you want checked, and the audio that needs no subtitles.
   - **Working hours:** when Napisync may work in the background, and the time zone.
3. Choose a movie or series, open it and press “Check”. It takes a few minutes. What is running now is shown at the top of the page and in “Tasks”.

The result is, for example, “In sync”, “Out of sync” or “Needs review”. “Measurement details” shows the measured spots. For “Needs review” press “Review”: Napisync makes short clips and you decide.

A new installation monitors nothing. Press “Monitor” on the titles that Napisync should look after: it checks their files, and new ones, during working hours. You can open the first steps again at `/welcome`.

## 4. Working hours

Scans and checks in the background run from 10:00 to 19:00 by default, so as not to wake the disks at night. You change this in Settings → Schedule. An empty field means all day.

Outside these hours the buttons on the page of a movie, series or file still work. “Sync” updates the list of titles right away, but the files are looked through during working hours.

When the library folder disappears, is empty or doesn't answer within 10 seconds, jobs wait and the results stay.

## 5. Writing to the library

At first the library is read-only and dry run is on. Look at the results before you change this. Writing needs both steps:

1. In `.env` set `NAPISYNC_MEDIA_MODE=rw`, then run `docker compose up -d`. The user from `NAPISYNC_UID` needs permission to write to the library.
2. In Settings → Fixing switch off “Dry run” and save.

Switching dry run off doesn't change any file by itself. If you pressed “Fix” before, the fixes wait in History under “To apply”, and you approve them there.

What Napisync writes:

- A subtitle file next to the video is corrected in place, under the same name.
- Subtitles inside the video stay as they are. The corrected ones become a new file, for example `Movie.Corrected by Napisync.en.srt`.
- The original goes to `originals` in `NAPISYNC_DATA` and stays there until you delete it in Settings → Backups. In History you can press “Undo”. Undoing also works in dry run, but needs a writable library.
- Files that Bazarr brought and Napisync rejected stay in `rejected` in `NAPISYNC_DATA` for 30 days (at most 200 MB, the oldest go first), in case one of them was yours.

“Fix timing without asking” is a separate switch, off by default. Turn it on only after you have seen that the results are right for your files. It corrects only a constant shift of up to 30 seconds and known frame rate mistakes, measured in at least 4 spots.

**Cut CC** changes the video, so it works only after a click and with dry run off. It needs as much free space as the video takes, plus 2 GB. The original stays in the hidden folder `.subarr-backup` next to the video until you press “Looks good, delete the original”. It hasn't been tried on a real film yet: start with a file you can replace.

## 6. Webhooks

With a webhook, new files join the queue without waiting for a scan. They are still checked during working hours, and only for monitored titles.

1. In Napisync open Settings → Connections → Webhooks and press “Create a token”. Copy it right away: it is shown only once.
2. In Sonarr or Radarr open Settings → Connect → **+** → Webhook and switch on **Show Advanced**.
3. URL: `http://192.168.1.10:6465/api/webhook/sonarr`, or `/api/webhook/radarr` for Radarr. Method: POST.
4. Under Headers add `X-Webhook-Token` with the copied token.
5. Tick **On File Import** and **On File Upgrade**, press **Test** and save.

A successful test appears in Napisync under “Activity”.

## 7. Reverse proxy

Napisync needs an address of its own, for example `napisync.example.com`. It doesn't work in a subfolder such as `example.com/napisync`. An example for nginx:

```nginx
location / {
    proxy_pass http://192.168.1.10:6465;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

`X-Forwarded-For $remote_addr` replaces what the client sent, so nobody can pretend to have another address. `X-Forwarded-Proto` tells Napisync that the connection uses HTTPS.

In `.env` set `FORWARDED_ALLOW_IPS` to the proxy's address, never to `*`, and run `docker compose up -d`. If the proxy runs on the same server or in Docker, Napisync may see an address of a Docker network. To find it, open a page through the proxy and look at the addresses at the start of the lines in `docker compose logs --tail 20 napisync` (`--tail 20` shows the last 20 lines).

Traffic through a proxy always needs a login, also with the setting “Outside the local network”. That setting works only under an IP address, a local name (`nas`, `nas.lan`, `nas.local`) and the names from Settings → Security → “Names of the server”. The exception is the login method “External (reverse proxy)”, which switches off Napisync's own login. With “Outside the local network” the proxy has to send `X-Forwarded-For`, as above: without it, visitors from outside look like local ones. On the local network the way of logging in, the server's names and the API key can then be changed only with the password. Don't put Napisync on the open internet, even behind a proxy. More in [SECURITY.md](../SECURITY.md).

## 8. Bazarr, Jellyfin, Plex and the weekly report

All of this is optional and is set up in Settings.

- **Bazarr:** address and API key (in Bazarr: Settings → General → Security). “Other subtitles” shows a list from Bazarr to choose from. “Translate from English” works when the English subtitles are in sync. You choose the translator in Bazarr. Napisync downloads and translates subtitles only when dry run is off. When you use “Look in Bazarr”, bad subtitles that Bazarr downloaded go on its blacklist.
- **Jellyfin:** new subtitles show up after about a minute. “Test” also checks whether Jellyfin knows the files under the same paths. If not, enter the paths in Settings → Connections → Paths.
- **Plex:** address and token. The author hasn't tested it.
- **Weekly report:** enter an [Apprise](https://github.com/caronc/apprise) address in Settings → Notifications, for example `discord://id/token` with the two parts from a Discord webhook address. The report comes on Saturday at 19:00.

## 9. Updating and going back

Read the [list of changes](../CHANGELOG.md) first. Stop the container and copy the data:

```bash
cd /opt/napisync
docker compose stop
cp -a data data-before-update
cp -a docker-compose.yml docker-compose.yml.old
```

`cp -a` copies whole folders and keeps the owners and permissions. The data also holds the originals of changed subtitles. If a copy from an earlier update is still there, delete it or choose another name first.

Download the new `docker-compose.yml` with the `curl -fLO` command from [step 1](#1-files-and-settings), or change the version in its `image:` line. If you edited the file, for example to add a folder, repeat your changes. Your `.env` stays; the list of changes mentions new variables. Then:

```bash
docker compose pull
docker compose up -d
```

`pull` downloads the image. The database is updated at the first start, and Napisync makes another copy of it before changing its structure.

**Going back:** stop the container, bring back the old `docker-compose.yml` and the copy of the data, and start it:

```bash
docker compose down
mv docker-compose.yml.old docker-compose.yml
mv data data-newer
mv data-before-update data
docker compose up -d
```

`down` stops and removes the container, but not the data. An older version refuses to start with a database whose structure is newer, so bring back the copy too. If you changed subtitles after the update, keep `data-newer`: the originals from that time are there.

## 10. Copies of the database

Once a day Napisync saves a checked copy of its database in `backups` in `NAPISYNC_DATA`, as `subarr-YYYYMMDD.db`. It keeps the last 7. They are on the same disk as the data and don't contain the subtitle originals, so include the whole `NAPISYNC_DATA` folder in your own backups.

To bring one back, put its date in place of `YYYYMMDD`:

```bash
cd /opt/napisync
docker compose stop
mv data/subarr.db data/subarr.db.bad
rm -f data/subarr.db-wal data/subarr.db-shm
cp -p data/backups/subarr-YYYYMMDD.db data/subarr.db
docker compose start
```

- `rm -f` deletes the temporary files of the old database and doesn't complain when they aren't there
- `cp -p` keeps the owner of the file

## 11. Building it yourself

```bash
git clone https://github.com/duch500/napisync.git
cd napisync
install -m 600 .env.example .env
nano .env
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

`install -m 600` copies the file and lets only the owner read it. The two `-f` options join two files: the second one tells Docker to build the image from the code. The build downloads libraries and the Whisper model. Create the data folder as in [step 1](#1-files-and-settings).

`Dockerfile.cuda` is meant for NVIDIA cards and needs the NVIDIA Container Toolkit. It hasn't been tested, and there is no ready image or Compose file for it.

## Common problems

Start with “Activity” and “Logs” in Napisync, or with `docker compose logs --tail 100 napisync`. Settings → Diagnostics tests ffmpeg, Whisper and access to the library.

**The page doesn't open, or the container keeps restarting.** Look at the logs. “Permission denied” or “unable to open database file” means that the data folder doesn't belong to the user from `.env`. Fix it with `chown -R 1000:1000 /opt/napisync/data` (`-R` includes everything inside), with your UID and GID, and run `docker compose up -d`.

**Docker says “range of CPUs is from 0.01 to 1.00”.** The computer has 1 core and `.env` asks for 2. Set `NAPISYNC_CPUS=1` and `NAPISYNC_THREADS=1`.

**A folder isn't found.** Sonarr or Radarr sees the library under another path. Compare the path shown in the first steps with [Paths](#paths). To see what the container sees, run `docker compose exec napisync ls /data`.

**The folder is empty, or “Library unavailable” stays after the network share is back.** Check whether the share is mounted on the server, then run `docker compose restart`. Docker may have kept the old mount.

**No permission to read or write.** Compare the owner from `ls -ln` with `NAPISYNC_UID` and `NAPISYNC_GID`. That user needs to read the files and enter every folder. For writing, `NAPISYNC_MEDIA_MODE=rw` is needed too. After changing `.env`, `docker compose restart` isn't enough: run `docker compose up -d`.

**Nothing happens.** Open “Tasks”. Outside working hours, jobs from the background wait. Press “Check” for a single file, or change the hours in Settings → Schedule and check the time zone. Titles that aren't monitored aren't checked in the background at all. Also check whether background work is paused.

**“Sonarr refused the API key.”** Copy the key again from Settings → General in Sonarr or Radarr, without spaces. If the field in Napisync can't be edited, the key comes from `.env`.

**“Sonarr unreachable.”** Use the server's address and port, for example `http://192.168.1.10:8989`, not `localhost`. If you set a URL Base in Sonarr, add it at the end of the address.

**“No subtitles”, although the file is there.** The name must start with the name of the video, for example `Movie.mkv` and `Movie.en.srt`. Forced subtitles are skipped by default.

**The buttons for changing files are greyed out, or “Fix” doesn't write anything.** Dry run is on. See [Writing to the library](#5-writing-to-the-library).

**The webhook test fails with 401.** The `X-Webhook-Token` header is missing or has an old token. Create a new one and enter it in both programs, Sonarr and Radarr: the old one stops working.

If this doesn't help, [open an issue](https://github.com/duch500/napisync/issues/new/choose). Before you paste logs, remove private data from them.
