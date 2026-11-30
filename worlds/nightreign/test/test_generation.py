"""Regression coverage for the boss-access softlock bug: create_regions() used to attach no
access_rule to any location, so the fill algorithm had no idea "Defeat X" required owning X's
Access item first. That let it place the only route to a Nightlord behind an unreachable
location (see a real seed's spoiler log: starting_boss Fissure in the Fog -> Night Aspect Access
-> a filler Trophy, a dead end, while Tricephalos/Gaping Jaw/Augur/Sentient Pest/Equilibrious
Beast/Darkdrift Knight sat in disconnected cycles never reachable from the start).

WorldTestBase.test_fill (test/bases.py) reruns the real distribute_items_restrictive fill and
asserts every location is reachable in some sphere - exactly the invariant that broke. One class
per starting_boss option exercises every "freed Nightlord" case since that's what the access rule
branches on.
"""

import unittest

from BaseClasses import ItemClassification, LocationProgressType
from Options import OptionError
from test.bases import WorldTestBase
from worlds.nightreign.game_data import (ALL_NIGHTLORD_ENTRIES, CHARACTERS, CURRENCY_BUNDLES,
                                          EVERDARK_NIGHTLORDS, LEVEL_CAP, MAX_FLASK_FLOOR_CAP,
                                          METAPROGRESSION_ITEMS, NIGHTLORD_BONUS_INDICES,
                                          NIGHTLORDS, PROGRESSIVE_FLASK, PROGRESSIVE_LEVEL,
                                          REWARD_CHECK_THRESHOLDS, STARTING_LEVEL,
                                          STARTING_MAX_FLASKS, STATUS_TRAPS, level_floor,
                                          max_flask_floor)
from worlds.nightreign.Locations import (location_name, location_name_boss_only,
                                          location_name_everdark, location_name_everdark_boss_only,
                                          location_name_kill_bonus, location_name_night1,
                                          location_name_night2, location_name_strong_reward,
                                          location_name_weak_reward)
from worlds.nightreign.Options import ProgressiveFlasks, ProgressiveLevels
from worlds.nightreign.tracker import goal_rows

# All base Nightlords plus every Everdark Sovereign entry (e.g. "Everdark Tricephalos") - the
# IncludedNightlords default, spelled out explicitly by tests exercising Everdark checks.
ALL_NIGHTLORDS_WITH_EVERDARK = list(ALL_NIGHTLORD_ENTRIES)


class NightreignGateOffTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"gate_boss_access": False}


class NightreignGateTricephalosTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"gate_boss_access": True, "starting_boss": "tricephalos"}


class NightreignGateGapingJawTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"gate_boss_access": True, "starting_boss": "gaping_jaw"}


class NightreignGateSentientPestTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"gate_boss_access": True, "starting_boss": "sentient_pest"}


class NightreignGateAugurTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"gate_boss_access": True, "starting_boss": "augur"}


class NightreignGateEquilibriousBeastTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"gate_boss_access": True, "starting_boss": "equilibrious_beast"}


class NightreignGateDarkdriftKnightTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"gate_boss_access": True, "starting_boss": "darkdrift_knight"}


class NightreignGateFissureInTheFogTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"gate_boss_access": True, "starting_boss": "fissure_in_the_fog"}


class NightreignGateNightAspectTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"gate_boss_access": True, "starting_boss": "night_aspect"}


class NightreignGateBossAndCharacterTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"gate_boss_access": True, "check_style": "boss_per_character"}


# --- `gate_character_access` option coverage ---
# Same shape as the gate_boss_access classes above - one per starting_character, exercising the
# character access_rule branch in create_regions()'s _make_location. Always paired with
# check_style=boss_per_character: that's the only mode where a location's access_rule
# depends on which character is playing at all (see create_regions()'s comment on why "boss" mode
# has no such dependency), so it's the only mode where a character-gating access_rule mistake could
# reintroduce the original boss self-loop softlock bug for characters instead of Nightlords.

class NightreignGateCharacterOffTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"gate_character_access": False, "check_style": "boss_per_character"}


class NightreignGateCharacterWylderTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "gate_character_access": True, "check_style": "boss_per_character",
        "starting_character": "wylder",
    }


class NightreignGateCharacterGuardianTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "gate_character_access": True, "check_style": "boss_per_character",
        "starting_character": "guardian",
    }


class NightreignGateCharacterIroneyeTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "gate_character_access": True, "check_style": "boss_per_character",
        "starting_character": "ironeye",
    }


class NightreignGateCharacterDuchessTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "gate_character_access": True, "check_style": "boss_per_character",
        "starting_character": "duchess",
    }


class NightreignGateCharacterRaiderTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "gate_character_access": True, "check_style": "boss_per_character",
        "starting_character": "raider",
    }


class NightreignGateCharacterRevenantTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "gate_character_access": True, "check_style": "boss_per_character",
        "starting_character": "revenant",
    }


class NightreignGateCharacterRecluseTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "gate_character_access": True, "check_style": "boss_per_character",
        "starting_character": "recluse",
    }


class NightreignGateCharacterExecutorTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "gate_character_access": True, "check_style": "boss_per_character",
        "starting_character": "executor",
    }


class NightreignGateCharacterScholarTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "gate_character_access": True, "check_style": "boss_per_character",
        "starting_character": "scholar",
    }


class NightreignGateCharacterUndertakerTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "gate_character_access": True, "check_style": "boss_per_character",
        "starting_character": "undertaker",
    }


class NightreignRandomStartingCharacterTest(WorldTestBase):
    # Reported 2026-11-29: "random" drew from all ten characters, ignoring included_characters.
    # With 5 included, it often landed on an excluded one, so the slot started with no playable
    # character, and in boss_per_character mode no boss either.
    game = "Elden Ring Nightreign"
    auto_construct = False

    def test_random_respects_included_characters(self) -> None:
        included = frozenset({"Raider", "Undertaker", "Wylder", "Ironeye", "Executor"})
        for seed in range(50):
            with self.subTest(seed=seed):
                self.options = {"starting_character": "random", "included_characters": included,
                                "gate_character_access": True,
                                "check_style": "boss_per_character",
                                "goal": "all_bosses_all_characters"}
                self.world_setup(seed)
                self.assertIn(self.world.starting_character, included)
                self.assertNotIn(f"{self.world.starting_character} Character Access",
                                 {item.name for item in self.multiworld.itempool})


class NightreignExcludedStartingCharacterTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    auto_construct = False

    def test_excluded_starting_character_is_an_error_when_gated(self) -> None:
        self.options = {"starting_character": "duchess", "gate_character_access": True,
                        "included_characters": frozenset({"Wylder", "Raider"})}
        with self.assertRaises(OptionError):
            self.world_setup()

    def test_excluded_starting_character_is_fine_when_ungated(self) -> None:
        # starting_character means nothing without gating, so a stale value mustn't block a seed.
        self.options = {"starting_character": "duchess", "gate_character_access": False,
                        "included_characters": frozenset({"Wylder", "Raider"})}
        self.world_setup()


class NightreignExcludedStartingBossTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    auto_construct = False

    def test_excluded_starting_boss_is_an_error_when_gated(self) -> None:
        self.options = {"starting_boss": "augur", "gate_boss_access": True,
                        "included_nightlords": frozenset({"Tricephalos", "Gaping Jaw"})}
        with self.assertRaises(OptionError):
            self.world_setup()


class NightreignGateBossAndCharacterAccessTogetherTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "gate_boss_access": True,
        "gate_character_access": True,
        "check_style": "boss_per_character",
        "starting_boss": "fissure_in_the_fog",  # the exact starting_boss the original softlock used
        "starting_character": "revenant",
    }
    # Both gates on at once, combined via _make_location's AND-rule - the real stress case. No
    # dedicated test method needed, same reasoning as NightreignEverdarkWithGateTest: WorldTestBase's
    # default test_fill already reruns real distribute_items_restrictive and asserts nothing is
    # unreachable.


class NightreignGateCharacterNotEnoughRoomTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    auto_construct = False
    options = {
        "gate_boss_access": False,
        "gate_character_access": True,
        "check_style": "boss",  # locations aren't per-character in this mode
        "included_characters": CHARACTERS,  # all 10, minus 1 starting = 9 Character Access items
        "included_nightlords": ["Tricephalos"],  # only 1 location exists to hold them
    }

    def test_not_enough_locations_for_character_access_raises(self) -> None:
        # "boss" mode's location count depends only on included_nightlords, not
        # included_characters, so a slot can ask for more Character Access items than there are
        # locations to hold them - this should raise clearly rather than silently producing a
        # negative filler_count.
        with self.assertRaises(OptionError):
            self.world_setup()


# --- Everdark checks via IncludedNightlords' "Everdark X" entries ---
# Everdark locations get the same access_rule gating as normal ones (see create_regions()), so
# test_fill (via WorldTestBase's default auto_construct) already re-exercises the softlock
# invariant this file exists for, now with Everdark locations mixed in - including combined with
# gate_boss_access, the exact combination that produced the original bug.

class NightreignEverdarkBossTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"included_nightlords": ALL_NIGHTLORDS_WITH_EVERDARK}

    def test_adds_one_everdark_location_per_everdark_nightlord(self) -> None:
        # Exact-name match, not a prefix: nightlord_bonus_checks is universal now, so
        # "Defeat Everdark X (Bonus N)" locations also start with "Defeat Everdark " and would
        # inflate a prefix-based count 5x.
        locations = self.multiworld.get_locations(self.world.player)
        names = {loc.name for loc in locations}
        everdark_names = [
            location_name_everdark_boss_only(nightlord) for nightlord in EVERDARK_NIGHTLORDS
        ]
        for name in everdark_names:
            self.assertIn(name, names)
        self.assertNotIn("Defeat Everdark Night Aspect", names)


class NightreignEverdarkBossAndCharacterTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "included_nightlords": ALL_NIGHTLORDS_WITH_EVERDARK,
        "check_style": "boss_per_character",
    }

    def test_everdark_locations_mirror_check_style(self) -> None:
        # Exact-name match, not a prefix: nightlord_bonus_checks is universal now, so
        # "Defeat Everdark X as Y (Bonus N)" locations also start with "Defeat Everdark " and would
        # inflate a prefix-based count 5x.
        locations = self.multiworld.get_locations(self.world.player)
        names = {loc.name for loc in locations}
        expected = {
            location_name_everdark(character, nightlord)
            for character in CHARACTERS for nightlord in EVERDARK_NIGHTLORDS
        }
        self.assertTrue(expected.issubset(names))
        self.assertEqual(len(expected), len(CHARACTERS) * len(EVERDARK_NIGHTLORDS))


class NightreignEverdarkWithGateTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "included_nightlords": ALL_NIGHTLORDS_WITH_EVERDARK,
        "gate_boss_access": True,
        "check_style": "boss_per_character",
        "starting_boss": "fissure_in_the_fog",  # the exact starting_boss the original softlock used
    }
    # No dedicated test method needed - WorldTestBase's default test_fill (run via auto_construct)
    # already reruns real distribute_items_restrictive and asserts nothing is unreachable, which is
    # exactly what would catch an Everdark access_rule mistake reintroducing the original softlock.


class NightreignEverdarkInGoalGroupsTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "included_nightlords": ALL_NIGHTLORDS_WITH_EVERDARK,
        "check_style": "boss_per_character",
        "goal": "all_bosses_all_characters",
    }

    def test_goal_groups_include_everdark_locations(self) -> None:
        # all_bosses_all_characters' goal_groups is one singleton per Defeat location, Everdark
        # included - included_nightlords is the definitive goal scope.
        self.assertEqual(len(self.world.goal_groups), len(CHARACTERS) * len(ALL_NIGHTLORD_ENTRIES))


class NightreignEverdarkAccessIsSeparateTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "included_nightlords": ALL_NIGHTLORDS_WITH_EVERDARK,
        "gate_boss_access": True,
        "starting_boss": "tricephalos",
    }

    def test_everdark_location_needs_its_own_access_item(self) -> None:
        # Tricephalos is the starting_boss (freed) - "Defeat Tricephalos" is reachable immediately.
        self.assertTrue(self.can_reach_location("Defeat Tricephalos"))
        # Everdark Tricephalos is a separate boss from base Tricephalos - it is NOT freed just
        # because the base form is, and needs its own "Everdark Tricephalos Access" item.
        self.assertFalse(self.can_reach_location("Defeat Everdark Tricephalos"))
        self.collect_by_name("Everdark Tricephalos Access")
        self.assertTrue(self.can_reach_location("Defeat Everdark Tricephalos"))

    def test_access_items_are_named_distinctly(self) -> None:
        item_names = {item.name for item in self.multiworld.itempool}
        self.assertIn("Everdark Tricephalos Access", item_names)
        # Tricephalos is the freed starting_boss, so its own (non-Everdark) Access item was never
        # added to the pool at all - the two access items are never conflated with each other.
        self.assertNotIn("Tricephalos Access", item_names)


class NightreignNoFillerSourceTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    auto_construct = False
    options = {
        "receive_weapons": False, "receive_talismans": False, "receive_murk": False,
        "receive_runes": False, "receive_sovereign_sigils": False,
    }

    def test_disabling_every_filler_source_raises(self) -> None:
        # Trophy items (the old always-available flavor filler) were removed once Randomized
        # Weapon/Talisman gave real in-game drops, so with every receive_* option off there is no
        # filler item left for get_filler_item_name() to choose from.
        with self.assertRaises(OptionError):
            self.world_setup()


FILLER_NAMES = ("Randomized Weapon", "Randomized Talisman", *CURRENCY_BUNDLES)


class NightreignCurrencyOnlyFillerTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"receive_weapons": False, "receive_talismans": False}

    def test_filler_drawn_only_from_currencies(self) -> None:
        filler = [item.name for item in self.multiworld.itempool
                  if item.player == self.player and item.name in FILLER_NAMES]
        self.assertTrue(filler)
        self.assertTrue(set(filler) <= set(CURRENCY_BUNDLES))

    def test_slot_data_carries_currency_toggles(self) -> None:
        slot_data = self.world.fill_slot_data()
        self.assertTrue(slot_data["receive_murk"])
        self.assertTrue(slot_data["receive_runes"])
        self.assertTrue(slot_data["receive_sovereign_sigils"])


class NightreignSingleCurrencyFillerTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "receive_weapons": False, "receive_talismans": False, "receive_murk": False,
        "receive_runes": True, "receive_sovereign_sigils": False,
    }

    def test_only_enabled_currency_in_pool(self) -> None:
        filler = {item.name for item in self.multiworld.itempool
                  if item.player == self.player and item.name in FILLER_NAMES}
        self.assertTrue(filler)
        self.assertTrue(filler <= {"Rune Bundle", "Heroic Rune Bundle"})
        self.assertFalse(self.world.fill_slot_data()["receive_murk"])


# --- `goal` option coverage ---
# World.create_regions() builds self.goal_groups (see client.py's _goal_complete). These tests
# check that structure directly, not the fill/reachability invariant test_fill covers above.

class NightreignGoalRandomBossOnlyTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "goal": "random_subset",
        "check_style": "boss",
        "goal_random_min": 3,
        "goal_random_max": 3,
    }

    def test_random_goal_picks_boss_only_objectives(self) -> None:
        boss_only_ids = (
            {self.world.location_name_to_id[location_name_boss_only(n)] for n in NIGHTLORDS}
            | {self.world.location_name_to_id[location_name_everdark_boss_only(n)]
               for n in EVERDARK_NIGHTLORDS}
        )
        self.assertEqual(len(self.world.goal_groups), 3)
        for group in self.world.goal_groups:
            self.assertEqual(len(group), 1)
            self.assertIn(group[0], boss_only_ids)

    def test_tracker_shows_every_objective(self) -> None:
        rows = goal_rows(self.world.goal_groups, set(), set(), False, False)
        self.assertEqual(len(rows), 3)


class NightreignGoalRandomBossOnlyMinTooHighTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    auto_construct = False
    options = {
        "goal": "random_subset",
        "check_style": "boss",
        "included_nightlords": ["Tricephalos", "Everdark Tricephalos"],
        "goal_random_min": 3,  # only 2 bosses - characters don't multiply in boss mode
    }

    def test_random_goal_min_above_available_bosses(self) -> None:
        with self.assertRaises(OptionError):
            self.world_setup()


class NightreignGoalNightAspectExcludedTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    auto_construct = False
    options = {"goal": "night_aspect", "included_nightlords": ["Tricephalos"]}

    def test_night_aspect_goal_requires_night_aspect_included(self) -> None:
        with self.assertRaises(OptionError):
            self.world_setup()


class NightreignGoalRandomMinTooHighTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    auto_construct = False
    options = {
        "goal": "random_subset",
        "check_style": "boss_per_character",
        "included_characters": ["Wylder"],
        "included_nightlords": ["Tricephalos"],
        "goal_random_min": 2,  # only 1 combo (Wylder x Tricephalos) is available
    }

    def test_random_goal_min_above_available_combos(self) -> None:
        with self.assertRaises(OptionError):
            self.world_setup()


class NightreignGoalNightAspectTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"goal": "night_aspect", "check_style": "boss_per_character"}

    def test_goal_groups_is_one_group_of_every_characters_night_aspect_win(self) -> None:
        self.assertEqual(len(self.world.goal_groups), 1)
        self.assertEqual(len(self.world.goal_groups[0]), len(CHARACTERS))


class NightreignGoalAllBossesAnyCharacterTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "goal": "all_bosses",
        "check_style": "boss_per_character",
        "included_characters": ["Wylder", "Guardian"],
    }

    def test_goal_groups_is_one_group_per_nightlord(self) -> None:
        # Default included_nightlords has every Everdark entry, each its own group.
        self.assertEqual(len(self.world.goal_groups), len(ALL_NIGHTLORD_ENTRIES))
        for group in self.world.goal_groups:
            self.assertEqual(len(group), 2)  # Wylder + Guardian

    def test_tracker_shows_one_any_character_row_per_nightlord(self) -> None:
        rows = goal_rows(self.world.goal_groups, set(), set(), False, False)
        self.assertEqual([r.name for r in rows],
                         [f"{n} (any character)" for n in ALL_NIGHTLORD_ENTRIES])
        self.assertTrue(all(len(r.children) == 2 for r in rows))


class NightreignGoalRandomTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "goal": "random_subset",
        "check_style": "boss_per_character",
        "goal_random_min": 3,
        "goal_random_max": 5,
    }

    def test_goal_groups_is_singletons_bounded_by_min_and_max(self) -> None:
        self.assertGreaterEqual(len(self.world.goal_groups), 3)
        self.assertLessEqual(len(self.world.goal_groups), 5)
        for group in self.world.goal_groups:
            self.assertEqual(len(group), 1)
        all_ids = [location_id for group in self.world.goal_groups for location_id in group]
        self.assertEqual(len(all_ids), len(set(all_ids)))  # no duplicate objectives

    def test_tracker_shows_every_objective(self) -> None:
        # goal_rows silently skips ids it can't map, so this catches a Defeat id it doesn't know.
        rows = goal_rows(self.world.goal_groups, set(), set(), False, False)
        self.assertEqual(sum(len(r.children) for r in rows), len(self.world.goal_groups))


class NightreignGoalRandomIncludesEverdarkTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "goal": "random_subset",
        "check_style": "boss_per_character",
        "included_characters": ["Wylder"],
        "included_nightlords": ["Tricephalos", "Everdark Tricephalos"],
        "starting_boss": "tricephalos",
        # Only 2 combos exist, so both must be picked - including the Everdark one.
        "goal_random_min": 2,
        "goal_random_max": 2,
    }

    def test_everdark_location_is_goal_eligible(self) -> None:
        goal_ids = {location_id for group in self.world.goal_groups for location_id in group}
        self.assertIn(
            self.world.location_name_to_id[location_name_everdark("Wylder", "Tricephalos")],
            goal_ids,
        )

    def test_tracker_shows_everdark_row_gated_by_its_own_access(self) -> None:
        rows = goal_rows(self.world.goal_groups, set(), set(), True, False)
        self.assertEqual([r.name for r in rows], ["Tricephalos", "Everdark Tricephalos"])
        self.assertEqual(rows[1].children[0].status, "locked")
        rows = goal_rows(self.world.goal_groups, {"Everdark Tricephalos Access"}, set(), True, False)
        self.assertEqual(rows[1].children[0].status, "available")


class NightreignStartingBossEverdarkTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "starting_boss": "everdark_tricephalos",
        "included_nightlords": ALL_NIGHTLORDS_WITH_EVERDARK,
    }

    def test_starting_boss_resolves_to_base_nightlord_name(self) -> None:
        self.assertEqual(self.world.starting_boss, "Tricephalos")
        self.assertTrue(self.world.starting_boss_everdark)

    def test_everdark_starting_boss_frees_only_the_everdark_form(self) -> None:
        # The base Nightlord (Tricephalos) is a separate boss from Everdark Tricephalos and stays
        # gated - only "Everdark Tricephalos Access" is freed.
        self.assertEqual(self.world.freed_nightlords, set())
        self.assertEqual(self.world.freed_everdark_nightlords, {"Tricephalos"})


# --- `win_count_checks` option coverage ---
# Cumulative "Win N Expeditions" locations (see game_data.win_count_threshold_list), independent of
# any boss/character - never gated (create_regions() attaches no access_rule to them), so test_fill
# (via WorldTestBase's default auto_construct) exercising real distribute_items_restrictive already
# confirms they're all reachable.

class NightreignWinCountChecksOffTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"win_count_checks": False}

    def test_no_win_count_locations_added(self) -> None:
        locations = self.multiworld.get_locations(self.world.player)
        self.assertFalse(any(loc.name.startswith("Win ") for loc in locations))


class NightreignWinCountChecksOnTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"win_count_checks": True}  # win_count_up_to defaults to 25

    def test_adds_one_location_per_threshold(self) -> None:
        locations = self.multiworld.get_locations(self.world.player)
        win_count_names = {loc.name for loc in locations if loc.name.startswith("Win ")}
        # win_count_up_to=25 is already a multiple of 5, so no extra remainder entry beyond it.
        self.assertEqual(win_count_names, {
            "Win 1 Expedition", "Win 2 Expeditions", "Win 3 Expeditions", "Win 5 Expeditions",
            "Win 7 Expeditions", "Win 10 Expeditions", "Win 15 Expeditions", "Win 20 Expeditions",
            "Win 25 Expeditions",
        })

    def test_win_count_locations_never_gated(self) -> None:
        # No access_rule tied to any boss/character Access item - always reachable, same as every
        # other location here (topology_present = False).
        self.assertTrue(self.can_reach_location("Win 25 Expeditions"))

    def test_only_early_win_counts_can_hold_progression(self) -> None:
        # Past 5 wins, a player could be stuck repeating their only unlocked run, so those
        # thresholds are excluded (AP's fill then keeps progression/useful items off them).
        for loc in self.multiworld.get_locations(self.world.player):
            if not loc.name.startswith("Win "):
                continue
            count = int(loc.name.split()[1])
            if count <= 5:
                self.assertEqual(loc.progress_type, LocationProgressType.DEFAULT, loc.name)
            else:
                self.assertEqual(loc.progress_type, LocationProgressType.EXCLUDED, loc.name)

    def test_win_count_locations_excluded_from_goal_groups(self) -> None:
        # goal_groups is built from `locations` only (see create_regions()) - a win-count location
        # id should never show up there.
        all_goal_ids = {
            location_id for group in self.world.goal_groups for location_id in group
        }
        win_count_ids = {
            loc.address for loc in self.multiworld.get_locations(self.world.player)
            if loc.name.startswith("Win ")
        }
        self.assertTrue(win_count_ids.isdisjoint(all_goal_ids))


class NightreignWinCountUpToTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"win_count_checks": True, "win_count_up_to": 10}

    def test_thresholds_capped_at_up_to(self) -> None:
        locations = self.multiworld.get_locations(self.world.player)
        win_count_names = {loc.name for loc in locations if loc.name.startswith("Win ")}
        self.assertEqual(win_count_names, {
            "Win 1 Expedition", "Win 2 Expeditions", "Win 3 Expeditions",
            "Win 5 Expeditions", "Win 7 Expeditions", "Win 10 Expeditions",
        })
        self.assertNotIn("Win 15 Expeditions", win_count_names)
        self.assertNotIn("Win 20 Expeditions", win_count_names)
        self.assertNotIn("Win 25 Expeditions", win_count_names)


class NightreignWinCountUpToRemainderTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    # 21 isn't a multiple of 5 - it should land as its own final threshold on top of the last
    # multiple of 5 below it (20), not be dropped and not replace 20.
    options = {"win_count_checks": True, "win_count_up_to": 21}

    def test_up_to_value_not_a_multiple_of_5_is_its_own_final_threshold(self) -> None:
        locations = self.multiworld.get_locations(self.world.player)
        win_count_names = {loc.name for loc in locations if loc.name.startswith("Win ")}
        self.assertEqual(win_count_names, {
            "Win 1 Expedition", "Win 2 Expeditions", "Win 3 Expeditions", "Win 5 Expeditions",
            "Win 7 Expeditions", "Win 10 Expeditions", "Win 15 Expeditions", "Win 20 Expeditions",
            "Win 21 Expeditions",
        })


class NightreignStartingBossEverdarkWithoutChecksTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    auto_construct = False
    options = {
        "starting_boss": "everdark_tricephalos",
        "included_nightlords": frozenset(NIGHTLORDS),  # no "Everdark X" entries at all.
    }

    def test_everdark_starting_boss_requires_everdark_entry_in_included_nightlords(self) -> None:
        with self.assertRaises(OptionError):
            self.world_setup()


class NightreignRandomStartingBossTest(WorldTestBase):
    # "random" used to draw from every StartingBoss value, everdark_* included, and then fail
    # generation whenever it landed on an Everdark Sovereign absent from included_nightlords
    # (the default). It must now only pick among this slot's included entries.
    game = "Elden Ring Nightreign"
    auto_construct = False

    def _roll(self, included: frozenset) -> None:
        for seed in range(50):
            with self.subTest(seed=seed):
                self.options = {"starting_boss": "random", "included_nightlords": included,
                                "goal": "all_bosses_all_characters"}
                self.world_setup(seed)
                name = (f"Everdark {self.world.starting_boss}" if self.world.starting_boss_everdark
                        else self.world.starting_boss)
                self.assertIn(name, included)

    def test_random_never_picks_excluded_everdark(self) -> None:
        # Base Nightlords only (the pre-Everdark-default setup the bug was reported against).
        self._roll(frozenset(NIGHTLORDS))

    def test_random_respects_included_subset(self) -> None:
        self._roll(frozenset({"Gaping Jaw", "Everdark Augur"}))


# --- Nightlord Bonus checks (checks_per_boss, default 5) ---
# By default adds 4 bonus locations (see game_data.NIGHTLORD_BONUS_INDICES) alongside each existing "Defeat X"
# location (index 1, unchanged), built with the exact same access_rule as their base Nightlord's
# "Defeat X" location (see create_regions()'s _expand_thresholds/_make_location) - NOT a cumulative
# kill counter (client.py's _handle_win sends all 4 together on the first valid win; that
# all-at-once client-side behavior isn't exercised by generation-only tests like these, only the
# location/access_rule shape is). Always generated - no option disables this.

class NightreignBonusChecksAlwaysAddedTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"included_nightlords": frozenset({"Tricephalos"}), "goal": "all_bosses_all_characters"}

    def test_adds_4_bonus_locations(self) -> None:
        # checks_per_boss defaults to 5: "Defeat X" plus bonus indices 2-5, none of 6-10.
        locations = self.multiworld.get_locations(self.world.player)
        names = {loc.name for loc in locations}
        self.assertIn(location_name_boss_only("Tricephalos"), names)  # index 1, unchanged
        for index in NIGHTLORD_BONUS_INDICES:
            if index <= 5:
                self.assertIn(location_name_kill_bonus("Tricephalos", index), names)
            else:
                self.assertNotIn(location_name_kill_bonus("Tricephalos", index), names)

    def test_bonus_locations_excluded_from_goal_groups(self) -> None:
        all_goal_ids = {
            location_id for group in self.world.goal_groups for location_id in group
        }
        bonus_ids = {
            loc.address for loc in self.multiworld.get_locations(self.world.player)
            if loc.name != location_name_boss_only("Tricephalos") and loc.name.startswith("Defeat ")
        }
        self.assertTrue(bonus_ids)
        self.assertTrue(bonus_ids.isdisjoint(all_goal_ids))


class NightreignBonusChecksShareAccessRuleTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    # Gaping Jaw isn't the starting_boss (Tricephalos is), so it starts locked - if the bonus
    # locations didn't share the exact same access_rule as the base "Defeat Gaping Jaw" location,
    # this would either be reachable from the start (missing rule - the original softlock bug's
    # exact shape) or never reachable at all (a wrong/mismatched rule).
    options = {
        "gate_boss_access": True, "starting_boss": "tricephalos",
        "included_nightlords": frozenset({"Tricephalos", "Gaping Jaw"}),
        "goal": "all_bosses_all_characters",
    }

    def test_locked_until_access_item_collected(self) -> None:
        location = location_name_kill_bonus("Gaping Jaw", 2)
        self.assertFalse(self.can_reach_location(location))
        self.collect_by_name("Gaping Jaw Access")
        self.assertTrue(self.can_reach_location(location))


# --- checks_per_boss / night_checks ---

def _tricephalos_check_names(test: WorldTestBase) -> set:
    return {loc.name for loc in test.multiworld.get_locations(test.world.player)}


class NightreignChecksPerBossMaxTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"included_nightlords": frozenset({"Tricephalos"}), "goal": "all_bosses",
               "checks_per_boss": 10}

    def test_adds_all_bonus_locations(self) -> None:
        names = _tricephalos_check_names(self)
        for index in NIGHTLORD_BONUS_INDICES:
            self.assertIn(location_name_kill_bonus("Tricephalos", index), names)


class NightreignChecksPerBossMinTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"included_nightlords": frozenset({"Tricephalos"}), "goal": "all_bosses",
               "checks_per_boss": 1}

    def test_only_defeat_location(self) -> None:
        names = _tricephalos_check_names(self)
        self.assertIn(location_name_boss_only("Tricephalos"), names)
        for index in NIGHTLORD_BONUS_INDICES:
            self.assertNotIn(location_name_kill_bonus("Tricephalos", index), names)

    def test_slot_data(self) -> None:
        self.assertEqual(self.world.fill_slot_data()["checks_per_boss"], 1)


class NightreignChecksPerBossPerCharacterTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"included_nightlords": frozenset({"Tricephalos"}), "goal": "all_bosses",
               "check_style": "boss_per_character",
               "included_characters": frozenset({"Wylder"}), "checks_per_boss": 7}

    def test_bonus_locations_per_character(self) -> None:
        names = _tricephalos_check_names(self)
        for index in range(2, 8):
            self.assertIn(location_name_kill_bonus("Tricephalos", index, "Wylder"), names)
        self.assertNotIn(location_name_kill_bonus("Tricephalos", 8, "Wylder"), names)


class NightreignNightChecksOffTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"included_nightlords": frozenset({"Tricephalos", "Everdark Tricephalos"}),
               "goal": "all_bosses", "night_checks": False}

    def test_no_night_locations(self) -> None:
        names = _tricephalos_check_names(self)
        self.assertFalse([name for name in names if name.startswith("Clear Night ")])
        self.assertIn(location_name_boss_only("Tricephalos"), names)

    def test_slot_data(self) -> None:
        self.assertFalse(self.world.fill_slot_data()["night_checks"])


# --- Night 1 / Night 2 Clear checks (night_checks, on by default) ---
# Exactly one location each per Nightlord (or Nightlord x character), driven client-side by the
# day/night phase transition - not a cumulative counter, so there's no threshold/up_to dimension to
# test here at all, just that the single location exists, is reachable under the same rule as the
# base Nightlord, and stays out of goal_groups. Night 2 just confirms its own distinct location name
# is generated (catching a copy-paste mistake that reused Night 1's name function).

class NightreignNightClearChecksAlwaysAddedTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"included_nightlords": frozenset({"Tricephalos"}), "goal": "all_bosses_all_characters"}

    def test_adds_exactly_one_night1_and_night2_location(self) -> None:
        locations = self.multiworld.get_locations(self.world.player)
        names = {loc.name for loc in locations}
        self.assertIn(location_name_night1("Tricephalos"), names)
        self.assertIn(location_name_night2("Tricephalos"), names)

    def test_night_clear_locations_never_gated_by_default(self) -> None:
        # gate_boss_access is off by default - every location, including these, stays reachable.
        self.assertTrue(self.can_reach_location(location_name_night1("Tricephalos")))
        self.assertTrue(self.can_reach_location(location_name_night2("Tricephalos")))

    def test_night_clear_locations_excluded_from_goal_groups(self) -> None:
        all_goal_ids = {
            location_id for group in self.world.goal_groups for location_id in group
        }
        night_clear_ids = {
            loc.address for loc in self.multiworld.get_locations(self.world.player)
            if loc.name.startswith("Clear Night ")
        }
        self.assertTrue(night_clear_ids)
        self.assertTrue(night_clear_ids.isdisjoint(all_goal_ids))


class NightreignNightClearChecksShareAccessRuleTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "gate_boss_access": True, "starting_boss": "tricephalos",
        "included_nightlords": frozenset({"Tricephalos", "Gaping Jaw"}),
        "goal": "all_bosses_all_characters",
    }

    def test_locked_until_access_item_collected(self) -> None:
        night1_location = location_name_night1("Gaping Jaw")
        night2_location = location_name_night2("Gaping Jaw")
        self.assertFalse(self.can_reach_location(night1_location))
        self.assertFalse(self.can_reach_location(night2_location))
        self.collect_by_name("Gaping Jaw Access")
        self.assertTrue(self.can_reach_location(night1_location))
        self.assertTrue(self.can_reach_location(night2_location))


# --- `weak_reward_checks`/`strong_reward_checks` option coverage ---
# Both options are currently commented out in Options.py (the underlying memory counter fires on
# any weapon pickup, not just genuine reward-tier POI clears - see game_data.py's
# REWARD_CHECK_THRESHOLDS comment). There's no "on" state to test right now - only that the family
# stays fully absent regardless of what a stale options dict might still ask for (an unknown option
# key is silently ignored by the test harness, not an error, so this also guards against a
# leftover "weak_reward_checks": True somewhere quietly doing nothing instead of failing loudly).
# The commented-out On tests below are kept, not deleted, to restore quickly once the option
# itself is restored.

class NightreignWeakRewardChecksAlwaysOffTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "weak_reward_checks": True, "strong_reward_checks": True,  # ignored - see comment above
        "included_nightlords": frozenset({"Tricephalos"}), "goal": "all_bosses_all_characters",
    }

    def test_no_weak_or_strong_reward_locations_added(self) -> None:
        locations = self.multiworld.get_locations(self.world.player)
        self.assertFalse(any(loc.name.startswith("Weak Reward ") for loc in locations))
        self.assertFalse(any(loc.name.startswith("Strong Reward ") for loc in locations))


# class NightreignWeakRewardChecksOnTest(WorldTestBase):
#     game = "Elden Ring Nightreign"
#     options = {
#         "weak_reward_checks": True, "included_nightlords": frozenset({"Tricephalos"}),
#         "goal": "all_bosses_all_characters",
#     }
#
#     def test_adds_one_location_per_threshold(self) -> None:
#         locations = self.multiworld.get_locations(self.world.player)
#         names = {loc.name for loc in locations if loc.name.startswith("Weak Reward ")}
#         expected = {
#             location_name_weak_reward("Tricephalos", count) for count in REWARD_CHECK_THRESHOLDS
#         }
#         self.assertEqual(names, expected)
#
#     def test_weak_reward_locations_excluded_from_goal_groups(self) -> None:
#         all_goal_ids = {
#             location_id for group in self.world.goal_groups for location_id in group
#         }
#         weak_reward_ids = {
#             loc.address for loc in self.multiworld.get_locations(self.world.player)
#             if loc.name.startswith("Weak Reward ")
#         }
#         self.assertTrue(weak_reward_ids)
#         self.assertTrue(weak_reward_ids.isdisjoint(all_goal_ids))
#
#
# class NightreignStrongRewardChecksOnTest(WorldTestBase):
#     game = "Elden Ring Nightreign"
#     options = {
#         "strong_reward_checks": True, "included_nightlords": frozenset({"Tricephalos"}),
#         "goal": "all_bosses_all_characters",
#     }
#
#     def test_adds_one_location_per_threshold(self) -> None:
#         locations = self.multiworld.get_locations(self.world.player)
#         names = {loc.name for loc in locations if loc.name.startswith("Strong Reward ")}
#         expected = {
#             location_name_strong_reward("Tricephalos", count) for count in REWARD_CHECK_THRESHOLDS
#         }
#         self.assertEqual(names, expected)


