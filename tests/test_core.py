import unittest
from types import SimpleNamespace as NS

from docklab.core import Monitor, Reading, classify, range_reading
from docklab.replay import COLUMNS, FEATURES, demo, replay


class DecisionTest(unittest.TestCase):
    def test_demo(self):
        self.assertEqual([r[3] for r in demo()], ["undocked", "nearby", "docked", "conflict", "unknown"])

    def test_contact_needs_two_other_signals(self):
        self.assertEqual(classify(.14, True, True), "docked")
        self.assertEqual(classify(.141, True, True), "conflict")
        self.assertEqual(classify(.1, False, True), "conflict")
        self.assertEqual(classify(.1, False, False), "undocked")
        self.assertEqual(classify(.1, True, False), "nearby")

    def test_missing_and_corrupt(self):
        for bad in (None, -1, 0, True, "0.1", float("inf"), float("nan")):
            self.assertEqual(classify(bad, True, True), "unknown")
        self.assertEqual(classify(.08, None, True), "unknown")
        self.assertEqual(classify(.08, True, "OFF"), "unknown")

    def test_range(self):
        msg = NS(header=NS(stamp=NS(sec=2, nanosec=5)), range=.08, min_range=.02, max_range=2.)
        self.assertEqual(range_reading(msg), Reading(2_000_000_005, .08))
        for value in (.01, 2.2, float("nan"), -float("inf")):
            msg.range = value
            self.assertIsNone(range_reading(msg).value)
        msg.range = msg.max_range = msg.min_range
        self.assertIsNone(range_reading(msg).value)


class MonitorTest(unittest.TestCase):
    def setUp(self):
        self.m = Monitor()
        self.t = 9_000_000_000
        self.m.update("distance", Reading(self.t, .08))
        self.m.update("marker", Reading(self.t, True))
        self.m.heartbeat(b"ON", False, 20.)

    def test_clock_domains(self):
        self.assertEqual(self.m.status(self.t, 20.), "docked")
        self.assertEqual(self.m.status(self.t + 500_000_001, 20.), "unknown")
        self.assertEqual(self.m.status(self.t - 1, 20.), "unknown")
        self.assertEqual(self.m.status(self.t, 21.51), "unknown")
        self.assertEqual(self.m.status(self.t, 19.), "unknown")

    def test_skew(self):
        self.m.update("marker", Reading(self.t + 150_000_000, True))
        self.assertEqual(self.m.status(self.t + 200_000_000, 20.), "docked")
        self.m.update("marker", Reading(self.t + 150_000_001, True))
        self.assertEqual(self.m.status(self.t + 200_000_000, 20.), "unknown")

    def test_invalid_clears_and_older_packets_do_not_resurrect(self):
        self.m.update("distance", Reading(self.t + 1, None))
        self.m.update("distance", Reading(self.t, .08))
        self.assertEqual(self.m.status(self.t + 2, 20.), "unknown")
        self.m.update("distance", Reading(self.t + 2, .08))
        self.assertEqual(self.m.status(self.t + 2, 20.), "docked")

    def test_heartbeat(self):
        self.assertEqual(Monitor().status(self.t, 20.), "unknown")
        self.m.heartbeat(b"ON", True, 20.)
        self.assertEqual(self.m.status(self.t, 20.), "unknown")
        self.m.heartbeat(b"OFF", False, 20.)
        self.assertEqual(self.m.status(self.t, 20.), "nearby")
        self.m.heartbeat(b"1", False, 20.)
        self.assertEqual(self.m.status(self.t, 20.), "unknown")


class ReplayTest(unittest.TestCase):
    def row(self, ep=0, frame=0, t=0., values=(.08, 1, 1)):
        return dict(zip(COLUMNS, (ep, frame, t, values)))

    def test_named_features_and_episode_reset(self):
        rows = [self.row(2, 50, 2., [1, 0, .08]), self.row(3, 0, 0., [1, 1, .08])]
        names = [FEATURES[1], FEATURES[2], FEATURES[0]]
        self.assertEqual([r[3] for r in replay(rows, names)], ["nearby", "docked"])

    def test_unknown_encoding(self):
        self.assertEqual(next(replay([self.row(values=(.1, 1, -1))], FEATURES))[3], "unknown")

    def test_reject_wrong_schema(self):
        for names in (["motor"], list(FEATURES) * 2, list(FEATURES) + ["extra"]):
            with self.assertRaises(ValueError):
                list(replay([self.row()], names))

    def test_order(self):
        for bad in (self.row(1), self.row(2, 3, 2.), self.row(2, 4, .5), self.row(t=float("nan"))):
            with self.assertRaises(ValueError):
                list(replay([self.row(2, 3, 1.), bad], FEATURES))
