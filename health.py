"""Health rules for Deye stations (pure functions, no I/O) and report rendering (German or English)."""
import datetime as dt

REPORT_FILES = {"de": "Gesundheitsbericht.md", "en": "health_report.md"}

T = {
    "de": {
        "title": "Gesundheitsbericht Deye-Anlagen",
        "rules": {"no_data": "Keine Daten", "offline": "Wechselrichter offline", "station_status": "Station nicht NORMAL",
                  "stale_data": "Daten veraltet", "stuck_battery": "Akku bewegt sich nicht",
                  "soc_mismatch": "SoC-Abweichung Wechselrichter/BMS", "commands": "Befehle gehen nicht durch",
                  "check_failed": "Prüfung fehlgeschlagen", "unstable_connection": "Verbindung instabil", "below_target": "Akku lädt trotz Netzladung nicht nach", "active_alert": "Aktive Störung/Warnung", "charge_cap": "Akku lädt trotz PV-Überschuss nicht voll",
                  "device_state": "Wechselrichter im Alarmzustand", "battery_voltage": "Batteriespannung unplausibel"},
        "last_data": "letzte Daten vor %s", "unknown_time": "unbekannter Zeit", "stale": "letzter Datenpunkt vor %.0f min",
        "status": "Status %s", "commands": "Befehle seit %d Tagen ohne Antwort (Datenlogger/Wechselrichter reagiert nicht)",
        "no_history": "keine SoC-Verlaufsdaten der letzten %d h",
        "stuck": "SoC %d%% konstant über %.0f h, Batterieleistung max %.0f W, obwohl PV bis zu %.0f W Überschuss lieferte (%d Messpunkte)",
        "mismatch": "Wechselrichter %s%% / BMS %s%%", "ack_expired": "Quittierung abgelaufen (%s): %s",
        "conn": "%.0f %% der letzten %d h ohne Daten, längste Lücke %d min",
        "below": "SoC %d %% seit %.0f h unter dem eingestellten Mindest-SoC (%d %%), Akku lädt nicht nach (Batterieleistung %.0f W)",
        "alert": "%s (Stufe %s, seit %s)", "state": "Gerätestatus %s (Alarm), aber keine Störung abrufbar",
        "voltage": "Batteriespannung %.1f V (erwartet mindestens %s V)",
        "cap": "SoC hängt trotz PV-Überschuss fest, Akku nimmt kaum Ladung auf: %s",
        "summary": "Stand: %s · geprüft: %d Wechselrichter in %d Stationen · **offen: %d Anlagen** · quittiert: %d Befunde",
        "h_open": "Offen", "none_open": "Keine offenen Befunde.", "cols_open": ["Anlage", "Befund", "Details", "seit"],
        "day": "%s (%d. Tag)",
        "h_new": "Neue Anlagen (erste Tage nach dem Auftauchen)", "cols_new": ["Anlage", "seit", "Hinweis"],
        "h_noinv": "Stationen ohne Wechselrichter (werden nicht geprüft)",
        "h_acked": "Quittiert (bekannt, nur zur Übersicht)", "none": "Keine.", "cols_acked": ["Anlage", "Befund", "Grund", "gültig bis"],
        "unlimited": "unbefristet", "h_rules": "Prüfregeln",
        "r_stuck": "- **Akku bewegt sich nicht**: SoC schwankt höchstens %(stuck_max_range)s Punkt über mindestens %(stuck_min_span_hours)s h, liegt mindestens %(stuck_above_floor)s Punkte über dem Minimum und unter %(stuck_max_soc)s %%, die Batterieleistung bleibt unter %(stuck_max_battery_w)s W, obwohl PV mindestens %(stuck_min_surplus_samples)s Messpunkte lang mehr als %(stuck_min_surplus_w)s W über der Last liegt (relevante Einspeisung). Ohne PV-Überschuss, z. B. bei Schnee oder nachts, wird nichts gemeldet.",
        "r_offline": "- **Offline / Daten veraltet**: Wechselrichter länger als %(offline_hours)s h offline bzw. letzter Datenpunkt älter als %(stale_minutes)s min.",
        "r_commands": "- **Befehle gehen nicht durch**: mindestens %(busy_days)s Tage hintereinander keine Antwort auf Lesebefehle.",
        "r_mismatch": "- **SoC-Abweichung**: Wechselrichter-SoC und BMS-SoC weichen um mindestens %(soc_mismatch)s Punkte ab.",
        "r_conn": "- **Verbindung instabil**: mindestens %(conn_missing_share_pct)s %% des Zeitfensters ohne Daten oder eine Lücke von mindestens %(conn_max_gap_min)s min.",
        "r_below": "- **Akku lädt trotz Netzladung nicht nach**: SoC liegt seit mindestens %(below_target_hours)s h um mindestens %(below_target_margin)s Punkte unter dem zuletzt eingestellten Mindest-SoC und der Akku lädt nicht.",
        "r_alert": "- **Aktive Störung/Warnung**: eine in der DeyeCloud noch nicht beendete Störung der letzten %(alert_days)s Tage, oder Gerätestatus Alarm.",
        "r_voltage": "- **Batteriespannung unplausibel**: unter %(battery_voltage_min)s V.",
        "r_cap": "- **Akku lädt trotz PV-Überschuss nicht voll**: SoC unter %(cap_soc_max)s %% schwankt mindestens %(cap_min_minutes)s min um höchstens 1 Punkt, obwohl PV mehr liefert als die Last (mehr als %(cap_min_kwh)s kWh Überschuss) und der Akku weniger als %(cap_absorb_pct)s %% davon aufnimmt. Gemeldet, wenn das an mindestens %(cap_min_days)s verschiedenen Tagen der letzten %(cap_window_days)s Tage auftrat.",
        "r_ack": "- Quittieren: Eintrag unter `health_acknowledged` in `config.json` (Station-ID, Grund, optional `until`).",
        "note_blacklist": "Blacklist", "note_type": "Typ %s nicht unterstützt",
        "note_dry": "Dry-Run (steht in dry_run_list bzw. nicht in live_allowlist)",
        "note_live": "live",
    },
    "en": {
        "title": "Deye station health report",
        "rules": {"no_data": "No data", "offline": "Inverter offline", "station_status": "Station not NORMAL",
                  "stale_data": "Data outdated", "stuck_battery": "Battery not moving",
                  "soc_mismatch": "SoC mismatch inverter/BMS", "commands": "Commands not answered",
                  "check_failed": "Check failed", "unstable_connection": "Unstable connection", "below_target": "Battery not recharging despite grid charge", "active_alert": "Active fault/warning", "charge_cap": "Battery not charging fully despite PV surplus",
                  "device_state": "Inverter in alarm state", "battery_voltage": "Battery voltage implausible"},
        "last_data": "last data %s ago", "unknown_time": "an unknown time", "stale": "last data point %.0f min ago",
        "status": "status %s", "commands": "no answer to commands for %d days (data logger/inverter not responding)",
        "no_history": "no SoC history for the last %d h",
        "stuck": "SoC constant at %d%% for %.0f h, battery power max %.0f W although PV delivered up to %.0f W surplus (%d samples)",
        "mismatch": "inverter %s%% / BMS %s%%", "ack_expired": "acknowledgement expired (%s): %s",
        "conn": "%.0f %% of the last %d h without data, longest gap %d min",
        "below": "SoC %d %% for %.0f h below the configured minimum SoC (%d %%), battery is not recharging (battery power %.0f W)",
        "alert": "%s (level %s, since %s)", "state": "device state %s (alarm), but no fault retrievable",
        "voltage": "battery voltage %.1f V (expected at least %s V)",
        "cap": "SoC stuck despite PV surplus, battery takes hardly any charge: %s",
        "summary": "As of: %s · checked: %d inverters in %d stations · **open: %d stations** · acknowledged: %d findings",
        "h_open": "Open", "none_open": "No open findings.", "cols_open": ["Station", "Finding", "Details", "since"],
        "day": "%s (day %d)",
        "h_new": "New stations (first days after they appeared)", "cols_new": ["Station", "since", "Note"],
        "h_noinv": "Stations without an inverter (not checked)",
        "h_acked": "Acknowledged (known, for reference only)", "none": "None.", "cols_acked": ["Station", "Finding", "Reason", "valid until"],
        "unlimited": "unlimited", "h_rules": "Rules",
        "r_stuck": "- **Battery not moving**: SoC varies by at most %(stuck_max_range)s point over at least %(stuck_min_span_hours)s h, is at least %(stuck_above_floor)s points above the minimum and below %(stuck_max_soc)s %%, battery power stays below %(stuck_max_battery_w)s W although PV exceeds the load by more than %(stuck_min_surplus_w)s W for at least %(stuck_min_surplus_samples)s samples (relevant feed-in). Nothing is reported without PV surplus, e.g. with snow or at night.",
        "r_offline": "- **Offline / outdated data**: inverter offline for more than %(offline_hours)s h or last data point older than %(stale_minutes)s min.",
        "r_commands": "- **Commands not answered**: no answer to read commands on at least %(busy_days)s consecutive days.",
        "r_mismatch": "- **SoC mismatch**: inverter SoC and BMS SoC differ by at least %(soc_mismatch)s points.",
        "r_conn": "- **Unstable connection**: at least %(conn_missing_share_pct)s %% of the window without data or a gap of at least %(conn_max_gap_min)s min.",
        "r_below": "- **Battery not recharging despite grid charge**: SoC has been at least %(below_target_margin)s points below the last configured minimum SoC for at least %(below_target_hours)s h and the battery is not charging.",
        "r_alert": "- **Active fault/warning**: a fault of the last %(alert_days)s days that DeyeCloud has not closed yet, or device state alarm.",
        "r_voltage": "- **Battery voltage implausible**: below %(battery_voltage_min)s V.",
        "r_cap": "- **Battery not charging fully despite PV surplus**: SoC below %(cap_soc_max)s %% stays within 1 point for at least %(cap_min_minutes)s min although PV exceeds the load (more than %(cap_min_kwh)s kWh surplus) and the battery takes less than %(cap_absorb_pct)s %% of it. Reported when this happened on at least %(cap_min_days)s different days of the last %(cap_window_days)s days.",
        "r_ack": "- Acknowledge: add an entry under `health_acknowledged` in `config.json` (station ID, reason, optional `until`).",
        "note_blacklist": "blacklisted", "note_type": "type %s not supported",
        "note_dry": "dry-run (in dry_run_list or not in live_allowlist)",
        "note_live": "live",
    },
}