class NightreignAllExtraCheckFamiliesTogetherTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    # boss_per_character plus an Everdark entry, to exercise create_regions()'s full cross product
    # (the shape most likely to break silently) for the always-on bonus/Night 1/Night 2 families.
    # weak_reward_checks/strong_reward_checks dropped from here - no "on" state exists right now.
    options = {
        "check_style": "boss_per_character",
        "included_nightlords": frozenset({"Tricephalos", "Everdark Tricephalos"}),
        "included_characters": frozenset({"Wylder"}), "goal": "all_bosses_all_characters",
    }

    def test_everdark_bonus_location_generated(self) -> None:
        locations = self.multiworld.get_locations(self.world.player)
        names = {loc.name for loc in locations}
        self.assertIn(
            location_name_kill_bonus("Tricephalos", 2, "Wylder", everdark=True), names
        )

    def test_no_extra_check_family_location_in_goal_groups(self) -> None:
        # In boss_per_character mode, the only locations goal_groups (goal=all_bosses_all_characters)
        # should ever contain are the per-character Defeat checks - "Defeat Tricephalos as Wylder"
        # and its Everdark counterpart - everything else this slot generated (bonus checks, Night
        # 1/2, weak/strong) must be disjoint. Exact-name exclusion, not a prefix match: a prefix
        # match on "Defeat Tricephalos as" would also swallow "Defeat Tricephalos as Wylder x2" and
        # silently weaken this test.
        all_goal_ids = {
            location_id for group in self.world.goal_groups for location_id in group
        }
        defeat_names = {location_name("Wylder", "Tricephalos"),
                        location_name_everdark("Wylder", "Tricephalos")}
        self.assertEqual(all_goal_ids, {self.world.location_name_to_id[n] for n in defeat_names})
        extra_ids = {
            loc.address for loc in self.multiworld.get_locations(self.world.player)
            if loc.name not in defeat_names
        }
        self.assertTrue(extra_ids)
        self.assertTrue(extra_ids.isdisjoint(all_goal_ids))


class NightreignCurrencyBundleTableTest(unittest.TestCase):
    def test_every_bundle_names_a_grantable_currency(self) -> None:
        from worlds.nightreign.game_data import CURRENCY_COUNTER_OFFSETS
        for name, (currency, amount, weight) in CURRENCY_BUNDLES.items():
            self.assertIn(currency, CURRENCY_COUNTER_OFFSETS, name)
            self.assertGreater(amount, 0, name)
            self.assertGreater(weight, 0, name)

    def test_bundle_names_are_items(self) -> None:
        from worlds.nightreign.Items import item_table
        for name in CURRENCY_BUNDLES:
            self.assertIn(name, item_table)


class NightreignCurrencyBundleWeightingTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"receive_weapons": False, "receive_talismans": False}

    def test_bundle_weights_steer_generation(self) -> None:
        # Draw many filler names straight from the world - the common Rune Bundle (weight 95)
        # must far outnumber the Heroic one (weight 5), and each currency's share must stay
        # roughly even regardless of how many bundle sizes it has.
        counts = {}
        for _ in range(6000):
            name = self.world.get_filler_item_name()
            counts[name] = counts.get(name, 0) + 1
        self.assertGreater(counts["Rune Bundle"], 5 * counts.get("Heroic Rune Bundle", 0))
        self.assertGreater(counts.get("Heroic Rune Bundle", 0), 0)
        murk = sum(counts.get(n, 0) for n in
                   ("Murk Bundle", "Large Murk Bundle", "Titanic Murk Bundle"))
        runes = counts["Rune Bundle"] + counts.get("Heroic Rune Bundle", 0)
        self.assertLess(abs(murk - runes), 600)


class NightreignStartingMurkTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"starting_murk": 12000, "receive_murk": False}

    def test_starting_murk_is_precollected_bundles(self) -> None:
        start = [item.name for item in self.multiworld.precollected_items[self.player]]
        self.assertEqual(sorted(start), sorted(["Titanic Murk Bundle"] * 2 + ["Large Murk Bundle"] * 2))
        self.assertEqual(sum(CURRENCY_BUNDLES[name][1] for name in start), 12000)

    def test_starting_murk_takes_no_locations(self) -> None:
        # Pool size still equals location count - the start bundles live outside the pool.
        own_pool = [item for item in self.multiworld.itempool if item.player == self.player]
        own_locations = self.multiworld.get_locations(self.player)
        self.assertEqual(len(own_pool), len(list(own_locations)))
        self.assertFalse(any("Murk" in item.name for item in own_pool))

    def test_slot_data_lets_client_deliver_murk(self) -> None:
        self.assertEqual(self.world.fill_slot_data()["starting_murk"], 12000)


class NightreignStartingMurkOffTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"starting_murk": 0}

    def test_no_start_inventory(self) -> None:
        self.assertEqual(self.multiworld.precollected_items[self.player], [])


class NightreignBundlesForAmountTest(unittest.TestCase):
    def test_greedy_largest_first_and_rounds_down(self) -> None:
        from worlds.nightreign.game_data import bundles_for_amount
        self.assertEqual(bundles_for_amount("Murk", 6500),
                         ["Titanic Murk Bundle", "Large Murk Bundle", "Murk Bundle"])
        self.assertEqual(bundles_for_amount("Murk", 499), [])
        self.assertEqual(bundles_for_amount("Murk", 0), [])


class NightreignWeaponPoolDefaultTest(WorldTestBase):
    game = "Elden Ring Nightreign"

    def test_slot_data_defaults_to_any(self) -> None:
        self.assertEqual(self.world.fill_slot_data()["weapon_pool"], "any")


class NightreignWeaponPoolCharacterPreferredTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"weapon_pool": "character_preferred"}

    def test_slot_data_carries_weapon_pool(self) -> None:
        self.assertEqual(self.world.fill_slot_data()["weapon_pool"], "character_preferred")


