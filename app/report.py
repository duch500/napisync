"""The weekly report: what happened to the subtitles and what waits for you. Reads the database only, so no disk wakes up."""
import logging
import time
from datetime import timedelta

from . import db, history, i18n, languages, notify, results, settings

log = logging.getLogger("subarr.report")
SATURDAY, HOUR = 5, 19
WEEK = 7 * 86400
OLD_COPY = 2 * 86400       # the database is copied every day


def due(t):
    """The Saturday this moment belongs to ("2026-01-31"), or "" when no report is due. Until Sunday night, in case
    Napisync was off on Saturday."""
    if t.weekday() == SATURDAY and t.hour >= HOUR:
        return t.date().isoformat()
    return (t.date() - timedelta(days=1)).isoformat() if t.weekday() == SATURDAY + 1 else ""


def text():
    now, tally = time.time(), results.tally()
    n = lambda sql, *args: db.q1(sql, args)["n"]      # noqa: E731
    fixed = n(f"SELECT COUNT(*) n FROM changes WHERE status='active' AND kind IN {history.TIMES} AND ts>?", now - WEEK)
    cut = n("SELECT COUNT(*) n FROM changes WHERE status='active' AND kind='strip_cc' AND ts>?", now - WEEK)
    failed = n("SELECT COUNT(*) n FROM activity WHERE kind='failed' AND ts>?", now - WEEK)
    films = [(db.jload(c["extra"], {}) or {}).get("size") or 0
             for c in db.q("SELECT extra FROM changes WHERE status='active' AND kind='strip_cc'")]
    count = lambda *sts: sum(tally.get(s, 0) for s in sts)       # noqa: E731
    lines = [
        i18n.t("This week:"),
        i18n.t("- fixed subtitles: {fixed}", fixed=fixed),
        *([i18n.t("- movies with the CC cut out: {cut}", cut=cut)] if cut else []),
        i18n.t("- failed attempts: {failed}", failed=failed),
        "",
        i18n.t("Now ({langs}):", langs=", ".join(languages.file_code(c).upper() for c in languages.wanted())),
        i18n.t("- needs review: {count}", count=count('review', 'image_only', 'error')),
        i18n.t("- out of sync: {count}", count=count('out_of_sync')),
        i18n.t("- can't be fixed: {count}", count=count('bad')),
        i18n.t("- no subtitles: {count}", count=count('missing')),
        i18n.t("- files with notes about the text: {sum}", sum=sum(sum(results.with_notes(app).values()) for app in ('sonarr', 'radarr'))),
        i18n.t("- files with CC in the picture: {x}", x=n('SELECT COUNT(*) n FROM files WHERE ' + db.CC_SHOWN)),
    ]
    if films:
        lines.append(i18n.t("- originals of movies waiting for a decision: {films}, taking up {size}", films=len(films), size=i18n.size(sum(films))))
    copied = float(settings.get("last_backup") or 0)
    lines += ["", ("" if now - copied < OLD_COPY else i18n.t("Careful! ")) + i18n.t("Last copy of the database: {ago}.", ago=i18n.ago(copied))]
    return "\n".join(lines)


def send():
    """Whether it went out. A failure is in Activity: there is a button to send it again."""
    ok = notify.send("report", i18n.t("weekly report"), text(), force=True)
    if not ok:
        db.log("failed", i18n.t("The weekly report wasn't sent"),
               i18n.t("Check the addresses in Settings under Notifications and press “Send the report now”."))
    return ok


def tick(t=None):
    """Every minute: is it time? Noted before it's sent, so a restart can't send it twice."""
    week = due(t or settings.local_now())
    if not week or settings.get("last_report") == week or not settings.get("weekly_report") or not (settings.get("notify_urls") or "").strip():
        return False
    settings.set("last_report", week)
    return send()
