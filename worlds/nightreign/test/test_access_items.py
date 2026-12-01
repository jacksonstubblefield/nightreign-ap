import unittest

from worlds.nightreign.game_data import (ACCESS_CHARACTERS, ACCESS_ITEM_EVENT_FLAGS,
                                         ACCESS_NIGHTLORDS, CHARACTER_ACCESS_EVENT_FLAGS,
                                         EVERDARK_NIGHTLORD_ENTRIES, EVERDARK_NIGHTLORDS,
                                         boss_access_item, character_access_item, missing_access,
                                         nightlord_entry)
from worlds.nightreign.Items import item_table


class TestAccessItemNames(unittest.TestCase):
    """The names are part of every existing seed (item names and ids), so they're pinned here as
    literals - the one place they're still written out by hand."""

    def test_boss_access_item(self) -> None:
        self.assertEqual(boss_access_item("Tricephalos"), "Tricephalos Access")
        self.assertEqual(boss_access_item("Fissure in the Fog", everdark=False),
                         "Fissure in the Fog Access")
        self.assertEqual(boss_access_item("Gaping Jaw", everdark=True), "Everdark Gaping Jaw Access")

    def test_character_access_item(self) -> None:
        self.assertEqual(character_access_item("Wylder"), "Wylder Character Access")

    def test_nightlord_entry(self) -> None:
        self.assertEqual(nightlord_entry("Augur"), "Augur")
        self.assertEqual(nightlord_entry("Augur", everdark=True), "Everdark Augur")
        self.assertEqual(EVERDARK_NIGHTLORD_ENTRIES,
                         [f"Everdark {name}" for name in EVERDARK_NIGHTLORDS])

    def test_item_table_uses_the_helper_names(self) -> None:
        expected = ({f"{n} Access" for n in ACCESS_NIGHTLORDS}
                    | {f"Everdark {n} Access" for n in EVERDARK_NIGHTLORDS}
                    | {f"{c} Character Access" for c in ACCESS_CHARACTERS})
        self.assertEqual({name for name in item_table if name.endswith("Access")}, expected)

    def test_access_item_ids_unchanged(self) -> None:
        # First, last and a middle id of each Access block - moving any of them breaks old seeds.
        self.assertEqual(item_table["Tricephalos Access"].code, 3939010)
        self.assertEqual(item_table["Dreglord Access"].code, 3939019)
        self.assertEqual(item_table["Wylder Character Access"].code, 3939022)
        self.assertEqual(item_table["Undertaker Character Access"].code, 3939031)
        self.assertEqual(item_table["Everdark Tricephalos Access"].code, 3939032)
        self.assertEqual(item_table["Everdark Balancers Access"].code, 3939039)

    def test_event_flag_keys_are_item_names(self) -> None:
        for name in (*ACCESS_ITEM_EVENT_FLAGS, *CHARACTER_ACCESS_EVENT_FLAGS):
            with self.subTest(name=name):
                self.assertIn(name, item_table)


class TestMissingAccess(unittest.TestCase):
    def _missing(self, owned, nightlord="Augur", everdark=False, character="Wylder",
                 gate_boss=True, gate_character=True):
        return missing_access(set(owned), nightlord, everdark, character, gate_boss, gate_character)

    def test_nothing_owned_reports_both(self) -> None:
        self.assertEqual(self._missing(set()), ("Augur Access", "Wylder Character Access"))

    def test_owned_items_are_not_missing(self) -> None:
        self.assertEqual(self._missing({"Augur Access"}), (None, "Wylder Character Access"))
        self.assertEqual(self._missing({"Wylder Character Access"}), ("Augur Access", None))
        self.assertEqual(self._missing({"Augur Access", "Wylder Character Access"}), (None, None))

    def test_ungated_half_is_never_missing(self) -> None:
        self.assertEqual(self._missing(set(), gate_boss=False), (None, "Wylder Character Access"))
        self.assertEqual(self._missing(set(), gate_character=False), ("Augur Access", None))
        self.assertEqual(self._missing(set(), gate_boss=False, gate_character=False), (None, None))

    def test_none_skips_that_half(self) -> None:
        self.assertEqual(self._missing(set(), nightlord=None), (None, "Wylder Character Access"))
        self.assertEqual(self._missing(set(), character=None), ("Augur Access", None))

    def test_everdark_needs_its_own_item(self) -> None:
        # The base Nightlord's item doesn't cover its Everdark Sovereign, and vice versa.
        self.assertEqual(self._missing({"Augur Access"}, everdark=True, character=None),
                         ("Everdark Augur Access", None))
        self.assertEqual(self._missing({"Everdark Augur Access"}, character=None),
                         ("Augur Access", None))
        self.assertEqual(self._missing({"Everdark Augur Access"}, everdark=True, character=None),
                         (None, None))

    def test_unknown_received_items_are_ignored(self) -> None:
        # _owned_item_names can contain None for an id this world doesn't know.
        self.assertEqual(self._missing({None}), ("Augur Access", "Wylder Character Access"))


if __name__ == "__main__":
    unittest.main()