class NightreignWeaponPoolDataTest(unittest.TestCase):
    def test_every_weapon_has_a_known_class(self) -> None:
        from worlds.nightreign.item_data import WEAPON_CLASS_NAMES, WEAPON_TABLE, weapon_class
        self.assertFalse({weapon_class(i) for i in WEAPON_TABLE} - set(WEAPON_CLASS_NAMES))

    def test_every_character_has_a_nonempty_pool(self) -> None:
        from worlds.nightreign.item_data import (CHARACTER_PREFERRED_WEAPON_CLASSES,
                                                  WEAPON_CLASS_NAMES, WEAPON_TABLE,
                                                  weapon_pool_for_character)
        self.assertEqual(set(CHARACTER_PREFERRED_WEAPON_CLASSES), set(CHARACTERS))
        for character, classes in CHARACTER_PREFERRED_WEAPON_CLASSES.items():
            self.assertTrue(classes <= set(WEAPON_CLASS_NAMES), character)
            pool = weapon_pool_for_character(character)
            self.assertTrue(pool, character)
            self.assertLess(len(pool), len(WEAPON_TABLE), character)

    def test_recluse_only_gets_staves_and_seals(self) -> None:
        from worlds.nightreign.item_data import weapon_class, weapon_pool_for_character
        self.assertEqual({weapon_class(i) for i in weapon_pool_for_character("Recluse")},
                         {33, 34})

    def test_unknown_character_falls_back_to_full_table(self) -> None:
        from worlds.nightreign.item_data import WEAPON_TABLE, weapon_pool_for_character
        self.assertEqual(weapon_pool_for_character(None), list(WEAPON_TABLE))


class NightreignPreferredWeaponChanceTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"weapon_pool": "character_preferred", "preferred_weapon_chance": 60}

    def test_slot_data_carries_preferred_weapon_chance(self) -> None:
        self.assertEqual(self.world.fill_slot_data()["preferred_weapon_chance"], 60)


# --- Status-effect traps ---

class NightreignTrapsOffByDefaultTest(WorldTestBase):
    game = "Elden Ring Nightreign"

    def test_no_traps_and_slot_data_off(self) -> None:
        names = {item.name for item in self.multiworld.itempool if item.player == self.player}
        self.assertFalse(names & set(STATUS_TRAPS))
        self.assertFalse(self.world.fill_slot_data()["status_traps"])


class NightreignAllTrapsTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"trap_percentage": 100}

    def test_every_filler_is_a_trap(self) -> None:
        own = [item for item in self.multiworld.itempool if item.player == self.player]
        filler = [item for item in own if item.name in FILLER_NAMES or item.name in STATUS_TRAPS]
        self.assertTrue(filler)
        self.assertTrue(all(item.name in STATUS_TRAPS for item in filler))
        self.assertTrue(all(item.classification & ItemClassification.trap for item in filler))
        self.assertTrue(self.world.fill_slot_data()["status_traps"])


class NightreignSingleTrapTypeTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"trap_percentage": 100, "enabled_traps": ["Poison Trap"]}

    def test_only_enabled_trap_in_pool(self) -> None:
        names = {item.name for item in self.multiworld.itempool if item.player == self.player}
        self.assertIn("Poison Trap", names)
        self.assertNotIn("Scarlet Rot Trap", names)


class NightreignNoEnabledTrapsTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {"trap_percentage": 100, "enabled_traps": []}

    def test_empty_trap_set_places_no_traps(self) -> None:
        names = {item.name for item in self.multiworld.itempool if item.player == self.player}
        self.assertFalse(names & set(STATUS_TRAPS))
        self.assertFalse(self.world.fill_slot_data()["status_traps"])


# --- Metaprogression (Progressive Level / Progressive Flask) ---

class NightreignMetaprogressionFloorTest(unittest.TestCase):
    def test_no_copies_is_the_game_default(self) -> None:
        self.assertEqual(level_floor(0), STARTING_LEVEL)
        self.assertEqual(max_flask_floor(0), STARTING_MAX_FLASKS)

    def test_floors_are_capped(self) -> None:
        self.assertEqual(level_floor(100), LEVEL_CAP)
        self.assertEqual(max_flask_floor(100), MAX_FLASK_FLOOR_CAP)

    def test_option_maximums_reach_the_caps_exactly(self) -> None:
        self.assertEqual(level_floor(ProgressiveLevels.range_end), LEVEL_CAP)
        self.assertEqual(level_floor(ProgressiveLevels.range_end - 1), LEVEL_CAP - 1)
        self.assertEqual(max_flask_floor(ProgressiveFlasks.range_end), MAX_FLASK_FLOOR_CAP)
        self.assertEqual(max_flask_floor(ProgressiveFlasks.range_end - 1), MAX_FLASK_FLOOR_CAP - 1)


class NightreignMetaprogressionOffByDefaultTest(WorldTestBase):
    game = "Elden Ring Nightreign"

    def test_no_progressive_items_and_slot_data_off(self) -> None:
        names = {item.name for item in self.multiworld.itempool if item.player == self.player}
        self.assertFalse(names & set(METAPROGRESSION_ITEMS))
        slot_data = self.world.fill_slot_data()
        self.assertEqual(slot_data["progressive_levels"], 0)
        self.assertEqual(slot_data["progressive_flasks"], 0)


class NightreignMetaprogressionMaxTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    options = {
        "progressive_levels": ProgressiveLevels.range_end,
        "progressive_flasks": ProgressiveFlasks.range_end,
    }

    def test_pool_holds_every_copy(self) -> None:
        own = [item for item in self.multiworld.itempool if item.player == self.player]
        names = [item.name for item in own]
        self.assertEqual(names.count(PROGRESSIVE_LEVEL), ProgressiveLevels.range_end)
        self.assertEqual(names.count(PROGRESSIVE_FLASK), ProgressiveFlasks.range_end)
        # They take locations from filler, not on top of them.
        self.assertEqual(len(own), len(self.world.active_locations))

    def test_progressive_items_are_useful_not_progression(self) -> None:
        for item in self.multiworld.itempool:
            if item.player == self.player and item.name in METAPROGRESSION_ITEMS:
                self.assertEqual(item.classification, ItemClassification.useful)

    def test_slot_data_carries_counts(self) -> None:
        slot_data = self.world.fill_slot_data()
        self.assertEqual(slot_data["progressive_levels"], ProgressiveLevels.range_end)
        self.assertEqual(slot_data["progressive_flasks"], ProgressiveFlasks.range_end)


class NightreignMetaprogressionNotEnoughRoomTest(WorldTestBase):
    game = "Elden Ring Nightreign"
    auto_construct = False
    options = {
        "included_nightlords": ["Tricephalos"],  # the starting boss, so no Access items
        "goal": "all_bosses",
        "checks_per_boss": 1,
        "night_checks": False,
        "win_count_checks": False,  # leaves exactly 1 location
        "progressive_levels": 2,
    }

    def test_more_progressive_items_than_locations_raises(self) -> None:
        with self.assertRaises(OptionError):
            self.world_setup()
