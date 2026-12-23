"""Notifications through Apprise (Discord, Pushover, ntfy, Telegram, email, ...)."""
import logging

from . import i18n, settings

log = logging.getLogger("subarr.notify")

EVENTS = {**i18n.EVENTS, "digest": "Test message"}


def send(event, title, body, force=False):
    urls = [u.strip() for u in (settings.get("notify_urls") or "").splitlines() if u.strip()]
    if not urls:
        return False
    if not force and event != "digest" and event not in (settings.get("notify_events") or []):
        return False
    try:
        import apprise
    except ImportError:
        log.warning("apprise not installed")
        return False
    ap = apprise.Apprise()
    for u in urls:
        ap.add(u)
    try:
        return bool(ap.notify(title=f"Napisync: {i18n.tr(title)}", body=i18n.tr(body)))
    except Exception as e:  # noqa: BLE001
        log.warning("notification failed: %s", e.__class__.__name__)
        return False
