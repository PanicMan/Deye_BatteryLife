import unittest
import logic

ZONE, MINROW = ["00:00", "06:00"], 30
REG = ["01:00", "05:00", "09:00", "13:00", "17:00", "21:00"]


class DecideSoc(unittest.TestCase):
    def d(self, cur, mx, user_min=15, cap=50):
        return logic.decide_soc(cur, mx, user_min, cap, 85, 95, 5)[0]

    def test_raise_when_not_full_enough(self):
        self.assertEqual(self.d(15, 70), 20)
        self.assertEqual(self.d(15, 84), 20)

    def test_keep_between_thresholds(self):
        self.assertEqual(self.d(20, 85), 20)
        self.assertEqual(self.d(20, 94), 20)

    def test_lower_when_full(self):
        self.assertEqual(self.d(25, 95), 20)
        self.assertEqual(self.d(25, 100), 20)

    def test_limits(self):
        self.assertEqual(self.d(15, 100), 15)   # user minimum
        self.assertEqual(self.d(50, 10), 50)    # cap
        self.assertEqual(self.d(48, 10), 50)    # clamped to cap, not 53
        self.assertEqual(self.d(10, 90, user_min=15), 15)  # below user minimum is pulled up
        self.assertEqual(self.d(25, 90, cap=20), 20)       # above cap is pulled down


class GridCharge(unittest.TestCase):
    def p(self, times):
        return logic.plan_grid_charge(times, ZONE, MINROW)[0]

    def test_regular_table(self):
        self.assertEqual(self.p(REG), [True, False, False, False, False, False])

    def test_odd_times_zero_length_rows(self):  # real fleet table: night row at 00:00, zero-length rows
        self.assertEqual(self.p(["04:00", "00:00", "03:55", "03:55", "03:55", "03:55"]), [False, True, False, False, False, False])

    def test_rotated_table(self):  # real fleet table: rotated row order
        self.assertEqual(self.p(["09:00", "13:00", "17:00", "21:00", "01:00", "05:00"]), [False] * 4 + [True, False])

    def test_row_starting_at_midnight(self):  # real fleet tables: first row starts at midnight
        self.assertEqual(self.p(["00:00", "05:00", "09:00", "13:00", "17:00", "21:00"])[0], True)
        self.assertEqual(self.p(["00:00", "06:00", "09:00", "13:00", "17:00", "21:00"])[0], True)

    def test_irregular_chaotic_table_is_left_alone(self):  # real fleet table: rows overlap
        flags, note = logic.plan_grid_charge(["00:00", "23:55", "00:00", "13:00", "17:00", "21:00"], ZONE, MINROW)
        self.assertIsNone(flags)
        self.assertIn("irregular", note)

    def test_no_night_row(self):  # real fleet table: only daytime rows
        flags, note = logic.plan_grid_charge(["03:00", "07:00", "09:00", "12:00", "16:00", "23:00"], ZONE, MINROW)
        self.assertIsNone(flags)
        self.assertIn("no row inside", note)

    def test_all_equal_times_invalid(self):
        self.assertIsNone(self.p(["01:00"] * 6))


class GridChargeAll(unittest.TestCase):
    def test_all_rows_on_for_any_table(self):  # also for tables that cannot be interpreted
        for times in (REG, ["04:00", "00:00", "03:55", "03:55", "03:55", "03:55"], ["00:00", "23:55", "00:00", "13:00", "17:00", "21:00"],
                      ["03:00", "07:00", "09:00", "12:00", "16:00", "23:00"]):
            self.assertEqual(logic.plan_grid_charge(times, ZONE, MINROW, "all"), ([True] * 6, ""))

    def test_night_is_still_the_default_of_the_function(self):
        self.assertEqual(logic.plan_grid_charge(REG, ZONE, MINROW)[0], [True, False, False, False, False, False])


class Build(unittest.TestCase):
    ITEMS = [{"time": t, "power": 10000, "voltage": 49, "soc": 15, "enableGridCharge": True,
              "enableGeneration": False, "enableSell": False} for t in REG]

    def test_flags_and_soc(self):
        new = logic.build_items(self.ITEMS, 20, [True] + [False] * 5)
        self.assertEqual([i["soc"] for i in new], [20] * 6)
        self.assertEqual([i["enableGridCharge"] for i in new], [True] + [False] * 5)
        self.assertEqual([i["time"] for i in new], REG)

    def test_flags_none_keeps_existing(self):
        new = logic.build_items(self.ITEMS, 20, None)
        self.assertTrue(all(i["enableGridCharge"] for i in new))

    def test_same_table(self):
        self.assertTrue(logic.same_table(self.ITEMS, logic.build_items(self.ITEMS, 15, None)))
        self.assertFalse(logic.same_table(self.ITEMS, logic.build_items(self.ITEMS, 20, None)))


