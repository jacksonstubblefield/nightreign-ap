import unittest

from worlds.nightreign.hub_transitions import HubTransitions


def _edges(readings: list) -> list:
    """(entered_hub, entered_expedition) after each reading, one tick per second."""
    hub = HubTransitions()
    result = []
    for now, in_hub in enumerate(readings):
        hub.update(in_hub, float(now))
        result.append((hub.entered_hub, hub.entered_expedition))
    return result


class TestEdges(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(_edges([True, False, False, True, True]), [
            (False, False), (False, True), (False, False), (True, False), (False, False),
        ])

    def test_first_reading_is_not_an_edge(self):
        # Attaching mid-Expedition or in the hub: no known state to leave.
        self.assertEqual(_edges([False]), [(False, False)])
        self.assertEqual(_edges([True]), [(False, False)])
        self.assertEqual(_edges([None, None, False]), [(False, False)] * 3)

    def test_none_is_ignored(self):
        # A scene transition reads None for a tick or two; the edge lands on the next readable tick.
        self.assertEqual(_edges([True, None, None, False, None, True]), [
            (False, False), (False, False), (False, False), (False, True),
            (False, False), (True, False),
        ])

    def test_none_keeps_last_known_state(self):
        hub = HubTransitions()
        hub.update(False, 0.0)
        hub.update(None, 1.0)
        self.assertIs(hub.in_hub, False)

    def test_edge_lasts_one_tick(self):
        hub = HubTransitions()
        hub.update(True, 0.0)
        hub.update(False, 1.0)
        self.assertTrue(hub.entered_expedition)
        hub.update(None, 2.0)
        self.assertFalse(hub.entered_expedition)

    def test_reset_forgets_state(self):
        hub = HubTransitions()
        hub.update(True, 0.0)
        hub.reset()
        hub.update(False, 1.0)
        self.assertFalse(hub.entered_expedition)
        self.assertIsNone(hub.seconds_in_hub(1.0))
        self.assertEqual(hub.seconds_in_expedition(1.0), 0.0)


class TestTimers(unittest.TestCase):
    def test_nothing_known(self):
        hub = HubTransitions()
        self.assertIsNone(hub.seconds_in_hub(5.0))
        self.assertIsNone(hub.seconds_in_expedition(5.0))
        self.assertFalse(hub.hub_settled(5.0, 0))
        self.assertFalse(hub.expedition_settled(5.0, 0))

    def test_expedition_timer_starts_on_entry(self):
        hub = HubTransitions()
        hub.update(True, 0.0)
        hub.update(False, 10.0)
        hub.update(False, 25.0)
        self.assertEqual(hub.seconds_in_expedition(25.0), 15.0)
        self.assertIsNone(hub.seconds_in_hub(25.0))
        self.assertFalse(hub.expedition_settled(39.9, 30))
        self.assertTrue(hub.expedition_settled(40.0, 30))

    def test_hub_timer_starts_on_first_reading(self):
        hub = HubTransitions()
        hub.update(None, 0.0)
        hub.update(True, 3.0)
        self.assertEqual(hub.seconds_in_hub(3.0), 0.0)
        self.assertFalse(hub.hub_settled(7.9, 5))
        self.assertTrue(hub.hub_settled(8.0, 5))

    def test_none_does_not_restart_expedition_timer(self):
        hub = HubTransitions()
        hub.update(False, 0.0)
        hub.update(None, 5.0)
        self.assertEqual(hub.seconds_in_expedition(5.0), 5.0)
        hub.update(False, 6.0)
        self.assertEqual(hub.seconds_in_expedition(6.0), 6.0)

    def test_none_restarts_hub_timer(self):
        # An unreadable tick in the hub may be a load, which the hub settle margin must clear.
        hub = HubTransitions()
        hub.update(True, 0.0)
        hub.update(None, 10.0)
        self.assertFalse(hub.hub_settled(10.0, 5))
        self.assertIs(hub.in_hub, True)
        hub.update(True, 11.0)
        self.assertFalse(hub.hub_settled(15.9, 5))
        self.assertTrue(hub.hub_settled(16.0, 5))

    def test_none_does_not_end_the_hub_stay_edge_wise(self):
        hub = HubTransitions()
        hub.update(True, 0.0)
        hub.update(None, 1.0)
        hub.update(True, 2.0)
        self.assertFalse(hub.entered_hub)

    def test_each_visit_gets_its_own_window(self):
        hub = HubTransitions()
        hub.update(True, 0.0)
        hub.update(False, 100.0)
        hub.update(True, 200.0)
        self.assertFalse(hub.hub_settled(204.0, 5))
        self.assertTrue(hub.hub_settled(205.0, 5))
        hub.update(False, 300.0)
        self.assertEqual(hub.seconds_in_expedition(310.0), 10.0)
        self.assertFalse(hub.hub_settled(310.0, 5))


if __name__ == "__main__":
    unittest.main()
