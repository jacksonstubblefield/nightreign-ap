"""Static game data for Nightreign: bosses, characters, event flags and check/item tables.

Memory AOBs and offsets for the client's write paths are in memory_offsets.py.
"""

from typing import Optional

# Character class ID
CHARACTER_CLASS_NAMES = {
    50000: "Wylder",
    50100: "Guardian",
    50200: "Ironeye",
    50300: "Duchess",
    50400: "Raider",
    50500: "Revenant",
    50600: "Recluse",
    50700: "Executor",
    50800: "Scholar",
    50900: "Undertaker",
}
CHARACTERS = list(CHARACTER_CLASS_NAMES.values())

# Nightlord ID. Keys are bases on multiples of 10; each boss matches base..base+DRIFT_TOLERANCE, so
# the windows tile without overlapping. Every boss can also read as DLC_BOSS_ID_OFFSET + its base
# (the DLC prefixes "10"), so Balancers/Dreglord sit at 80/90 here even though only their 10xx form
# has been seen. Raw ids actually sighted live are in OBSERVED_BOSS_IDS.
KNOWN_BOSS_IDS = {
    0: "Tricephalos",
    10: "Gaping Jaw",
    20: "Sentient Pest",
    30: "Augur",
    40: "Equilibrious Beast",
    50: "Darkdrift Knight",
    60: "Fissure in the Fog",
    70: "Night Aspect",
    80: "Balancers",
    90: "Dreglord",
}
DLC_BOSS_ID_OFFSET = 1000
# Every raw boss_id actually read in a live run, kept even when it already falls inside a
# window - test_boss_ids.py checks each still resolves to the right boss. Also the fallback for
# raws outside every window: boss_id_candidates() matches these exactly when no window does.
OBSERVED_BOSS_IDS = {
    2: "Tricephalos",
    12: "Gaping Jaw",
    22: "Sentient Pest",
    23: "Sentient Pest",
    32: "Augur",
    43: "Equilibrious Beast",
    53: "Darkdrift Knight",
    61: "Fissure in the Fog",
    65: "Fissure in the Fog",        # user-reported 2026-10-08
    73: "Night Aspect",
    1060: "Fissure in the Fog",
    1074: "Night Aspect",        # user-reported 2026-10-02, DLC map
    1080: "Balancers",
    1084: "Balancers",           # user-reported 2026-10-02, Wylder, non-Everdark
    1090: "Dreglord",
    1095: "Dreglord",            # user-reported 2026-10-07, Duchess, non-Everdark
}
# Drift is upward only: every sighting so far reads base+0..base+5, never below base. Each base
# covers base..base+9, so the windows tile 0-99 / 1000-1099 with no gaps.
DRIFT_TOLERANCE = 9


def boss_id_candidates(raw: int, tolerance: int = DRIFT_TOLERANCE) -> set:
    """Boss names whose KNOWN_BOSS_IDS window (base..base+tolerance, or the same window shifted
    by DLC_BOSS_ID_OFFSET) contains raw; failing that, an exact OBSERVED_BOSS_IDS match for raws
    sighted live outside every window."""
    candidates = {
        name for base, name in KNOWN_BOSS_IDS.items()
        for offset in (0, DLC_BOSS_ID_OFFSET)
        if 0 <= raw - (base + offset) <= tolerance
    }
    if not candidates and raw in OBSERVED_BOSS_IDS:
        candidates = {OBSERVED_BOSS_IDS[raw]}
    return candidates

# +0xB50 reads this sentinel when no boss is selected (hub/menu). It sits just below
# Tricephalos's (base 0) window, but is still checked explicitly before window-matching so it
# reports "unset" rather than "unknown" - see memory_reader.py.
UNSET_SENTINEL = -1


def nightlord_roster() -> list:
    """Ordered, de-duplicated Nightlord names (ascending boss_id)."""
    seen = set()
    names = []
    for _boss_id, name in sorted(KNOWN_BOSS_IDS.items()):
        if name not in seen:
            seen.add(name)
            names.append(name)
    return names


