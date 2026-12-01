from typing import NamedTuple, Optional

from BaseClasses import Location

from .game_data import (CHARACTERS, EVERDARK_NIGHTLORDS, NIGHTLORD_BONUS_INDICES, NIGHTLORDS,
                        WIN_COUNT_THRESHOLDS)

# The bonus indices that existed before checks_per_boss was configurable - their tables keep their
# original spot in the id layout below; the rest of NIGHTLORD_BONUS_INDICES (6-10) is appended at
# the very end so no older seed's ids shift.
_ORIGINAL_BONUS_INDICES = (2, 3, 4, 5)
_EXTENDED_BONUS_INDICES = tuple(i for i in NIGHTLORD_BONUS_INDICES if i not in _ORIGINAL_BONUS_INDICES)


class NightreignLocation(Location):
    """NightreignLocation is a subclass of Location that represents a location in the Nightreign game.
    """
    game: str = "Elden Ring Nightreign"


class LocationData(NamedTuple):
    """A simple data structure to hold information about a location in the Nightreign game.
    """
    id: int


BASE_ID = 3940000  # separate range from Items.py's - item/location ids are independent namespaces


def location_name(character: str, nightlord: str) -> str:
    """Generates location names for BossWithCharacter mode

    Args:
        character (str): Nightreign character name
        nightlord (str): Nightlord name

    Returns:
        str: The generated location name.
    """
    return f"Defeat {nightlord} as {character}"


def location_name_boss_only(nightlord: str) -> str:
    """Generates location names for Boss mode

    Args:
        nightlord (str): Nightlord name

    Returns:
        str: The generated location name.
    """
    return f"Defeat {nightlord}"


def location_name_everdark(character: str, nightlord: str) -> str:
    """Generates location names for an Everdark Sovereign included via IncludedNightlords, in
    BossWithCharacter mode.

    Args:
        character (str): Nightreign character name
        nightlord (str): Nightlord name (must have an Everdark form - see EVERDARK_NIGHTLORDS)

    Returns:
        str: The generated location name.
    """
    return f"Defeat Everdark {nightlord} as {character}"


def location_name_everdark_boss_only(nightlord: str) -> str:
    """Generates location names for an Everdark Sovereign included via IncludedNightlords, in
    Boss mode.

    Args:
        nightlord (str): Nightlord name (must have an Everdark form - see EVERDARK_NIGHTLORDS)

    Returns:
        str: The generated location name.
    """
    return f"Defeat Everdark {nightlord}"


def location_name_win_count(count: int) -> str:
    """Generates the location name for a cumulative "Win N Expeditions" threshold, independent of
    which boss/character was defeated - see game_data.WIN_COUNT_THRESHOLDS.

    Args:
        count (int): the win-count threshold (e.g. 5)

    Returns:
        str: The generated location name.
    """
    return f"Win {count} Expedition" if count == 1 else f"Win {count} Expeditions"


def location_name_kill_bonus(
    nightlord: str, index: int, character: Optional[str] = None, everdark: bool = False
) -> str:
    """Generates the location name for one of the bonus checks (see game_data.
    NIGHTLORD_BONUS_INDICES/checks_per_boss) that fire together, alongside the existing "Defeat X" location, on a
    Nightlord's first valid defeat - NOT a cumulative kill counter (index has nothing to do with
    how many times the boss has been killed; it just distinguishes these locations from each
    other and from the pre-existing "Defeat X"/index-1 location). Mirrors check_style'
    per-character/boss-only shape and covers Everdark Sovereigns the same way location_name_everdark
    does.

    Args:
        nightlord (str): Nightlord name.
        index (int): which bonus check this is (2-10, per NIGHTLORD_BONUS_INDICES) - purely a
            distinguishing label, not a count of anything.
        character (str, optional): Nightreign character name, in BossWithCharacter mode.
        everdark (bool): whether this is the Nightlord's Everdark Sovereign form.

    Returns:
        str: The generated location name.
    """
    prefix = f"Defeat Everdark {nightlord}" if everdark else f"Defeat {nightlord}"
    if character is not None:
        return f"{prefix} as {character} (Bonus {index})"
    return f"{prefix} (Bonus {index})"


