# Security

Only the newest version gets fixes. The code was reviewed during the work on 0.9, and what was found is fixed in 0.9.1 to 0.9.4. That was done by the project itself: an independent audit hasn't happened yet.

## Reporting a vulnerability

Report it privately: open the **Security** tab of this repository and choose **Report a vulnerability**. Please don't open a public issue.

Include:

- the version, shown at the bottom of the side menu
- how to reproduce the problem
- what access an attacker needs, for example the local network only, or a login

Remove API keys, tokens and private addresses from logs and screenshots.

## Running it safely

- Keep Napisync on your local network, or reach it through a VPN. If you use a reverse proxy, use HTTPS.
- Create the account right after the first start. Until then, anyone who can open the page can create it.
- Behind a proxy, set `FORWARDED_ALLOW_IPS` to the proxy's address, never to `*`. Otherwise the limit on login attempts sees one address for everybody.
- Keep login required. The “External (reverse proxy)” login method switches off Napisync's own login and is only for a proxy that checks the user itself. Nobody may then be able to reach the port of Napisync past the proxy.
- Logging out, or changing the account, logs out every browser. Do either if you think somebody else has got in.
- Treat the API key and the webhook token like passwords.
- Leave the library read-only (`NAPISYNC_MEDIA_MODE=ro`) until you want Napisync to write.
- The nightly copies of the database in `data/backups` hold the API keys as they were then. After changing a key because it got out, delete the older copies.
- ffmpeg reads files that come from the internet. The image gets its fixes when it is built: take the newest image from time to time, or, if you build it yourself, build it with `--no-cache`.
- Keep `.env` readable only by its owner, and don't share the output of `docker compose config`: it shows the keys.