NIGHTLORDS = nightlord_roster()

# Nightlords that do not start unlocked (minus DLC)
ACCESS_NIGHTLORDS = list(NIGHTLORDS)

# Nightlords with an Everdark Sovereign variant: all except each campaign's finale boss (Night
# Aspect for the base game, Dreglord for the DLC), whose menu entry has no Everdark option.
EVERDARK_NIGHTLORDS = [name for name in NIGHTLORDS if name not in ("Night Aspect", "Dreglord")]


def nightlord_entry(nightlord: str, everdark: bool = False) -> str:
    """The boss's display/IncludedNightlords name: "Everdark X" for an Everdark Sovereign, else X."""
    return f"Everdark {nightlord}" if everdark else nightlord


# Access item names are built only by these two helpers (Items.py, __init__.py, tracker.py and
# client.py all go through them), so the naming can't drift between generation and the client.
def boss_access_item(nightlord: str, everdark: bool = False) -> str:
    """Item that grants access to a Nightlord, or with everdark to its Everdark Sovereign - a
    separate boss with its own item. The caller decides whether the boss has an Everdark form."""
    return f"{nightlord_entry(nightlord, everdark)} Access"


def character_access_item(character: str) -> str:
    return f"{character} Character Access"


def missing_access(
    owned: set, nightlord: Optional[str], everdark: bool, character: Optional[str],
    gate_boss_access: bool, gate_character_access: bool,
) -> tuple[Optional[str], Optional[str]]:
    """(missing boss Access item, missing Character Access item) for a boss/character pair, each
    None when owned, ungated, or not asked about (nightlord/character None). `owned` must already
    include the freed starting boss/character entries (client.py's _owned_item_names)."""
    missing_boss = missing_character = None
    if gate_boss_access and nightlord is not None:
        item = boss_access_item(nightlord, everdark)
        missing_boss = None if item in owned else item
    if gate_character_access and character is not None:
        item = character_access_item(character)
        missing_character = None if item in owned else item
    return missing_boss, missing_character


# Everdark Sovereigns are separate bosses from their base Nightlord (own checks, own Access item),
# so each is its own IncludedNightlords entry. ALL_NIGHTLORD_ENTRIES is that option's valid_keys.
EVERDARK_NIGHTLORD_ENTRIES = [nightlord_entry(name, everdark=True) for name in EVERDARK_NIGHTLORDS]
ALL_NIGHTLORD_ENTRIES = NIGHTLORDS + EVERDARK_NIGHTLORD_ENTRIES

# Known event flags that unlock bosses. Flag 110 unlocks all six secondary bosses as one batch.
EVENT_FLAG_SECONDARY_BOSSES = 110
EVENT_FLAG_NIGHT_ASPECT = 115

# Event flags for ACCESS_NIGHTLORDS. Balancers and Dreglord have no working EventFlag (several
# candidates were tried), so gate_boss_access can't make them selectable in game. The
# unlock_all_bosses_in_game option covers them: it patches the Expeditions menu's selectability
# check directly (memory_reader.ACCESS_ALL_BOSSES_AOB / memory_writer.set_all_bosses_unlocked).
ACCESS_ITEM_EVENT_FLAGS = {
    boss_access_item(name): (EVENT_FLAG_NIGHT_ASPECT if name == "Night Aspect"
                             else EVENT_FLAG_SECONDARY_BOSSES)
    for name in ACCESS_NIGHTLORDS
    if name not in ("Tricephalos", "Balancers", "Dreglord")
}


def starting_free_nightlords(starting_boss: str) -> list:
    """List of Nightlords that start unlocked for a given starting boss.
    """
    return [starting_boss]


def starting_free_everdark_nightlords(starting_boss: str) -> list:
    """List of Everdark Sovereigns that start unlocked for a given starting boss. Only non-empty
    when starting_boss is itself an Everdark choice: "everdark_tricephalos" frees Everdark
    Tricephalos only, not base Tricephalos.
    """
    return [starting_boss]


