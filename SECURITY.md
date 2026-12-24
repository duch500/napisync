# Security

Only the newest version gets fixes. Napisync hasn't had a security audit yet; one is planned before 1.0.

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
- Keep `.env` readable only by its owner, and don't share the output of `docker compose config`: it shows the keys.
