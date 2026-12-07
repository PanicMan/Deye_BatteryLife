# Deye BatteryLife

[🇩🇪 Deutsch](README.de.md) · 🇬🇧 English

Daily dynamic minimum SoC for Deye hybrid inverters, modelled on [Victron BatteryLife](https://www.victronenergy.com/media/pg/Energy_Storage_System/en/controlling-depth-of-discharge.html), plus a fleet health report. It talks to the DeyeCloud Open API and needs nothing but Python (standard library only).

> **Disclaimer:** Unofficial project, not affiliated with Deye. The script writes settings to real inverters and batteries.
> Use at your own risk, without warranty (license: GPL-3.0). Always test with `--dry-run` first.

## What it does

Once a day (default 18:00) it looks at every inverter of your DeyeCloud organisation and adjusts the **minimum SoC** (the SoC of all six TOU rows):

| Maximum SoC in the last 18 h | Minimum SoC |
|---|---|
| below 85 % | +5 points (the battery did not get full) |
| 85 – 94 % | unchanged |
| 95 % or more | −5 points |

- Limits: *shutdown SoC + 5* up to a configurable cap (default 50 %).
- Grid charging is switched on in **all** TOU rows (`"grid_charge": "all"`, default), so the battery's emergency charge after a cell under-voltage works at any time of day. With `"night"` it is only allowed in rows that lie completely inside the night zone (default 00:00–06:00). Unusual but valid time tables are handled by their night rows; tables that cannot be interpreted (overlapping rows) keep their grid-charge flags, only the SoC is adjusted.
- Stations with an open fault of level 2 or higher (or an implausible battery voltage) are not adjusted until the fault is gone (`fault_block_min_level`).
- Every change is read back from the inverter and verified; the previous TOU table is saved first (rollback).
- Stations run as **dry-run** (read and log only) unless their ID is in `live_allowlist`. Blacklisted stations are never touched.

A second part writes a **health report** (`Gesundheitsbericht.md` in German by default; set `"report_language": "en"` in `config.json` to get `health_report.md` in English) for *all* stations without sending any command to the inverters: battery not moving, inverter offline, stale data, SoC mismatch between inverter and BMS, commands not answered for several days. Known findings can be acknowledged in the config; new stations are listed for 14 days.

## Setup

Requirements: Python 3.10+ (no packages needed).

1. Copy `config.example.json` to `config.json` and `secrets.example.json` to `secrets.json` and fill them in.
   `secrets.json` holds the DeyeCloud AppId/AppSecret and login (password as SHA256 hex) and must never be committed.
   On Windows restrict access: `icacls secrets.json /inheritance:r /grant:r "%USERNAME%:(F)"`.
2. Run the tests: `python -m unittest discover`.
3. Try it without writing: `python batterylife.py --dry-run --only <StationID>`, then `python batterylife.py --health-only`.
4. Register the scheduled tasks (Windows): `powershell -File register_tasks.ps1`.

**Security:** the API access can change battery settings of every station in the organisation. Never put it in the repository, chats or tickets.
Only code and example configs are versioned; customer names, station IDs, histories and backups
(`config.json`, `state/`, `logs/`, `backups/`, `reports/`, `data/`, `runs.csv`, `Stationsliste.csv`, `Gesundheitsbericht.md`, `health_report.md`) are in `.gitignore`.

## Scheduled tasks

| Task | Time | Command |
|---|---|---|
| Deye BatteryLife | 18:00 | `batterylife.py` (adjustment + health report) |
| Deye BatteryLife Retry | 18:45, 19:30 | `batterylife.py --retry` (only stations not handled successfully yet) |
| Deye BatteryLife Health | every 3 h | `batterylife.py --health-only` (read-only health report, no inverter commands) |

The computer has to be running and the user account that registered the tasks has to be logged in.

## Files

| File | Purpose |
|---|---|
| `batterylife.py` | main script (read, decide, write, verify, health report) |
| `logic.py`, `health.py` | decision rules and health rules (pure functions, unit tested) |
| `tools/` | API client and fleet inventory helpers |
| `config.json` (local) | thresholds, `live_allowlist`, `blacklist`, `health`, `health_acknowledged` |
| `secrets.json` (local) | credentials |
| `runs.csv`, `logs/`, `state/<SN>.json` (local) | run history, daily log, per-inverter state |
| `backups/<date>/<SN>.json` (local) | TOU table before each change |
| `Gesundheitsbericht.md` / `health_report.md` (local) | health report (language set by `report_language`), archive in `reports/` |

## Common tasks

- **Switch a station live:** add its station ID to `live_allowlist`. Or the other way round: set `"live_default": true` and every station except the blacklist runs live; exceptions go into `dry_run_list` (station ID -> comment, always wins). New stations then go live automatically on their first run.
- **Exclude a station** (the owner manages it) : add its ID with a reason to `blacklist`. Nothing is read or written; only the health report still looks at its history data.
- **Hide a single inverter completely** (e.g. a second inverter without battery in the same station): add its serial number with a reason to `ignored_devices`. It is skipped everywhere (no adjustment, not in the health report); the other inverters of the station run normally.
- **Acknowledge a finding:** add to `health_acknowledged`:
  `"<StationID>": {"reason": "...", "rules": "all" | ["stuck_battery"], "until": "2026-12-31" | null}`.
  With `until` the finding shows up as open again after that date.
- **Roll back:** write the table from `backups/<date>/<SN>.json` back with `strategy/dynamicControl` (only `timeUseSettingItems`).
- **Manual runs:** `--dry-run` (never write), `--only <StationID>,...`, `--health-only` (no inverter commands at all), `--no-health`, `--retry`.

## E-mail report

With `"mail": {"enabled": true, "to": [...]}` in `config.json` and a `mail` section in `secrets.json` (SMTP host, port, `starttls` or `ssl`, user, password, from; optional `ca_file` = PEM file with an extra trusted root if the log shows `SSLCertVerificationError: unable to get local issuer certificate`, e.g. after the mail provider changed its certificate chain) the health report is mailed: a **daily status mail** with the full report after the main run, plus an **extra mail** as soon as a new open finding appears (also from the 3-hourly runs). Findings that are already known do not trigger another mail; a failed delivery is retried by the next run. Test it with `python batterylife.py --test-mail`. The report contains station names: use a mailbox you trust.

## New stations

The station list is fetched fresh from DeyeCloud on every run. A new station automatically runs as **dry-run** and is listed under "new stations" in the health report for 14 days. It only becomes live once its ID is in `live_allowlist`. Unsupported inverter types (only `0_5411_1` is enabled) are skipped.

## API quota

DeyeCloud's free quota is counted in API calls per month (100,000 at the time of writing; set `api_quota_month` if yours differs). Every run counts its own calls (per endpoint) into `state/_usage.json` and logs a line `API CALLS this run`. The daily mail contains the month so far and a projection from the completed days; from `api_quota_warn` (default 0.8 = 80 %) of the quota it is marked as a warning. The counter only knows this tool's calls, so it can be lower than the figure on the DeyeCloud page (web app, other tools). The charge-cap rule fetches its 7-day history incrementally (2 calls per station and day instead of 7).

## Good to know

- Do not work on the same station in the DeyeCloud web UI at the same time: the API then answers "command concurrent running" and the script retries later.
- A timeout (HTTP 504) while writing does not mean nothing arrived; the script always verifies by reading back.
- Inverter settings are read and written through the Open API's `strategy/dynamicControl` and Modbus read orders (`order/customControl`, registers 100–199); the register map was verified against the DeyeCloud web UI on `0_5411_1` three-phase hybrids with different firmware versions.
- Tests: `python -m unittest discover` (also run by GitHub Actions on every push).
