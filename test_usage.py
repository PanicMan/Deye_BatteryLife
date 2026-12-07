import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent / "tools"))
import batterylife as b
import deye_api
import mailer
import usage


class Counter(unittest.TestCase):
    def test_calls_are_counted_per_endpoint(self):
        before = deye_api.snapshot()
        with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
            for path in ("/v1.0/device/latest", "/v1.0/device/historyRaw?x=1", "/v1.0/device/latest"):
                with self.assertRaises(OSError):
                    deye_api.call(path, {}, "t")
            with self.assertRaises(OSError):
                deye_api.get("/v1.0/order/12345678", "t")
        now = deye_api.snapshot()
        diff = {k: now[k] - before.get(k, 0) for k in now if now[k] != before.get(k, 0)}
        self.assertEqual(diff, {"/v1.0/device/latest": 2, "/v1.0/device/historyRaw": 1, "/v1.0/order/{id}": 1})


class Accounting(unittest.TestCase):
    def test_add_and_prune(self):
        data = usage.add({}, {"a": 3, "b": 2}, "2026-12-01")
        usage.add(data, {"a": 1}, "2026-12-01")
        self.assertEqual(data["2026-12-01"], {"total": 6, "by": {"a": 4, "b": 2}})
        usage.add(data, {"a": 1}, "2027-03-01")
        self.assertNotIn("2026-12-01", data)

    def test_projection_needs_three_full_days(self):
        data = {"2026-12-01": {"total": 2000, "by": {}}, "2026-12-02": {"total": 2000, "by": {}}, "2026-12-03": {"total": 50, "by": {}}}
        self.assertEqual(usage.month_stats(data, "2026-12-03"), (4050, None, 2))
        data["2026-12-03"]["total"] = 2000
        used, proj, full = usage.month_stats(data, "2026-12-04")
        self.assertEqual((used, proj, full), (6000, 62000, 3))  # 2000 a day x 31 days

    def test_other_months_are_ignored(self):
        data = {"2026-11-30": {"total": 9999, "by": {}}, "2026-12-01": {"total": 100, "by": {}}}
        self.assertEqual(usage.month_stats(data, "2026-12-02")[0], 100)

    def test_note_and_warning(self):
        data = {"2026-12-0%d" % d: {"total": 2500, "by": {}} for d in (1, 2, 3)}
        text, warn = usage.note(data, "2026-12-04", 100000, 0.8)
        self.assertFalse(warn)                       # 2500 x 31 = 77.500 -> 78 %
        self.assertIn("77.500", text)
        text, warn = usage.note(data, "2026-12-04", 90000, 0.8)
        self.assertTrue(warn)                        # 86 % of 90.000
        self.assertTrue(text.startswith("ACHTUNG"))
        text, warn = usage.note({"2026-12-01": {"total": 10, "by": {}}}, "2026-12-02", 100000, 0.8, "en")
        self.assertFalse(warn)
        self.assertIn("projection after 3 complete days", text)

    def test_mail_gets_the_note(self):
        subject, body = mailer.build([], [], [], "REPORT", "de", True, ["NOTE-LINE"])
        self.assertTrue(body.startswith("NOTE-LINE"))
        self.assertIn("REPORT", body)