# Event flags that unlock playable characters, one per character (unlike the batched boss flags).
# 6031, 6037, 6038 and 6039 were confirmed in game; the rest follow the same sequential pattern,
# which matches https://soulsmodding.com/doku.php?id=nr-refmat:event-flag-list.
CHARACTER_EVENT_FLAGS = {
    "Wylder": 6030,
    "Duchess": 6031,
    "Raider": 6032,
    "Executor": 6033,
    "Recluse": 6034,
    "Ironeye": 6035,
    "Guardian": 6036,
    "Revenant": 6037,
    "Scholar": 6038,
    "Undertaker": 6039,
}

# The Forsaken Hollows characters. Their flag only sticks once a save is loaded (e.g. in the
# Roundtable Hold); a write from the main menu, or before the save finishes loading, is lost, so
# client.py re-fires these on every hub visit rather than trusting the one-shot sync.
DLC_CHARACTERS = ["Scholar", "Undertaker"]

# Every character can be gated, since each has its own flag above.
ACCESS_CHARACTERS = list(CHARACTERS)

# Same shape as ACCESS_ITEM_EVENT_FLAGS (access item name -> flag), so client.py's
# _sync_event_flags can treat both dicts identically.
CHARACTER_ACCESS_EVENT_FLAGS = {
    character_access_item(name): flag for name, flag in CHARACTER_EVENT_FLAGS.items()
}


def starting_free_characters(starting_character: str) -> list:
    """List of characters that start unlocked for a given starting character.
    """
    return [starting_character]


# --- Win-count checks ---
# Cumulative "Win N Expeditions" locations, counted across all bosses/characters. The count lives
# in the per-seed run state file, so it starts over for a new seed.
WIN_COUNT_UP_TO_MIN = 10
WIN_COUNT_UP_TO_MAX = 50
# Win-count checks above this many wins are excluded from progression, so other players are never
# stuck waiting on a player to grind the same unlocked boss/character for 10+ wins.
WIN_COUNT_PROGRESSION_MAX = 5

# Every threshold any win_count_up_to in [MIN, MAX] can produce: 1, 2, 3, 5, 7, then every integer
# from MIN to MAX (any of them can be a slot's final, non-multiple-of-5 threshold). Locations.py
# builds its id table from this, and create_regions() picks each slot's subset, so ids never shift.
WIN_COUNT_THRESHOLDS = (1, 2, 3, 5, 7) + tuple(range(WIN_COUNT_UP_TO_MIN, WIN_COUNT_UP_TO_MAX + 1))


def win_count_threshold_list(up_to: int) -> list:
    """The actual thresholds to generate checks for, given an up_to value: 1, 2, 3, 5, 7, 10, then
    every multiple of 5 up to `up_to`, plus `up_to` itself if it isn't already a multiple of 5 -
    e.g. up_to=21 -> [1, 2, 3, 5, 7, 10, 15, 20, 21]; up_to=24 -> [..., 15, 20, 24]; up_to=25 ->
    [..., 15, 20, 25] (25 is already a multiple of 5, so no extra entry).
    """
    thresholds = [1, 2, 3, 5, 7, 10]
    step = 15
    while step <= up_to:
        thresholds.append(step)
        step += 5
    if up_to % 5 != 0:
        thresholds.append(up_to)
    return thresholds


# --- Nightlord bonus checks ---
# checks_per_boss checks per Nightlord (or Nightlord x character, following check_style), all sent
# together on the FIRST valid defeat, not a kill counter. Index 1 is the "Defeat X" location itself;
# indices 2..checks_per_boss are bonus locations (Locations.py's location_name_kill_bonus).
# NIGHTLORD_BONUS_INDICES is every index any slot can use; a slot generates bonus_indices(n).
CHECKS_PER_BOSS_MAX = 10
CHECKS_PER_BOSS_DEFAULT = 5
NIGHTLORD_BONUS_INDICES = tuple(range(2, CHECKS_PER_BOSS_MAX + 1))