def _minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def quiet_overlap_s(a, b, quiet):
    """Seconds of [a, b] (epoch) inside the daily quiet window quiet=["21:00", "07:00"] (local time)."""
    if not quiet:
        return 0
    qs, qe = _minutes(quiet[0]), _minutes(quiet[1])
    day = dt.datetime.fromtimestamp(a).replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=1)
    last, total = dt.datetime.fromtimestamp(b), 0.0
    while day <= last:
        s = day + dt.timedelta(minutes=qs)
        e = day + (dt.timedelta(minutes=qe) if qe > qs else dt.timedelta(days=1, minutes=qe))
        total += max(0.0, min(e.timestamp(), b) - max(s.timestamp(), a))
        day += dt.timedelta(days=1)
    return total


def gap_stats(series, now, window_h, quiet=None):
    """(missing_share, longest_gap_s): data gaps in the history window.

    A gap is a pause longer than max(3 x median reporting interval, 15 min); the window start and
    the time since the last point count as well. Time inside the daily quiet window (e.g. a Wi-Fi
    that is switched off overnight) is not counted as missing.
    """
    ts = sorted(t for t, _ in series)
    start = now - window_h * 3600
    if len(ts) < 3:
        return 1.0, window_h * 3600
    intervals = sorted(b - a for a, b in zip(ts, ts[1:]))
    tol = max(3 * intervals[len(intervals) // 2], 900)
    pts = [start] + ts + [now]
    diffs = [(b - a) - quiet_overlap_s(a, b, quiet) for a, b in zip(pts, pts[1:])]
    return sum(d for d in diffs if d > tol) / (window_h * 3600), max(diffs)


def below_target_hours(series, targets, floor, margin):
    """Hours the SoC has been continuously at least `margin` points below the minimum SoC that was set
    (last value of `targets` [[epoch, soc]] valid at that time, else `floor`), counted back from the last sample."""
    start = None
    for t, v in sorted(series):
        expected = floor
        for tt, soc in sorted(targets):
            if tt <= t:
                expected = soc
        if v <= expected - margin:
            start = t if start is None else start
        else:
            start = None
    return (max(t for t, _ in series) - start) / 3600 if start is not None else 0.0


def charge_cap_events(points, soc_max=99, min_minutes=30, min_kwh=0.5, absorb_share=0.1, max_gap_s=1200):
    """Phases in which the battery does not take the PV surplus although it is not full.

    points: [(epoch, soc, pv_w, load_w, battery_w)] (battery_w < 0 = charging). A phase is a stretch of samples
    below soc_max whose SoC varies by at most 1 point and lasts at least min_minutes; it counts when the PV
    surplus (pv - load) adds up to at least min_kwh and the battery took less than absorb_share of it.
    Returns [(iso_date, max_soc, minutes)].
    """
    out, seg = [], []

    def close():
        if len(seg) < 2 or seg[-1][0] - seg[0][0] < min_minutes * 60:
            return
        surplus = absorbed = 0.0
        for a, b in zip(seg, seg[1:]):
            sur, secs = a[2] - a[3], b[0] - a[0]
            if sur > 0:
                surplus += sur * secs
                absorbed += max(0.0, -a[4]) * secs
        if surplus >= min_kwh * 3.6e6 and absorbed < absorb_share * surplus:
            out.append((dt.date.fromtimestamp(seg[0][0]).isoformat(), max(p[1] for p in seg), (seg[-1][0] - seg[0][0]) / 60))

    for p in sorted(points):
        if p[1] < soc_max and seg and p[0] - seg[-1][0] <= max_gap_s and max(q[1] for q in seg + [p]) - min(q[1] for q in seg + [p]) <= 1:
            seg.append(p)
            continue
        close()
        seg = [p] if p[1] < soc_max else []
    close()
    return out


def tr(lang):
    return T.get(lang, T["de"])


def evaluate(i, h, lang="de"):
    """Findings of one inverter without the rules switched off in h["disabled_rules"]."""
    off = set(h.get("disabled_rules") or [])
    return [f for f in _evaluate(i, h, lang) if f[0] not in off]


def _evaluate(i, h, lang="de"):
    """i: inputs of one inverter, h: health config. Returns [(rule, detail)].

    i keys: now, online, station_status, collection_time, series [(t, soc)], pv [W], load [W], battery [W],
            soc_now, bms_soc, floor, busy_streak
    """
    t, out = tr(lang), []
    age_h = (i["now"] - i["collection_time"]) / 3600 if i.get("collection_time") else None
    if not i["online"]:
        if age_h is None or age_h >= h["offline_hours"]:
            out.append(("offline", t["last_data"] % (("%.0f h" % age_h) if age_h is not None else t["unknown_time"])))
    elif age_h is not None and age_h * 60 >= h["stale_minutes"]:
        out.append(("stale_data", t["stale"] % (age_h * 60)))
    if i.get("station_status") not in (None, "NORMAL") and i["online"]:
        out.append(("station_status", t["status"] % i["station_status"]))
    if i.get("busy_streak", 0) >= h["busy_days"]:
        out.append(("commands", t["commands"] % i["busy_streak"]))
    if not i["online"] or any(r in ("offline", "stale_data") for r, _ in out):
        return out  # the data based rules below need fresh data
    if i.get("alerts"):
        out.append(("active_alert", "; ".join(t["alert"] % (a["name"], a["level"], a["since"]) for a in i["alerts"])))
    elif i.get("device_state") == 2:
        out.append(("device_state", t["state"] % i["device_state"]))
    vmin = h.get("battery_voltage_min", 40)
    if i.get("battery_voltage") is not None and i["battery_voltage"] < vmin:
        out.append(("battery_voltage", t["voltage"] % (i["battery_voltage"], vmin)))
    series = i["series"]
    if not series:
        out.append(("no_data", t["no_history"] % h["window_hours"]))
        return out
    share, longest = gap_stats(series, i["now"], h["window_hours"], h.get("conn_quiet_hours"))
    if share >= h.get("conn_missing_share", 0.10) or longest >= h.get("conn_max_gap_min", 60) * 60:
        out.append(("unstable_connection", t["conn"] % (share * 100, h["window_hours"], longest / 60)))
    socs = [v for _, v in series]
    span_h = (series[-1][0] - series[0][0]) / 3600
    soc_range = max(socs) - min(socs)
    floor = i.get("floor") or h["assumed_floor_soc"]
    bp_max = max((abs(v) for v in i["battery"]), default=0)
    surplus = [p - l for p, l in zip(i["pv"], i["load"])]
    surplus_min_w = h.get("stuck_min_surplus_w", 1000)
    surplus_n = sum(1 for s in surplus if s >= surplus_min_w)
    if (span_h >= h["stuck_min_span_hours"] and soc_range <= h["stuck_max_range"]
            and floor + h["stuck_above_floor"] <= max(socs) < h["stuck_max_soc"]
            and surplus_n >= h.get("stuck_min_surplus_samples", 3) and bp_max < h["stuck_max_battery_w"]):
        out.append(("stuck_battery", t["stuck"] % (max(socs), span_h, bp_max, max(surplus), surplus_n)))
    hrs = below_target_hours(series, i.get("targets") or [], floor, h.get("below_target_margin", 3))
    recent = i["battery"][-3:]
    if hrs >= h.get("below_target_hours", 4) and recent and sum(recent) / len(recent) > -300:
        exp = max([s for tt, s in sorted(i.get("targets") or []) if tt <= series[-1][0]] or [floor])
        out.append(("below_target", t["below"] % (socs[-1], hrs, exp, sum(recent) / len(recent))))
    since = (dt.date.fromtimestamp(i["now"]) - dt.timedelta(days=h.get("cap_window_days", 7))).isoformat()
    cap = sorted(e for e in i.get("cap_events") or [] if e[0] >= since)
    if len({e[0] for e in cap}) >= h.get("cap_min_days", 2):
        out.append(("charge_cap", t["cap"] % ", ".join("%s %d %% (%d min)" % (_dm(d), s, m) for d, s, m in cap[-6:])))
    if i.get("bms_soc") is not None and i.get("soc_now") is not None and abs(i["soc_now"] - i["bms_soc"]) >= h["soc_mismatch"]:
        out.append(("soc_mismatch", t["mismatch"] % (i["soc_now"], i["bms_soc"])))
    return out


def ack_for(acks, station_id, rule, today, lang="de"):
    """Returns (acked, note). An expired acknowledgement does not hide the finding."""
    a = acks.get(station_id)
    if not a:
        return False, ""
    rules = a.get("rules", "all")
    if rules != "all" and rule not in rules:
        return False, ""
    until = a.get("until")
    if until and until < today:
        return False, tr(lang)["ack_expired"] % (until, a.get("reason", ""))
    return True, a.get("reason", "")


def _dm(date_iso):
    return dt.date.fromisoformat(date_iso).strftime("%d.%m.")


def _table(cols):
    return ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]


def render(entries, meta, acks, today):
    """entries: [{station, station_id, sn, findings: [{rule, detail, since, acked, note}]}]; meta['lang'] selects the language."""
    t = tr(meta.get("lang", "de"))
    open_rows, acked_rows = [], []
    for e in entries:
        for f in e["findings"]:
            days = (dt.date.fromisoformat(today) - dt.date.fromisoformat(f["since"])).days + 1
            since = t["day"] % (_dm(f["since"]), days)
            label = "%s (%s)" % (e["station"], e["station_id"])
            title = t["rules"].get(f["rule"], f["rule"])
            if f["acked"]:
                until = acks.get(e["station_id"], {}).get("until") or t["unlimited"]
                acked_rows.append("| %s | %s | %s | %s |" % (label, title, f["note"], until))
            else:
                detail = f["detail"] + (" – " + f["note"] if f["note"] else "")
                open_rows.append("| %s | %s | %s | %s |" % (label, title, detail, since))
    n_open = len({r.split("|")[1] for r in open_rows})
    lines = ["# " + t["title"], "", t["summary"] % (meta["time"], meta["units"], meta["stations"], n_open, len(acked_rows)),
             "", "## " + t["h_open"], ""]
    lines += (_table(t["cols_open"]) + sorted(open_rows)) if open_rows else [t["none_open"]]
    if meta.get("new"):
        lines += ["", "## " + t["h_new"], ""] + _table(t["cols_new"])
        lines += ["| %s (%s) | %s | %s |" % (n["name"], n["id"], _dm(n["since"]), n["note"]) for n in meta["new"]]
    if meta.get("no_inverter"):
        lines += ["", "## " + t["h_noinv"], ""] + ["- %s (%s)" % (n["name"], n["id"]) for n in meta["no_inverter"]]
    lines += ["", "## " + t["h_acked"], ""]
    lines += (_table(t["cols_acked"]) + sorted(acked_rows)) if acked_rows else [t["none"]]
    lines += ["", "## " + t["h_rules"], ""] + [t[k] % {"alert_days": 7, "battery_voltage_min": 40, "conn_max_gap_min": 60, "below_target_hours": 4, "below_target_margin": 3, "cap_min_days": 2, "cap_window_days": 7, "cap_soc_max": 99,
                                                                    "cap_min_minutes": 30, "cap_min_kwh": 0.5, "cap_absorb_pct": 10, "stuck_min_surplus_w": 1000,
                                                                    "stuck_min_surplus_samples": 3, **meta["health"],
                                                                    "conn_missing_share_pct": round(meta["health"].get("conn_missing_share", 0.10) * 100)} for k in ("r_stuck", "r_offline", "r_commands", "r_mismatch", "r_conn", "r_below", "r_cap", "r_alert", "r_voltage")] + [t["r_ack"], ""]
    return "\n".join(lines)
