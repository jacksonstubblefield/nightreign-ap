import json
import os
import tempfile
import unittest

from worlds.nightreign.run_state import RunState

# A run state file exactly as client.py wrote it before run_state.py existed (including the
# weak/strong reward counts that older clients persisted), so existing saves keep loading.
EXISTING_FILE = {
    "seed_name": "12345678901234567890",
    "slot_name": "Player1",
    "checked_locations": [9200001, 9200002, 9200150],
    "win_count": 3,
    "delivered_weapon_keys": [[0, 1], [4, 2]],
    "delivered_talisman_keys": [[1, 1]],
    "delivered_currency_keys": {
        "Murk": [[2, 1]],
        "Runes": [[3, 1], [7, 2]],
        "Sovereign Sigil": [],
    },
    "delivered_trap_keys": [[5, 3]],
    "weak_reward_counts": [["Tricephalos|Wylder", 2]],
    "strong_reward_counts": [],
    "events": [
        {"timestamp": "2026-11-20T18:00:00+00:00", "type": "win", "location": "Defeat Tricephalos"},
        {"timestamp": "2026-11-20T18:00:01+00:00", "type": "win_count", "win_count": 3},
    ],
}


class TestRunState(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.path = os.path.join(self._dir.name, "seed_slot.json")

    def _write(self, text: str) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def _read(self) -> dict:
        with open(self.path, "r", encoding="utf-8") as f:
            return json.load(f)

    def assertDefaults(self, state: RunState) -> None:
        self.assertEqual(state.checked_location_ids, set())
        self.assertEqual(state.win_count, 0)
        self.assertEqual(state.delivered_weapon_keys, set())
        self.assertEqual(state.delivered_talisman_keys, set())
        self.assertEqual(state.delivered_trap_keys, set())
        self.assertEqual(state.delivered_currency_keys,
                         {"Murk": set(), "Runes": set(), "Sovereign Sigil": set()})
        self.assertEqual(state.events, [])

    def test_round_trip(self) -> None:
        state = RunState(seed_name="seed", slot_name="slot")
        state.checked_location_ids |= {3, 1, 2}
        state.win_count = 7
        state.delivered_weapon_keys.add((4, 1))
        state.delivered_talisman_keys.add((0, 2))
        state.delivered_trap_keys.add((9, 1))
        state.delivered_currency_keys["Runes"].add((5, 1))
        state.events.append({"type": "win"})
        state.save(self.path)

        loaded = RunState.load(self.path, "seed", "slot")
        self.assertEqual(loaded, state)
        self.assertEqual(RunState.from_json(state.to_json()), state)

    def test_missing_file_gives_defaults(self) -> None:
        state = RunState.load(self.path, "seed", "slot")
        self.assertDefaults(state)
        self.assertEqual((state.seed_name, state.slot_name), ("seed", "slot"))
        self.assertFalse(os.path.exists(self.path))

    def test_corrupt_file_gives_defaults(self) -> None:
        for text in ("{not json", "", "[1, 2, 3]", '{"win_count": "lots"}',
                     '{"delivered_weapon_keys": [[1, 2, 3]]}', '{"events": 5}'):
            with self.subTest(text=text):
                self._write(text)
                with self.assertLogs("NightreignClient", "WARNING"):
                    state = RunState.load(self.path, "seed", "slot")
                self.assertDefaults(state)

    def test_corrupt_file_is_left_alone_until_saved(self) -> None:
        self._write("{not json")
        with self.assertLogs("NightreignClient", "WARNING"):
            RunState.load(self.path, "seed", "slot")
        with open(self.path, "r", encoding="utf-8") as f:
            self.assertEqual(f.read(), "{not json")

    def test_existing_file_still_loads(self) -> None:
        self._write(json.dumps(EXISTING_FILE, indent=2))
        state = RunState.load(self.path, "12345678901234567890", "Player1")
        self.assertEqual(state.checked_location_ids, {9200001, 9200002, 9200150})
        self.assertEqual(state.win_count, 3)
        self.assertEqual(state.delivered_weapon_keys, {(0, 1), (4, 2)})
        self.assertEqual(state.delivered_talisman_keys, {(1, 1)})
        self.assertEqual(state.delivered_trap_keys, {(5, 3)})
        self.assertEqual(state.delivered_currency_keys,
                         {"Murk": {(2, 1)}, "Runes": {(3, 1), (7, 2)}, "Sovereign Sigil": set()})
        self.assertEqual(state.events, EXISTING_FILE["events"])

    def test_existing_file_saves_back_in_the_same_format(self) -> None:
        # Every current field is written back unchanged; only the retired weak/strong counts go.
        self._write(json.dumps(EXISTING_FILE, indent=2))
        RunState.load(self.path, "12345678901234567890", "Player1").save(self.path)
        expected = {key: value for key, value in EXISTING_FILE.items()
                    if key not in ("weak_reward_counts", "strong_reward_counts")}
        saved = self._read()
        self.assertEqual(saved, expected)
        self.assertEqual(list(saved), list(expected))

    def test_older_file_without_newer_fields_loads(self) -> None:
        # Files from before currency/trap delivery existed have no keys for them.
        self._write(json.dumps({"seed_name": "s", "slot_name": "p", "checked_locations": [1],
                                "win_count": 1, "delivered_weapon_keys": [[0, 1]],
                                "delivered_talisman_keys": [], "events": []}))
        state = RunState.load(self.path, "s", "p")
        self.assertEqual(state.checked_location_ids, {1})
        self.assertEqual(state.delivered_weapon_keys, {(0, 1)})
        self.assertEqual(state.delivered_trap_keys, set())
        self.assertEqual(state.delivered_currency_keys["Runes"], set())

    def test_append_event_saves_state_and_keeps_earlier_events(self) -> None:
        self._write(json.dumps(EXISTING_FILE, indent=2))
        state = RunState.load(self.path, "12345678901234567890", "Player1")
        state.checked_location_ids.add(9200003)
        state.append_event(self.path, {"type": "check", "location": "Night 1 Clear"})

        saved = self._read()
        self.assertIn(9200003, saved["checked_locations"])
        self.assertEqual(saved["events"], EXISTING_FILE["events"]
                         + [{"type": "check", "location": "Night 1 Clear"}])
        self.assertEqual(RunState.load(self.path, "12345678901234567890", "Player1"), state)

    def test_caller_names_win_over_the_file(self) -> None:
        self._write(json.dumps(EXISTING_FILE))
        state = RunState.load(self.path, "seed", "slot")
        self.assertEqual((state.seed_name, state.slot_name), ("seed", "slot"))

    def test_unknown_currency_is_ignored(self) -> None:
        self._write(json.dumps({"delivered_currency_keys": {"Gold": [[1, 1]]}}))
        state = RunState.load(self.path)
        self.assertNotIn("Gold", state.delivered_currency_keys)
        self.assertEqual(state.delivered_currency_keys["Murk"], set())


if __name__ == "__main__":
    unittest.main()
