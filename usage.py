"""Own accounting of DeyeCloud API calls (the free quota is counted per month) - pure functions, no I/O except load()."""
import calendar
import datetime as dt
import json

KEEP_DAYS = 62

TEXT = {
    "de": {
        "line": "API-Verbrauch (eigener Zähler) im %(month)s: %(used)s Aufrufe bisher, Hochrechnung %(proj)s von %(quota)s (%(pct)s %%)",
        "no_proj": "API-Verbrauch (eigener Zähler) im %(month)s: %(used)s Aufrufe bisher (Hochrechnung ab 3 vollständigen Tagen), Kontingent %(quota)s",
        "warn": "ACHTUNG: ",
    },
    "en": {
        "line": "API usage (own counter) in %(month)s: %(used)s calls so far, projection %(proj)s of %(quota)s (%(pct)s %%)",
        "no_proj": "API usage (own counter) in %(month)s: %(used)s calls so far (projection after 3 complete days), quota %(quota)s",
        "warn": "WARNING: ",
    },
}


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def add(data, counts, today):
    """Adds {endpoint: n} to the day `today` in data {iso_date: {total, by}} and drops days older than KEEP_DAYS."""
    day = data.setdefault(today, {"total": 0, "by": {}})
    for k, n in counts.items():
        day["total"] += n
        day["by"][k] = day["by"].get(k, 0) + n
    cutoff = (dt.date.fromisoformat(today) - dt.timedelta(days=KEEP_DAYS)).isoformat()
    for d in [d for d in data if d < cutoff]:
        del data[d]
    return data


def month_stats(data, today):
    """(used, projected, full_days): calls this month so far, projection for the whole month (average of the
    completed days with data, None before 3 such days), number of completed days with data."""
    d = dt.date.fromisoformat(today)
    month = {k: v for k, v in data.items() if k.startswith(today[:7])}
    used = sum(v["total"] for v in month.values())
    full = [v["total"] for k, v in month.items() if k < today]
    projected = round(sum(full) / len(full) * calendar.monthrange(d.year, d.month)[1]) if len(full) >= 3 else None
    return used, projected, len(full)


def note(data, today, quota, warn_share, lang="de"):
    """(text, is_warning) for the mail: usage line, a warning when the projection reaches warn_share of the quota."""
    t = TEXT.get(lang, TEXT["de"])
    used, projected, _ = month_stats(data, today)
    fmt = lambda n: "{:,}".format(n).replace(",", "." if lang == "de" else ",")
    args = {"month": today[:7], "used": fmt(used), "quota": fmt(quota), "proj": "", "pct": ""}
    if projected is None:
        return t["no_proj"] % args, False
    args.update(proj=fmt(projected), pct=round(projected * 100 / quota))
    warning = projected >= warn_share * quota
    return (t["warn"] if warning else "") + t["line"] % args, warning