def bonus_indices(checks_per_boss: int) -> tuple:
    """The bonus indices a slot with this checks_per_boss generates (empty at 1 - just "Defeat X")."""
    return tuple(range(2, checks_per_boss + 1))


# --- Day/night phase (Night 1 / Night 2 clear checks) ---
# memory_reader's DAY_NIGHT_PHASE_OFFSET cycles Day 1 -> Night 1 -> Day 2 -> Night 2 -> Day 3 (the
# Nightlord arena), then 5 in the lobby, and resets each Expedition. Night 1 Clear fires on the
# Night 1 boss kill (1->2); Night 2 Clear fires on the Night 2 boss kill (3->4, ~20-60s after it),
# not on reaching the Night 2 arena (2->3). Day 3 holds through the whole Nightlord fight. Each
# Nightlord (or Nightlord x character) gets one Night 1 and one Night 2 Clear location.
DAY_PHASE_DAY_1 = 0
DAY_PHASE_NIGHT_1 = 1
DAY_PHASE_DAY_2 = 2
DAY_PHASE_NIGHT_2 = 3
DAY_PHASE_DAY_3 = 4


def is_nightlord_kill_tick(
    last_buff_picks: Optional[int], buff_picks: Optional[int], day_phase: Optional[int]
) -> bool:
    """True when memory_reader's buff-pick counter (BUFF_PICK_COUNTER_OFFSET) just rose while in the
    Day 3 Nightlord arena - the game ticks that counter once on the Nightlord kill itself.

    This is the primary win signal, with the outcome pulse (OUTCOME_PULSE_OFFSET) as a fallback,
    because the pulse never fires for Night Aspect: its ending/credits path skips the normal result
    flow. The counter ticks a few seconds before the pulse, and Night Aspect's phase-1 end does not
    tick it. The Day 3 arena holds only the Nightlord, so no other buff pick should land in this
    phase. last_buff_picks is None on the first in-run read (a baseline, never an edge), so
    connecting mid-fight can't misfire."""
    return (
        day_phase == DAY_PHASE_DAY_3
        and last_buff_picks is not None
        and buff_picks is not None
        and buff_picks > last_buff_picks
    )


def is_night_aspect_clear(baseline: Optional[int], current: Optional[int]) -> bool:
    """Backup Night Aspect win signal: True when memory_reader's wins counter
    (NIGHT_ASPECT_CLEAR_COUNTER_OFFSET) is exactly one above its value at Nightlord-arena entry.
    It goes +1 on a Night Aspect win and stays put on a wipe. Only consulted when the arena's boss
    is Night Aspect, which has no outcome pulse, so this covers setups where the buff-pick counter
    never moves (seen in a co-op host's log). A single byte read, so 255->0 counts as +1. baseline
    is None when the arena entry reading failed, which never counts."""
    return baseline is not None and current is not None and (current - baseline) % 256 == 1


# --- Metaprogression (Progressive Level / Progressive Flask) ---
# What every Expedition starts at before any Progressive copies. 3 flasks was read in the
# Roundtable Hold, not yet compared across characters.
STARTING_LEVEL = 1
STARTING_MAX_FLASKS = 3
LEVEL_CAP = 15
# Well short of the game's own 20: picking up a flask charge while at 20 pops a debug text box,
# so leave in-run pickups plenty of room above the floor.
MAX_FLASK_FLOOR_CAP = 10

# Item names, in item id order - new ones are appended (Items.py derives item ids from this order).
PROGRESSIVE_LEVEL = "Progressive Level"
PROGRESSIVE_FLASK = "Progressive Flask"
METAPROGRESSION_ITEMS = (PROGRESSIVE_LEVEL, PROGRESSIVE_FLASK)


def level_floor(copies: int) -> int:
    """The lowest level the client lets the player sit at with `copies` Progressive Levels."""
    return min(STARTING_LEVEL + copies, LEVEL_CAP)


def max_flask_floor(copies: int) -> int:
    """The fewest max flask charges the client lets the player start with, given `copies`
    Progressive Flasks."""
    return min(STARTING_MAX_FLASKS + copies, MAX_FLASK_FLOOR_CAP)