class IncrementalCap(unittest.TestCase):
    """cap_events fetches the whole window the first time and afterwards only the days since the last fetch."""
    CFG = {"retries": 1, "retry_pause_s": 0}
    H = {"cap_window_days": 7}

    def run_cap(self, now, prev):
        calls = []

        def fake(path, body, tok):
            calls.append((body["startTimestamp"], body["endTimestamp"]))
            return {"success": True, "dataList": []}
        with mock.patch.object(b.api, "call", side_effect=fake):
            events = b.cap_events("t", "SN", self.H, self.CFG, now, prev)
        return events, calls

    def ts(self, d, h=6):
        return int(dt.datetime(2026, 12, d, h).timestamp())

    def test_first_run_fetches_the_whole_window(self):
        _, calls = self.run_cap(self.ts(10), None)
        self.assertEqual(len(calls), 7)

    def test_next_day_fetches_two_days_and_keeps_older_events(self):
        prev = {"date": "2026-12-09", "events": [["2026-12-05", 79, 50.0], ["2026-12-09", 80, 40.0], ["2026-12-02", 79, 30.0]]}
        events, calls = self.run_cap(self.ts(10), prev)
        self.assertEqual(len(calls), 2)
        self.assertEqual([e[0] for e in events], ["2026-12-05"])  # 02.12. is out of the window, 09.12. is fetched again

    def test_gap_of_several_days_fetches_more(self):
        prev = {"date": "2026-12-06", "events": []}
        self.assertEqual(len(self.run_cap(self.ts(10), prev)[1]), 5)

    def test_long_gap_is_capped_at_the_window(self):
        prev = {"date": "2026-11-01", "events": [["2026-11-02", 79, 50.0]]}
        events, calls = self.run_cap(self.ts(10), prev)
        self.assertEqual((len(calls), events), (7, []))


class ReadTouUnits(unittest.TestCase):
    """read_tou hands out power/voltage in the units of the write API, also when the cloud returns them scaled."""
    CFG = {"retries": 1, "retry_pause_s": 0, "poll_tries": 1, "poll_pause_s": 0}

    def rows(self, p, v):
        return [{"time": "%02d:00" % (i * 4 + 1), "power": p, "voltage": v, "soc": 30, "enableGridCharge": True,
                 "enableGeneration": False, "enableSell": False} for i in range(6)]

    def read(self, root, items):
        import tempfile
        calls = {"readResult": {"success": True, "timeUseSettingItems": items, "touAction": "on"}}
        fake = lambda path, body, tok: {"success": True, "orderId": 1} if path.endswith("/read") else calls["readResult"]
        old = b.ROOT
        b.ROOT = root
        try:
            with mock.patch.object(b.api, "call", side_effect=fake):
                return b.read_tou("t", "SN1", self.CFG)
        finally:
            b.ROOT = old

    def test_garbled_read_is_restored_from_an_old_backup(self):
        import json, tempfile
        root = Path(tempfile.mkdtemp())
        (root / "backups" / "2026-12-02").mkdir(parents=True)
        (root / "backups" / "2026-12-02" / "SN1.json").write_text(json.dumps({"timeUseSettingItems": self.rows(12000, 49)}))
        (root / "backups" / "2026-12-06").mkdir()  # newer backup with garbled values is ignored
        (root / "backups" / "2026-12-06" / "SN1.json").write_text(json.dumps({"timeUseSettingItems": self.rows(544640, 4900)}))
        tou = b.read_tou if False else self.read(root, self.rows(544640, 4900))
        self.assertEqual((tou["timeUseSettingItems"][0]["power"], tou["timeUseSettingItems"][0]["voltage"]), (12000, 49))
        self.assertEqual(tou["timeUseSettingItemsRaw"][0]["power"], 544640)

    def test_plausible_read_is_kept_and_remembered(self):
        import json, tempfile
        root = Path(tempfile.mkdtemp())
        tou = self.read(root, self.rows(15000, 49))
        self.assertNotIn("timeUseSettingItemsRaw", tou)
        self.assertEqual(json.loads((root / "state" / "pv" / "SN1.json").read_text())[0], [15000, 49])
        # later the cloud returns x10: the remembered values win
        tou = self.read(root, self.rows(150000, 490))
        self.assertEqual(tou["timeUseSettingItems"][0]["power"], 15000)

    def test_unusable_read_without_history_is_skipped(self):
        import tempfile
        with self.assertRaises(b.Skip):
            self.read(Path(tempfile.mkdtemp()), self.rows(544640, 4900))


if __name__ == "__main__":
    unittest.main()
