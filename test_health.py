import unittest
import health

H = {"window_hours": 18, "stuck_min_span_hours": 12, "stuck_max_range": 1, "stuck_above_floor": 3, "stuck_max_soc": 95,
     "stuck_min_load_w": 150, "stuck_min_pv_w": 300, "stuck_max_battery_w": 100, "stale_minutes": 60, "offline_hours": 24,
     "soc_mismatch": 10, "busy_days": 2, "assumed_floor_soc": 15}
NOW = 1_800_000_000


def inp(**kw):
    series = kw.pop("series", [(NOW - 18 * 3600 + k * 340, 70) for k in range(190)])
    base = dict(now=NOW, online=True, station_status="NORMAL", collection_time=NOW - 120, series=series, pv=[1000.0] * 190,
                load=[900.0] * 190, battery=[10.0] * 190, soc_now=70, bms_soc=70, floor=15, busy_streak=0)
    base.update(kw)
    return base


def rules(**kw):
    return [r for r, _ in health.evaluate(inp(**kw), H)]


class Rules(unittest.TestCase):
    def test_battery_stuck_at_70(self):  # PV 3 kW, load 0.9 kW: 2.1 kW surplus that the battery does not take
        self.assertEqual(rules(pv=[3000.0] * 190), ["stuck_battery"])

    def test_snow_no_pv_is_not_stuck(self):  # flat SoC with load but (almost) no PV: nothing to charge with
        self.assertEqual(rules(pv=[150.0] * 190, load=[900.0] * 190), [])

    def test_small_surplus_is_not_stuck(self):
        self.assertEqual(rules(pv=[1500.0] * 190, load=[900.0] * 190), [])  # only 600 W surplus

    def test_short_spike_is_not_stuck(self):
        pv = [200.0] * 190
        pv[50] = pv[51] = 5000.0  # 2 samples above the threshold
        self.assertEqual(rules(pv=pv), [])
        pv[52] = 5000.0
        self.assertEqual(rules(pv=pv), ["stuck_battery"])

    def test_moving_battery_is_fine(self):
        s = [(NOW - 18 * 3600 + k * 340, 20 + k % 60) for k in range(190)]
        self.assertEqual(rules(series=s, battery=[800.0] * 190), [])

    def test_flat_at_floor_is_normal(self):  # real fleet cases: battery idle at its floor
        s = [(NOW - 18 * 3600 + k * 340, 15) for k in range(190)]
        self.assertEqual(rules(series=s, soc_now=15, bms_soc=15), [])

    def test_full_battery_is_normal(self):
        s = [(NOW - 18 * 3600 + k * 340, 100) for k in range(190)]
        self.assertEqual(rules(series=s, soc_now=100, bms_soc=100), [])

    def test_no_load_no_pv_is_not_flagged(self):
        self.assertEqual(rules(pv=[0.0] * 190, load=[20.0] * 190), [])

    def test_short_window_is_not_flagged_as_stuck(self):
        s = [(NOW - 3 * 3600 + k * 340, 70) for k in range(30)]
        self.assertNotIn("stuck_battery", rules(series=s))

    def test_offline_long(self):
        self.assertEqual(rules(online=False, collection_time=NOW - 30 * 3600), ["offline"])

    def test_offline_short_is_tolerated(self):
        self.assertEqual(rules(online=False, collection_time=NOW - 3 * 3600), [])

    def test_stale(self):
        self.assertEqual(rules(collection_time=NOW - 3 * 3600), ["stale_data"])

    def test_commands_streak(self):
        self.assertIn("commands", rules(busy_streak=2, series=[(NOW - 18 * 3600 + k * 340, 20 + k % 60) for k in range(190)]))
        self.assertNotIn("commands", rules(busy_streak=1))

    def test_soc_mismatch(self):
        s = [(NOW - 18 * 3600 + k * 340, 20 + k % 60) for k in range(190)]
        self.assertEqual(rules(series=s, battery=[800.0] * 190, soc_now=50, bms_soc=30), ["soc_mismatch"])

    def test_no_history(self):
        self.assertEqual(rules(series=[]), ["no_data"])

    def test_station_status(self):
        s = [(NOW - 18 * 3600 + k * 340, 20 + k % 60) for k in range(190)]
        self.assertEqual(rules(series=s, battery=[800.0] * 190, station_status="PARTIAL_OFFLINE"), ["station_status"])