# --- Currencies ---
# The currencies the client can grant (memory_offsets.CURRENCY_COUNTER_OFFSETS uses these keys).
CURRENCIES = ("Murk", "Runes", "Sovereign Sigil")

# Currency filler items, keyed by item name (see Items.py): (currency, amount granted, weight).
# Weight is relative within the same currency only - once __init__.py's get_filler_item_name()
# picks a currency, it picks which bundle by these weights, so a currency with several bundles
# isn't any more common overall than one with a single item.
# Runes: 5,000 is about one early level (level 2 costs 3,698); a Heroic Rune Bundle takes a fresh
# character to roughly level 7 (89,633 total, level 8 is 121,770). Murk weights are placeholders
# pending real play-calibration; Sovereign Sigils are a single fixed bundle of 6.
CURRENCY_BUNDLES = {
    "Rune Bundle": ("Runes", 5000, 95),
    "Heroic Rune Bundle": ("Runes", 100000, 5),
    "Murk Bundle": ("Murk", 500, 60),
    "Large Murk Bundle": ("Murk", 1000, 30),
    "Titanic Murk Bundle": ("Murk", 5000, 10),
    "Sovereign Sigil Bundle": ("Sovereign Sigil", 6, 1),
}


def currency_bundle_names(currency: str) -> list:
    """Every CURRENCY_BUNDLES item name that grants `currency`, in table order."""
    return [name for name, (bundle_currency, _amount, _weight) in CURRENCY_BUNDLES.items()
            if bundle_currency == currency]


def bundles_for_amount(currency: str, amount: int) -> list:
    """Fewest bundle items of `currency` adding up to `amount`, largest first - e.g. Murk 12,000 ->
    2 Titanic + 2 Large. Any remainder smaller than the smallest bundle is dropped, so the result
    can total slightly less than `amount` (Murk always comes out exact for multiples of 500)."""
    bundles = sorted(currency_bundle_names(currency), key=lambda name: -CURRENCY_BUNDLES[name][1])
    result = []
    for name in bundles:
        size = CURRENCY_BUNDLES[name][1]
        count, amount = divmod(amount, size)
        result += [name] * count
    return result


# --- Status-effect traps (see client.py's _deliver_pending_traps) ---
# Trap item name -> (SpEffect id, applications), applied to the player through
# memory_offsets.SPEFFECT_CALL_AOB. The ids are the strongest weapon-buildup tiers ("Scarlet Rot
# Type 1|6 75 Strongest", "Poison Type 1|6 90 Strongest", "Frost Type 1|6 80", "Madness Type 1|6
# 80"): each application adds that much buildup to the player's own bar. Each trap stacks
# TRAP_APPLICATIONS of them so even a heavily resistance-boosted character procs; applications past
# the proc are harmless. TRAP_APPLY_INTERVAL is the tested spacing; applying the same id twice
# with no gap hasn't been tried.
# Sleep is different: a SpEffect only lands on its own caller with effectTargetSelfTarget (+0x16C
# bit 2) and TargetSelf (+0x15F bit 0) set, and every weapon/enemy sleep row leaves them clear.
# 6820502 is the only sleep row with both bits (sleep power 40), so it needs
# SLEEP_TRAP_APPLICATIONS to reach roughly the same buildup.
# New traps are appended - Items.py derives item ids from this order.
TRAP_APPLICATIONS = 8
SLEEP_TRAP_APPLICATIONS = 20
TRAP_APPLY_INTERVAL = 0.5
STATUS_TRAPS = {
    "Scarlet Rot Trap": (6605, TRAP_APPLICATIONS),
    "Poison Trap": (6505, TRAP_APPLICATIONS),
    "Sleep Trap": (6820502, SLEEP_TRAP_APPLICATIONS),
    "Frostbite Trap": (6705, TRAP_APPLICATIONS),
    "Madness Trap": (6755, TRAP_APPLICATIONS),
}
