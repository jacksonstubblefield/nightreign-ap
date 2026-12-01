import unittest

from worlds.nightreign.Locations import BASE_ID, location_name_to_id

# Location ids are part of a generated seed: if one moves, an existing multiworld's client and
# server disagree about which check was sent. These pins were taken at commit 5895d266
# (2026-11-29), before the dropped Weak/Strong Reward tables were removed from Locations.py, and
# must never change. The extended kill-bonus tables (Bonus 6-10) sit *after* the old Weak/Strong
# range, so they are the ones a careless deletion would shift.
PINNED_IDS = {
    # first table, start of the layout
    "Defeat Tricephalos as Wylder": BASE_ID,
    "Win 1 Expedition": 3940198,
    "Win 50 Expeditions": 3940243,
    "Defeat Tricephalos as Wylder (Bonus 2)": 3940244,
    "Defeat Dreglord as Undertaker (Bonus 5)": 3940643,
    # last table before the reserved Weak/Strong range
    "Clear Night 2 vs Everdark Tricephalos": 3941424,
    "Clear Night 2 vs Everdark Balancers": 3941431,
    # extended kill-bonus tables (after the reserved range): first and last id of each
    "Defeat Tricephalos as Wylder (Bonus 6)": 3943412,
    "Defeat Dreglord as Undertaker (Bonus 10)": 3943911,
    "Defeat Tricephalos (Bonus 6)": 3943912,
    "Defeat Dreglord (Bonus 10)": 3943961,
    "Defeat Everdark Tricephalos as Wylder (Bonus 6)": 3943962,
    "Defeat Everdark Balancers as Undertaker (Bonus 10)": 3944361,
    "Defeat Everdark Tricephalos (Bonus 6)": 3944362,
    "Defeat Everdark Balancers (Bonus 10)": 3944401,
}

# Ids once used by the dropped Weak/Strong Reward checks. Kept reserved: never reassign them.
RETIRED_ID_RANGE = range(3941432, 3943412)


class TestLocationIds(unittest.TestCase):
    def test_pinned_ids_unchanged(self) -> None:
        for name, location_id in PINNED_IDS.items():
            with self.subTest(name=name):
                self.assertEqual(location_name_to_id[name], location_id)

    def test_retired_range_stays_unused(self) -> None:
        used = sorted(set(location_name_to_id.values()) & set(RETIRED_ID_RANGE))
        self.assertEqual(used[:5], [], "retired Weak/Strong Reward ids were reassigned")

    def test_ids_unique(self) -> None:
        ids = list(location_name_to_id.values())
        self.assertEqual(len(ids), len(set(ids)))