def location_name_night1(
    nightlord: str, character: Optional[str] = None, everdark: bool = False
) -> str:
    """Generates the location name for the (single, non-cumulative) Night 1 Clear check - fires on
    defeating the Nightlord's mid-run Night 1 boss, detected via the day/night phase transition
    (see memory_reader.DAY_NIGHT_PHASE_OFFSET), independent of whether the Nightlord itself is
    later defeated. Exactly one per Nightlord (or Nightlord x character), when night_checks is on.

    Args:
        nightlord (str): Nightlord name.
        character (str, optional): Nightreign character name, in BossWithCharacter mode.
        everdark (bool): whether this is the Nightlord's Everdark Sovereign form.

    Returns:
        str: The generated location name.
    """
    subject = f"Everdark {nightlord}" if everdark else nightlord
    if character is not None:
        return f"Clear Night 1 vs {subject} as {character}"
    return f"Clear Night 1 vs {subject}"


def location_name_night2(
    nightlord: str, character: Optional[str] = None, everdark: bool = False
) -> str:
    """Generates the location name for the (single, non-cumulative) Night 2 Clear check - fires on
    a successful transition out of the Nightlord's Night 2 fight (see game_data.DAY_PHASE_DAY_3),
    independent of the Nightlord Bonus checks above (a different detection mechanism for a related
    event). Exactly one per Nightlord (or Nightlord x character), when night_checks is on.

    Args:
        nightlord (str): Nightlord name.
        character (str, optional): Nightreign character name, in BossWithCharacter mode.
        everdark (bool): whether this is the Nightlord's Everdark Sovereign form.

    Returns:
        str: The generated location name.
    """
    subject = f"Everdark {nightlord}" if everdark else nightlord
    if character is not None:
        return f"Clear Night 2 vs {subject} as {character}"
    return f"Clear Night 2 vs {subject}"


# One location per (character x Nightlord), plus one boss-only location per Nightlord, plus the
# same two shapes again for Everdark (over EVERDARK_NIGHTLORDS, which excludes Night Aspect) - the
# full matrix regardless of a player's options (World.create_regions() filters it per-player).
# Each table is appended after the last, never interleaved, so ids never shift for older seeds.
_per_character_table = {
    location_name(character, nightlord): LocationData(BASE_ID + i)
    for i, (character, nightlord) in enumerate(
        (character, nightlord) for character in CHARACTERS for nightlord in NIGHTLORDS
    )
}
_boss_only_table = {
    location_name_boss_only(nightlord): LocationData(BASE_ID + len(_per_character_table) + i)
    for i, nightlord in enumerate(NIGHTLORDS)
}
_everdark_per_character_table = {
    location_name_everdark(character, nightlord): LocationData(
        BASE_ID + len(_per_character_table) + len(_boss_only_table) + i
    )
    for i, (character, nightlord) in enumerate(
        (character, nightlord) for character in CHARACTERS for nightlord in EVERDARK_NIGHTLORDS
    )
}
_everdark_boss_only_table = {
    location_name_everdark_boss_only(nightlord): LocationData(
        BASE_ID + len(_per_character_table) + len(_boss_only_table)
        + len(_everdark_per_character_table) + i
    )
    for i, nightlord in enumerate(EVERDARK_NIGHTLORDS)
}
_win_count_table = {
    location_name_win_count(count): LocationData(
        BASE_ID + len(_per_character_table) + len(_boss_only_table)
        + len(_everdark_per_character_table) + len(_everdark_boss_only_table) + i
    )
    for i, count in enumerate(WIN_COUNT_THRESHOLDS)
}

# Extra check-density families (kill-bonus, Night 1/Night 2 clear) - each gets the same 4 shapes as
# the tables above (per-character/boss-only x base/Everdark), built via two small shared helpers
# (_append_family for kill-bonus's index list; _append_single for Night 1/Night 2 Clear, which have
# no such dimension) instead of near-duplicate comprehensions. `_extra_tables` tracks every table
# built so far (seeded with the 5 above), plus _reserve_ids() for retired ranges, purely so each new
# table's id range starts right after the last one - strict append order, so ids never shift for
# older seeds regardless of which families a given slot actually uses.
_extra_tables: list[dict] = [
    _per_character_table, _boss_only_table, _everdark_per_character_table,
    _everdark_boss_only_table, _win_count_table,
]


# Ids skipped by _reserve_ids() so far (retired families whose range must stay unused).
_reserved_id_count = 0


def _next_id() -> int:
    return BASE_ID + sum(len(table) for table in _extra_tables) + _reserved_id_count


