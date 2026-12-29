# Security

> [!IMPORTANT]
> **Nobody from outside the project has audited Napisync.** Keep it on your local network or behind a VPN, and keep a backup of your library.

Only the newest version gets fixes.

- [Reporting a vulnerability](#reporting-a-vulnerability)
- [Running it safely](#running-it-safely)
- [What has been checked](#what-has-been-checked)
- [Known limits](#known-limits)

## Reporting a vulnerability

Report it privately: open the **Security** tab of this repository and choose **Report a vulnerability**. Please don't open a public issue.

Include:

- the version, shown at the bottom of the side menu
- how to reproduce the problem
- what access an attacker needs, for example the local network only, or a login

Remove API keys, tokens and private addresses from logs and screenshots.

## Running it safely

**Network**

- Keep Napisync on your local network, or reach it through a VPN. If you use a reverse proxy, use HTTPS.
- Behind a proxy, set `FORWARDED_ALLOW_IPS` to the proxy's address, never to `*`. Otherwise the limit on login attempts sees one address for everybody.

**Logging in**

- Create the account right after the first start. Until then, anyone who can open the page can create it.
- Keep login required. The “External (reverse proxy)” login method switches off Napisync's own login and is only for a proxy that checks the user itself. Nobody may then be able to reach the port of Napisync past the proxy.
- Logging out, or changing the account, logs out every browser. Do either if you think somebody else has got in.

**Keys and data**

- Treat the API key and the webhook token like passwords.
- Keep `.env` readable only by its owner, and don't share the output of `docker compose config`: it shows the keys.
- The nightly copies of the database in `data/backups` hold the API keys as they were then. After changing a key because it got out, delete the older copies.

**Your library**

- Leave the library read-only (`NAPISYNC_MEDIA_MODE=ro`) until you want Napisync to write.
- Leave the switches that work without a click off until you have seen that the results are right for your files.

**Updates**

- ffmpeg reads files that come from the internet. The image gets its fixes when it is built: take the newest image from time to time, or, if you build it yourself, build it with `--no-cache`.

## What has been checked

Before 1.0 the project audited itself, with the help of AI: login and network access, writing to the library, reading hostile files, recovery after a crash, and whether the results can be trusted. What was found is described in [CHANGELOG.md](CHANGELOG.md), in 0.9.1 to 1.0.0. Later versions haven't had such an audit.

The container runs as an ordinary user, with a read-only file system and without special rights (`cap_drop: ALL`, `no-new-privileges`). It doesn't use the Docker socket.

## Known limits

- ffmpeg runs in the same container as the rest. It opens only files, doesn't get the API keys, and works without any special rights, but it isn't locked away on its own.
- An API key opens everything, including the settings.
- The image for NVIDIA cards hasn't been tested.