class BelowTarget(unittest.TestCase):
    T0 = NOW - 18 * 3600

    def falling(self, start=25, end=4):  # real case: SoC sinks steadily although grid charging is on
        n = 190
        return [(self.T0 + k * 340, start - (start - end) * k // (n - 1)) for k in range(n)]

    def r(self, series, **kw):
        return rules(series=series, battery=[40.0] * 190, targets=[[self.T0 - 3600, 25]], **kw)

    def test_not_recharging_for_many_hours_is_reported(self):
        self.assertIn("below_target", self.r(self.falling()))

    def test_detail_names_target_and_duration(self):
        found = health.evaluate(inp(series=self.falling(), battery=[40.0] * 190, targets=[[self.T0 - 3600, 25]]), H)
        text = dict(found)["below_target"]
        self.assertIn("25", text)
        self.assertIn("4", text)

    def test_recovering_battery_is_fine(self):
        s = self.falling()
        self.assertNotIn("below_target", rules(series=s, battery=[-2400.0] * 190, targets=[[self.T0 - 3600, 25]]))

    def test_soc_at_target_is_fine(self):
        s = [(self.T0 + k * 340, 25) for k in range(190)]
        self.assertNotIn("below_target", self.r(s))

    def test_short_dip_is_fine(self):  # below target for only about 2 h at the end
        s = [(self.T0 + k * 340, 25 if k < 170 else 15) for k in range(190)]
        self.assertNotIn("below_target", self.r(s))

    def test_without_target_log_the_floor_is_used(self):
        s = [(self.T0 + k * 340, 8) for k in range(190)]  # floor 15 -> 8 <= 12
        self.assertIn("below_target", rules(series=s, battery=[40.0] * 190, targets=[]))

    def test_hours_helper(self):
        s = [(self.T0 + k * 3600, 30 if k < 6 else 10) for k in range(12)]
        self.assertEqual(health.below_target_hours(s, [[self.T0, 25]], 15, 3), 5.0)


class Connection(unittest.TestCase):
    def moving(self, drop=()):
        return [(NOW - 18 * 3600 + k * 340, 20 + k % 60) for k in range(190) if k not in drop]

    def r(self, series):
        return rules(series=series, battery=[800.0] * 190)

    def test_complete_data_is_fine(self):
        self.assertEqual(self.r(self.moving()), [])

    def test_a_few_missing_points_are_fine(self):
        self.assertEqual(self.r(self.moving(drop={10, 11, 50})), [])

    def test_one_long_gap(self):  # 12 missing points of 340 s = about 68 min
        self.assertEqual(self.r(self.moving(drop=set(range(60, 72)))), ["unstable_connection"])

    def test_alternating_missing_points_are_tolerated(self):  # reporting every ~11 instead of ~6 min is still fine
        s = [p for k, p in enumerate(self.moving()) if not (40 <= k < 140 and k % 2 == 0)]
        self.assertEqual(self.r(s), [])

    def test_data_ends_long_before_now(self):
        self.assertIn("unstable_connection", self.r(self.moving()[:150]))

    def test_gap_stats_values(self):
        share, longest = health.gap_stats(self.moving(), NOW, 18)
        self.assertEqual((share, longest <= 700), (0.0, True))


class QuietHoursAndSwitches(unittest.TestCase):
    def local(self, y, mo, d, h, mi=0):
        import datetime
        return datetime.datetime(y, mo, d, h, mi).timestamp()

    def test_overlap_inside_window(self):  # 21:56 -> 06:00 is completely inside 21:00-07:00
        a, b = self.local(2026, 11, 14, 21, 56), self.local(2026, 11, 15, 6, 0)
        self.assertEqual(health.quiet_overlap_s(a, b, ["21:00", "07:00"]), b - a)

    def test_overlap_partly_outside(self):  # 20:00 -> 22:00: only the last hour is quiet
        a, b = self.local(2026, 11, 14, 20), self.local(2026, 11, 14, 22)
        self.assertEqual(health.quiet_overlap_s(a, b, ["21:00", "07:00"]), 3600)

    def test_no_quiet_window(self):
        self.assertEqual(health.quiet_overlap_s(0, 10 ** 6, None), 0)

    def test_nightly_wifi_off_is_not_a_connection_problem(self):
        now = self.local(2026, 11, 15, 12)
        start = now - 18 * 3600
        gap_a, gap_b = self.local(2026, 11, 14, 21, 56), self.local(2026, 11, 15, 6, 0)
        series = [(t, 50) for t in range(int(start), int(now), 340) if not gap_a <= t < gap_b]
        self.assertGreater(health.gap_stats(series, now, 18)[1], 3600)               # without quiet hours: flagged
        self.assertLess(health.gap_stats(series, now, 18, ["21:00", "07:00"])[1], 1800)  # with quiet hours: fine

    def test_daytime_gap_still_counts_with_quiet_hours(self):
        now = self.local(2026, 11, 15, 18)
        series = [(t, 50) for t in range(int(now - 18 * 3600), int(now), 340)
                  if not self.local(2026, 11, 15, 10) <= t < self.local(2026, 11, 15, 13)]
        self.assertGreaterEqual(health.gap_stats(series, now, 18, ["21:00", "07:00"])[1], 3 * 3600 - 400)

    def test_disabled_rules_are_dropped(self):
        i = inp(series=[(NOW - 18 * 3600 + k * 340, 20 + k % 60) for k in range(190)], battery=[800.0] * 190, station_status="PARTIAL_OFFLINE")
        self.assertEqual([r for r, _ in health.evaluate(i, H)], ["station_status"])
        self.assertEqual(health.evaluate(i, {**H, "disabled_rules": ["station_status"]}), [])


class ChargeCap(unittest.TestCase):
    """Battery stays below 99 % although PV delivers a surplus (real case: stuck at 79 % while feeding in)."""

    def ts(self, d, h, m=0):
        import datetime
        return datetime.datetime(2026, 11, d, h, m).timestamp()

    def day(self, d, soc=79, charge=-20.0, pv=6000.0, load=1000.0, minutes=60):
        t0 = self.ts(d, 12)
        return [(t0 + k * 340, soc, pv, load, charge) for k in range(minutes * 60 // 340)]

    def test_capped_phase_is_found(self):
        ev = health.charge_cap_events(self.day(28))
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0][0], "2026-11-28")
        self.assertEqual(ev[0][1], 79)

    def test_battery_that_charges_is_fine(self):
        pts = self.day(28, charge=-4500.0)
        pts = [(t, 60 + k // 3, pv, ld, b) for k, (t, _, pv, ld, b) in enumerate(pts)]  # SoC rises: no plateau
        self.assertEqual(health.charge_cap_events(pts), [])
        self.assertEqual(health.charge_cap_events(self.day(28, charge=-4500.0)), [])  # flat SoC but takes the surplus

    def test_full_battery_is_fine(self):
        self.assertEqual(health.charge_cap_events(self.day(28, soc=99)), [])
        self.assertEqual(health.charge_cap_events(self.day(28, soc=100)), [])

    def test_no_surplus_is_fine(self):
        self.assertEqual(health.charge_cap_events(self.day(28, pv=1200.0, load=1100.0)), [])

    def test_too_short(self):
        self.assertEqual(health.charge_cap_events(self.day(28, minutes=20)), [])

    def test_load_spikes_do_not_break_it(self):
        pts = self.day(28)
        pts = [(t, s, pv, 9000.0 if k % 5 == 2 else ld, 300.0 if k % 5 == 2 else b) for k, (t, s, pv, ld, b) in enumerate(pts)]
        self.assertEqual(len(health.charge_cap_events(pts)), 1)

    def test_data_gap_splits_phases(self):
        a = self.day(28, minutes=20)
        b = [(t + 3 * 3600, s, pv, ld, bb) for t, s, pv, ld, bb in a]
        self.assertEqual(health.charge_cap_events(a + b), [])

    def test_rule_needs_two_days(self):
        now = self.ts(30, 6)
        one = [["2026-11-28", 79, 44.0]]
        two = one + [["2026-11-14", 91, 60.0], ["2026-11-27", 80, 50.0]]
        self.assertNotIn("charge_cap", [r for r, _ in health.evaluate(inp(now=now, cap_events=one, battery=[800.0] * 190, series=[(now - 18 * 3600 + k * 340, 20 + k % 60) for k in range(190)]), H)])
        found = health.evaluate(inp(now=now, cap_events=two, battery=[800.0] * 190, series=[(now - 18 * 3600 + k * 340, 20 + k % 60) for k in range(190)]), H)
        self.assertIn("charge_cap", [r for r, _ in found])
        detail = dict(found)["charge_cap"]
        self.assertIn("28.11.", detail)
        self.assertNotIn("14.11.", detail)  # older than the 7-day window

    def test_rule_can_be_disabled(self):
        now = self.ts(30, 6)
        ev = [["2026-11-28", 79, 44.0], ["2026-11-27", 79, 44.0]]
        s = [(now - 18 * 3600 + k * 340, 20 + k % 60) for k in range(190)]
        self.assertEqual(health.evaluate(inp(now=now, cap_events=ev, battery=[800.0] * 190, series=s), {**H, "disabled_rules": ["charge_cap"]}), [])

    def test_report_lists_the_rule(self):
        meta = {"time": "x", "units": 1, "stations": 1, "health": H, "lang": "de"}
        self.assertIn("PV-Überschuss", health.render([], meta, {}, "2026-11-30"))


class AlertsAndVoltage(unittest.TestCase):
    MOVING = [(NOW - 18 * 3600 + k * 340, 20 + k % 60) for k in range(190)]
    ALERT = {"name": "F56 DC_VoltLow_Fault", "level": 2, "since": "27.10. 16:39"}

    def r(self, **kw):
        return rules(series=self.MOVING, battery=[800.0] * 190, **kw)

    def test_active_alert_is_reported_with_name(self):
        found = health.evaluate(inp(series=self.MOVING, battery=[800.0] * 190, alerts=[self.ALERT]), H)
        self.assertEqual([r for r, _ in found], ["active_alert"])
        self.assertIn("F56 DC_VoltLow_Fault", found[0][1])

    def test_disconnected_battery_fault_voltage_and_frozen_soc(self):  # real case: 7.5 V, F56, SoC frozen at 80 %
        self.assertEqual(set(self.r(alerts=[self.ALERT], battery_voltage=7.5, device_state=2)), {"active_alert", "battery_voltage"})

    def test_alarm_state_without_alert_list(self):
        self.assertEqual(self.r(device_state=2), ["device_state"])

    def test_normal_state_and_voltage(self):
        self.assertEqual(self.r(device_state=1, battery_voltage=51.2, alerts=[]), [])

    def test_low_battery_voltage_alone(self):
        self.assertEqual(self.r(battery_voltage=7.5), ["battery_voltage"])

    def test_alerts_ignored_when_offline(self):
        self.assertEqual(rules(online=False, collection_time=NOW - 30 * 3600, alerts=[self.ALERT]), ["offline"])


class Languages(unittest.TestCase):
    def test_every_german_text_has_an_english_one(self):
        self.assertEqual(set(health.T["de"]), set(health.T["en"]))
        self.assertEqual(set(health.T["de"]["rules"]), set(health.T["en"]["rules"]))

    def test_detail_language(self):
        de = health.evaluate(inp(pv=[3000.0] * 190), H)[0][1]
        en = health.evaluate(inp(pv=[3000.0] * 190), H, "en")[0][1]
        self.assertIn("konstant", de)
        self.assertIn("constant", en)

    def test_render_english(self):
        entries = [{"station": "S", "station_id": "1", "sn": "x", "findings": [
            {"rule": "stuck_battery", "detail": "d", "since": "2026-10-22", "acked": False, "note": ""}]}]
        meta = {"time": "t", "units": 1, "stations": 1, "health": H, "lang": "en", "new": [], "no_inverter": []}
        text = health.render(entries, meta, {}, "2026-10-22")
        self.assertIn("# Deye station health report", text)
        self.assertIn("Battery not moving", text)
        self.assertNotIn("Offen", text)

    def test_unknown_language_falls_back_to_german(self):
        self.assertIs(health.tr("fr"), health.T["de"])


class Acks(unittest.TestCase):
    ACKS = {"1": {"reason": "ok", "rules": ["stuck_battery"], "until": None}, "2": {"reason": "hold", "rules": "all", "until": "2026-10-25"}}

    def test_rule_specific(self):
        self.assertTrue(health.ack_for(self.ACKS, "1", "stuck_battery", "2026-10-22")[0])
        self.assertFalse(health.ack_for(self.ACKS, "1", "offline", "2026-10-22")[0])

    def test_expiry(self):
        self.assertTrue(health.ack_for(self.ACKS, "2", "offline", "2026-10-25")[0])
        acked, note = health.ack_for(self.ACKS, "2", "offline", "2026-10-26")
        self.assertFalse(acked)
        self.assertIn("abgelaufen", note)

    def test_unknown_station(self):
        self.assertEqual(health.ack_for(self.ACKS, "9", "offline", "2026-10-22"), (False, ""))


if __name__ == "__main__":
    unittest.main()