class Ignored(unittest.TestCase):
    UNITS = [{"station_id": "1", "sn": "A"}, {"station_id": "1", "sn": "B"}, {"station_id": "2", "sn": "C"}]

    def test_ignored_device_disappears_but_station_is_marked(self):
        kept, stations, missing = logic.apply_ignored(self.UNITS, {"B": "no battery"})
        self.assertEqual([u["sn"] for u in kept], ["A", "C"])
        self.assertEqual(stations, {"1"})
        self.assertEqual(missing, [])

    def test_unknown_serial_is_reported(self):
        self.assertEqual(logic.apply_ignored(self.UNITS, {"Z": "gone"})[2], ["Z"])

    def test_nothing_ignored(self):
        kept, stations, missing = logic.apply_ignored(self.UNITS, {})
        self.assertEqual((len(kept), stations, missing), (3, set(), []))


class FaultGuard(unittest.TestCase):
    F56 = {"name": "F56 DC_VoltLow_Fault", "level": 2}

    def test_serious_alert_blocks(self):
        self.assertIn("F56", logic.fault_reason([self.F56], 51.0, 40, 2))

    def test_minor_alert_does_not_block(self):
        self.assertEqual(logic.fault_reason([{"name": "grid warning", "level": 1}], 51.0, 40, 2), "")

    def test_low_voltage_blocks_even_without_alert(self):
        self.assertIn("7.5 V", logic.fault_reason([], 7.5, 40, 2))

    def test_healthy_station(self):
        self.assertEqual(logic.fault_reason([], 52.3, 40, 2), "")
        self.assertEqual(logic.fault_reason([], None, 40, 2), "")





class BuildItemsPayload(unittest.TestCase):
    def test_voltage_is_not_sent_and_not_compared(self):
        items = NormalizePV.rows(None, 10000, 49)
        new = logic.build_items(items, 35, None)
        self.assertTrue(all("voltage" not in i for i in new))
        self.assertEqual({k for k in new[0]}, {"time", "power", "soc", "enableGridCharge", "enableGeneration", "enableSell"})
        read_back = [{**i, "voltage": 490} for i in new]  # the cloud adds / rescales the voltage when reading
        self.assertTrue(logic.same_table(new, read_back))


class NormalizePV(unittest.TestCase):
    def rows(self, p, v, n=6):
        return [{"time": "%02d:00" % (i * 4 + 1), "power": p, "voltage": v, "soc": 30, "enableGridCharge": True,
                 "enableGeneration": False, "enableSell": False} for i in range(n)]

    def test_old_units_pass_unchanged(self):
        out, how = logic.normalize_pv(self.rows(12000, 49))
        self.assertEqual((how, out[0]["power"], out[0]["voltage"]), ("as-is", 12000, 49))

    def test_x10_is_rescaled_with_known_values(self):
        out, how = logic.normalize_pv(self.rows(100000, 490), [[10000, 49]] * 6)
        self.assertEqual((how, out[0]["power"], out[0]["voltage"]), ("rescaled", 10000, 49))

    def test_x10_without_known_values(self):
        out, how = logic.normalize_pv(self.rows(150000, 490))
        self.assertEqual((how, out[0]["power"], out[0]["voltage"]), ("rescaled", 15000, 49))

    def test_garbled_x100_is_restored_from_known(self):
        out, how = logic.normalize_pv(self.rows(344640, 4900), [[10000, 49]] * 6)
        self.assertEqual((how, out[0]["power"], out[0]["voltage"]), ("restored", 10000, 49))

    def test_garbled_without_known_values_is_refused(self):
        with self.assertRaises(ValueError):
            logic.normalize_pv(self.rows(344640, 4900))

    def test_other_fields_stay(self):
        out, _ = logic.normalize_pv(self.rows(100000, 490), [[10000, 49]] * 6)
        self.assertEqual((out[2]["time"], out[2]["soc"], out[2]["enableGridCharge"]), ("09:00", 30, True))

    def test_written_table_reads_back_equal(self):
        """What we write (old units) comes back x10 and must compare equal after normalising."""
        written = self.rows(10000, 49)
        back, _ = logic.normalize_pv(self.rows(100000, 490), [[10000, 49]] * 6)
        self.assertTrue(logic.same_table(written, back))


if __name__ == "__main__":
    unittest.main(verbosity=1)