def _reserve_ids(count: int) -> None:
    """Skips `count` ids at the current end of the layout without adding any names, so a dropped
    family's range is never reused and every later table keeps its ids."""
    global _reserved_id_count
    _reserved_id_count += count


def _append_family(name_fn, characters: tuple, nightlords: list, thresholds, everdark: bool = False) -> dict:
    start = _next_id()
    table = {
        name_fn(nightlord, count, character, everdark): LocationData(start + i)
        for i, (character, nightlord, count) in enumerate(
            (character, nightlord, count)
            for character in characters
            for nightlord in nightlords
            for count in thresholds
        )
    }
    _extra_tables.append(table)
    return table


def _append_single(name_fn, characters: tuple, nightlords: list, everdark: bool = False) -> dict:
    """Like _append_family, but for a family with exactly one location per (nightlord, character)
    pair - no threshold/index dimension at all (Night 1/Night 2 Clear)."""
    start = _next_id()
    table = {
        name_fn(nightlord, character, everdark): LocationData(start + i)
        for i, (character, nightlord) in enumerate(
            (character, nightlord) for character in characters for nightlord in nightlords
        )
    }
    _extra_tables.append(table)
    return table


_kill_bonus_per_character_table = _append_family(
    location_name_kill_bonus, tuple(CHARACTERS), NIGHTLORDS, _ORIGINAL_BONUS_INDICES
)
_kill_bonus_boss_only_table = _append_family(
    location_name_kill_bonus, (None,), NIGHTLORDS, _ORIGINAL_BONUS_INDICES
)
_kill_bonus_everdark_per_character_table = _append_family(
    location_name_kill_bonus, tuple(CHARACTERS), EVERDARK_NIGHTLORDS, _ORIGINAL_BONUS_INDICES,
    everdark=True,
)
_kill_bonus_everdark_boss_only_table = _append_family(
    location_name_kill_bonus, (None,), EVERDARK_NIGHTLORDS, _ORIGINAL_BONUS_INDICES, everdark=True
)

_night1_per_character_table = _append_single(location_name_night1, tuple(CHARACTERS), NIGHTLORDS)
_night1_boss_only_table = _append_single(location_name_night1, (None,), NIGHTLORDS)
_night1_everdark_per_character_table = _append_single(
    location_name_night1, tuple(CHARACTERS), EVERDARK_NIGHTLORDS, everdark=True
)
_night1_everdark_boss_only_table = _append_single(
    location_name_night1, (None,), EVERDARK_NIGHTLORDS, everdark=True
)

_night2_per_character_table = _append_single(location_name_night2, tuple(CHARACTERS), NIGHTLORDS)
_night2_boss_only_table = _append_single(location_name_night2, (None,), NIGHTLORDS)
_night2_everdark_per_character_table = _append_single(
    location_name_night2, tuple(CHARACTERS), EVERDARK_NIGHTLORDS, everdark=True
)
_night2_everdark_boss_only_table = _append_single(
    location_name_night2, (None,), EVERDARK_NIGHTLORDS, everdark=True
)

# Retired id range: 1980 ids (3941432-3943411) once used by the Weak/Strong Reward checks, dropped
# for good on 2026-11-24. Never reuse them - an old seed may still hold them - and keep them here
# so the extended kill-bonus tables below keep their ids (pinned by test_location_ids.py).
_reserve_ids(1980)

# Bonus indices 6-10 (checks_per_boss above the old fixed 5) - appended last, see
# _ORIGINAL_BONUS_INDICES.
_kill_bonus_extended_per_character_table = _append_family(
    location_name_kill_bonus, tuple(CHARACTERS), NIGHTLORDS, _EXTENDED_BONUS_INDICES
)
_kill_bonus_extended_boss_only_table = _append_family(
    location_name_kill_bonus, (None,), NIGHTLORDS, _EXTENDED_BONUS_INDICES
)
_kill_bonus_extended_everdark_per_character_table = _append_family(
    location_name_kill_bonus, tuple(CHARACTERS), EVERDARK_NIGHTLORDS, _EXTENDED_BONUS_INDICES,
    everdark=True,
)
_kill_bonus_extended_everdark_boss_only_table = _append_family(
    location_name_kill_bonus, (None,), EVERDARK_NIGHTLORDS, _EXTENDED_BONUS_INDICES, everdark=True
)

location_table = {}
for _table in _extra_tables:
    location_table.update(_table)

location_name_to_id = {name: data.id for name, data in location_table.items()}
lookup_id_to_name = {data.id: name for name, data in location_table.items()}
