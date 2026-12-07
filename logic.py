"""Pure decision logic for Deye BatteryLife (no I/O, unit-testable)."""


def hm_to_min(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def decide_soc(current, max_soc, user_min, cap, low_thr, high_thr, step):
    """Victron-BatteryLife-style daily adjustment of the dynamic minimum SoC.

    max_soc < low_thr           -> raise by step (battery did not get full enough)
    low_thr <= max_soc < high   -> keep
    max_soc >= high_thr         -> lower by step
    The result is always clamped into [user_min, cap]. Returns (new_soc, reason).
    """
    hi = max(user_min, cap)
    if max_soc < low_thr:
        proposed, why = current + step, "max %d%% < %d%%: raise" % (max_soc, low_thr)
    elif max_soc >= high_thr:
        proposed, why = current - step, "max %d%% >= %d%%: lower" % (max_soc, high_thr)
    else:
        proposed, why = current, "max %d%% in %d..%d%%: keep" % (max_soc, low_thr, high_thr - 1)
    new = min(max(proposed, user_min), hi)
    if new != proposed:
        why += " (clamped to %d)" % new
    elif new == current and proposed != current:
        why += " (limit reached)"
    return new, why


def plan_grid_charge(times, zone, min_row_minutes, mode="night"):
    """Grid-charge flags per TOU row.

    mode "all":   grid charging in every row (needed for the BMS emergency charge at any time of day).
    mode "night": on only for rows lying completely inside the night zone.

    TOU row i is active from times[i] until times[i+1] (cyclic, wrapping at midnight).
    Returns (flags, note). flags is None when the table cannot be interpreted or no row
    fits the night zone - the caller then leaves the existing flags untouched.
    """
    if mode == "all":
        return [True] * len(times), ""
    t = [hm_to_min(x) for x in times]
    n = len(t)
    lens = [(t[(i + 1) % n] - t[i]) % 1440 for i in range(n)]
    if sum(lens) != 1440:
        return None, "irregular time table (rows overlap / wrap twice): grid-charge flags unchanged"
    zs, ze = hm_to_min(zone[0]), hm_to_min(zone[1])
    zlen = (ze - zs) % 1440 or 1440
    flags = [lens[i] >= min_row_minutes and ((t[i] - zs) % 1440) + lens[i] <= zlen for i in range(n)]
    if not any(flags):
        return None, "no row inside night zone %s-%s: grid-charge flags unchanged" % tuple(zone)
    return flags, ""


def build_items(items, new_soc, flags):
    """New 6-row TOU table: times/power/generation/sell as read, SoC set, grid-charge per flags.

    The voltage is not sent: the write API does not need it (an omitted voltage stays unchanged) and the cloud
    returns it scaled since 2026-12-03.
    """
    out = []
    for i, it in enumerate(items):
        out.append({
            "time": it["time"],
            "power": it["power"],
            "soc": new_soc,
            "enableGridCharge": bool(it["enableGridCharge"]) if flags is None else bool(flags[i]),
            "enableGeneration": bool(it["enableGeneration"]),
            "enableSell": bool(it.get("enableSell", False)),
        })
    return out


PV_MAX_POWER, PV_MAX_VOLT = 60000, 100  # plausible TOU row values in the units the write API expects (W, V)


def pv_plausible(power, voltage):
    return 0 <= power <= PV_MAX_POWER and 0 < voltage <= PV_MAX_VOLT


def normalize_pv(items, known=None):
    """Brings power/voltage of a TOU read back to the units the write API expects.

    Since 2026-12-03 the DeyeCloud read returns them scaled (x10, on some inverters even x100 with a wrapped
    power value) while the write rejects such values ("power exceeds the range"). known = [[power, voltage]]
    per row from before (or the last plausible read). Returns (items, how): how is "as-is", "rescaled" (x10
    recognised) or "restored" (garbled, taken from known). ValueError if neither is possible.
    """
    out, how = [], "as-is"
    for i, it in enumerate(items):
        p, v = it["power"], it["voltage"]
        k = known[i] if known and i < len(known) else None
        if pv_plausible(p, v):
            row = (p, v)
        elif k and (p, v) == (k[0] * 10, k[1] * 10):
            row, how = tuple(k), "rescaled"
        elif k:
            row, how = tuple(k), "restored"
        elif 100 < v <= 10 * PV_MAX_VOLT and v % 10 == 0 and p % 10 == 0 and pv_plausible(p // 10, v // 10):
            row, how = (p // 10, v // 10), "rescaled"
        else:
            raise ValueError("implausible power/voltage %s/%s and no earlier value known" % (p, v))
        out.append({**it, "power": row[0], "voltage": row[1]})
    return out, how


def same_table(a, b):
    keys = ("time", "soc", "enableGridCharge", "power")
    return len(a) == len(b) and all(all(x[k] == y[k] for k in keys) for x, y in zip(a, b))


def apply_ignored(units, ignored):
    """Drop individual inverters (by serial number) from every part of the run.

    Returns (kept_units, stations_with_ignored_inverters, ignored_serials_not_found).
    """
    kept = [u for u in units if u["sn"] not in ignored]
    stations = {u["station_id"] for u in units if u["sn"] in ignored}
    missing = sorted(set(ignored) - {u["sn"] for u in units})
    return kept, stations, missing


def fault_reason(alerts, voltage, voltage_min, min_level):
    """Why a station must not get an SoC adjustment right now ('' = fine).

    alerts: open (not closed) DeyeCloud alerts [{name, level}]; voltage: battery voltage in V or None.
    """
    serious = [a for a in alerts if (a.get("level") or 0) >= min_level]
    if serious:
        return "; ".join("%s (level %s)" % (a["name"], a["level"]) for a in serious)
    if voltage is not None and voltage < voltage_min:
        return "battery voltage %.1f V below %s V" % (voltage, voltage_min)
    return ""
