"""Nightreign Options
"""

# Native Imports
from dataclasses import dataclass

# Outside Imports
from Options import Choice, OptionGroup, OptionSet, PerGameCommonOptions, Range, Toggle

# Local Imports
from .game_data import (ALL_NIGHTLORD_ENTRIES, CHARACTERS, CHECKS_PER_BOSS_DEFAULT,
                        CHECKS_PER_BOSS_MAX, EVERDARK_NIGHTLORDS, LEVEL_CAP, MAX_FLASK_FLOOR_CAP,
                        NIGHTLORDS, STARTING_LEVEL, STARTING_MAX_FLASKS, STATUS_TRAPS,
                        WIN_COUNT_UP_TO_MAX, WIN_COUNT_UP_TO_MIN)


class IncludedCharacters(OptionSet):
    """Which characters to generate location checks for.
    """

    display_name = "Included Characters"
    valid_keys = frozenset(CHARACTERS)
    default = frozenset(CHARACTERS)


class IncludedNightlords(OptionSet):
    """Which Nightlords to generate location checks for. All included by default, including Everdark.
    """

    display_name = "Included Nightlords"
    valid_keys = frozenset(ALL_NIGHTLORD_ENTRIES)
    default = frozenset(ALL_NIGHTLORD_ENTRIES)


class CheckStyle(Choice):
    """Boss: each boss has a single check for defeating it, regardless of character.
    Boss per Character: each boss has a check for defeating it with each included character.
    """

    display_name = "Check Style"
    option_boss = 0
    option_boss_per_character = 1
    default = 0


class ChecksPerBoss(Range):
    """How many checks defeating a boss sends, all at once on the first defeat (per character, with
    Check Style set to Boss per Character).
    """

    display_name = "Checks per Boss"
    range_start = 1
    range_end = CHECKS_PER_BOSS_MAX
    default = CHECKS_PER_BOSS_DEFAULT


class NightChecks(Toggle):
    """If enabled, each boss also has a check for clearing Night 1 and one for clearing Night 2 of
    an expedition against it (per character, with Check Style set to Boss per Character).
    """

    display_name = "Night Checks"
    default = 1


class StartingBoss(Choice):
    """Which Nightlord starts unlocked, before receiving any Access items - or "random" to have
    the generator pick one for this slot.
    """

    display_name = "Starting Boss"
    option_tricephalos = 0
    option_gaping_jaw = 1
    option_sentient_pest = 2
    option_augur = 3
    option_equilibrious_beast = 4
    option_darkdrift_knight = 5
    option_fissure_in_the_fog = 6
    option_night_aspect = 7
    option_balancers = 8
    option_dreglord = 9
    option_everdark_tricephalos = 10
    option_everdark_gaping_jaw = 11
    option_everdark_sentient_pest = 12
    option_everdark_augur = 13
    option_everdark_equilibrious_beast = 14
    option_everdark_darkdrift_knight = 15
    option_everdark_fissure_in_the_fog = 16
    option_everdark_balancers = 17
    default = 0

    # Set when the player's YAML said "random" (including a weighted pick that landed on "random").
    # Choice.from_text resolves "random" over every option value, everdark_* included, before
    # included_nightlords is known - so __init__.py's generate_early() re-rolls with self.random
    # over only this slot's included entries instead of trusting that pick.
    randomized: bool = False

    @classmethod
    def from_text(cls, text: str) -> "StartingBoss":
        option = super().from_text(text)
        option.randomized = text.lower() == "random"
        return option


# option_* values above are positionally mapped to game_data.NIGHTLORDS order (world code resolves
# a chosen value via NIGHTLORDS[value]) - this catches drift if the roster is ever reordered/edited.
assert [StartingBoss.name_lookup[i] for i in range(len(NIGHTLORDS))] == [
    name.lower().replace(" ", "_") for name in NIGHTLORDS
], "StartingBoss option values must stay in sync with game_data.NIGHTLORDS order."

# The everdark_* block right after continues positionally over EVERDARK_NIGHTLORDS (world code
# resolves a value >= len(NIGHTLORDS) via EVERDARK_NIGHTLORDS[value - len(NIGHTLORDS)]).
assert [
    StartingBoss.name_lookup[len(NIGHTLORDS) + i] for i in range(len(EVERDARK_NIGHTLORDS))
] == [
    "everdark_" + name.lower().replace(" ", "_") for name in EVERDARK_NIGHTLORDS
], "StartingBoss's everdark_* option values must stay in sync with game_data.EVERDARK_NIGHTLORDS order."


class GateBossAccess(Toggle):
    """If enabled, every Nightlord other than your chosen starting boss requires receiving that
    Nightlord's Access item before it counts as yours.
    """

    display_name = "Gate Boss Access Behind Items"
    default = 1


class UnlockAllBossesInGame(Toggle):
    """For new files: this ensures that bosses are unlocked in-game, bypassing the natural
    progression that Fromsoft intended for the player to follow.

    This permanently alters files - highly recommended you not use this option for a file you 
    intend to play online.
    """

    display_name = "Unlock for me"
    default = 0

    
class GateCharacterAccess(Toggle):
    """If enabled, receive access to characters from the multiworld.
    If disabled, all characters are available from the start.
    """

    display_name = "Gate Character Access Behind Items"
    default = 0


class StartingCharacter(Choice):
    """If character access is gated, this is the character you start with.

    DLC characters are a bit finnicky, so read setup.md before choosing random or DLC characters.
    """

    display_name = "Starting Character"
    option_wylder = 0
    option_guardian = 1
    option_ironeye = 2
    option_duchess = 3
    option_raider = 4
    option_revenant = 5
    option_recluse = 6
    option_executor = 7
    option_scholar = 8
    option_undertaker = 9
    default = 0

    # Same as StartingBoss.randomized: Choice.from_text resolves "random" over all ten characters,
    # so generate_early() re-rolls over this slot's included_characters instead.
    randomized: bool = False

    @classmethod
    def from_text(cls, text: str) -> "StartingCharacter":
        option = super().from_text(text)
        option.randomized = text.lower() == "random"
        return option


# option_* values above are positionally mapped to game_data.CHARACTERS order (world code resolves
# a chosen value via CHARACTERS[value]) - this catches drift if the roster is ever reordered/edited.
assert [StartingCharacter.name_lookup[i] for i in range(len(CHARACTERS))] == [
    name.lower().replace(" ", "_") for name in CHARACTERS
], "StartingCharacter option values must stay in sync with game_data.CHARACTERS order."


class ReceiveWeapons(Toggle):
    """If enabled, includes randomized weapons as filler items.
    """

    display_name = "Receive Weapons"
    default = 1


class WeaponPool(Choice):
    """Which weapons a received "Randomized Weapon" can turn into. Only matters with Receive
    Weapons on.

    "Any": any weapon.

    "Character Preferred": usually (see Preferred Weapon Chance) a weapon type suited to the
    character you're playing when the weapon is delivered (e.g. Recluse gets staves and seals,
    Raider gets colossal weapons); otherwise any weapon.
    """

    display_name = "Weapon Pool"
    option_any = 0
    option_character_preferred = 1
    default = 0


class PreferredWeaponChance(Range):
    """With Weapon Pool set to Character Preferred, the percent chance a received weapon is one
    of your character's preferred types. The rest are any weapon. 100 means preferred types only and
    some weapons can never be dropped (nobody prefers torches).
    """

    display_name = "Preferred Weapon Chance"
    range_start = 0
    range_end = 100
    default = 85


class ReceiveTalismans(Toggle):
    """If enabled, includes randomized talismans as filler items.
    """

    display_name = "Receive Talismans"
    default = 1


class ReceiveMurk(Toggle):
    """If enabled, receive Murk.
    """

    display_name = "Receive Murk"
    default = 1


class StartingMurk(Range):
    """Default is 12,000 Murk, or 20 relic rolls. To start your new save file off with a few relics.
    """

    display_name = "Starting Murk"
    range_start = 0
    range_end = 60000
    default = 12000


class ReceiveRunes(Toggle):
    """If enabled, receive runes on runs.
    """

    display_name = "Receive Runes"
    default = 1


class ReceiveSovereignSigils(Toggle):
    """If enabled, receive Sovereign Sigils on runs.
    """

    display_name = "Receive Sovereign Sigils"
    default = 1


class OtherworldOfferings(Toggle):
    """If enabled, received weapons, talismans and runes are held as offerings instead of arriving automatically. 
    Accept them whenever you need them from the client's Offerings tab or with /accept.
    """

    display_name = "Otherworld Offerings"
    default = 0


class TrapPercentage(Range):
    """Percent of filler items replaced with traps. 0 turns traps off.
    """

    display_name = "Trap Percentage"
    range_start = 0
    range_end = 100
    default = 0


class EnabledTraps(OptionSet):
    """Which traps Trap Percentage can place.

    "Scarlet Rot Trap": inflicts Scarlet Rot
    "Poison Trap": inflicts Poison
    "Sleep Trap": inflicts Sleep
    "Frostbite Trap": inflicts Frostbite
    "Madness Trap": inflicts Madness
    """

    display_name = "Enabled Traps"
    valid_keys = frozenset(STATUS_TRAPS)
    default = frozenset(STATUS_TRAPS)


class ProgressiveLevels(Range):
    """How many Progressive Level items to add to the pool. Each one you receive raises your
    minimum level in every Expedition by 1, starting from level 1 (so 6 copies means level 7). If
    your level is ever below it during an Expedition, it's raised back up. 0 turns this off.
    """

    display_name = "Progressive Levels"
    range_start = 0
    range_end = LEVEL_CAP - STARTING_LEVEL
    default = 0


class ProgressiveFlasks(Range):
    """How many Progressive Flask items to add to the pool. Each one you receive raises the max
    flask charges you start every Expedition with by 1, from 3 up to 10. Flask charges you pick up
    during the Expedition still add on top. 0 turns this off.
    """

    display_name = "Progressive Flasks"
    range_start = 0
    range_end = MAX_FLASK_FLOOR_CAP - STARTING_MAX_FLASKS
    default = 0


class WinCountChecks(Toggle):
    """If enabled, adds extra checks for winning a cumulative number of Expeditions this seed,
    regardless of which boss or character was defeated - at 1, 2, 3, 5, 7, and 10 total wins, then
    every 5 wins after that up to win_count_up_to (e.g. win_count_up_to=21 also adds 15, 20, and
    21). Never required for the goal. Only the checks up to 5 wins can hold progression items; the
    later ones only ever hold filler or traps, so nobody is stuck waiting on you to grind wins.
    """

    display_name = "Win Count Checks"
    default = 1


class WinCountUpTo(Range):
    """How many total wins to require for the last win count check, if win_count_checks is
    enabled - see WinCountChecks for how the checks below it are spaced.
    """

    display_name = "Win Count Up To"
    range_start = WIN_COUNT_UP_TO_MIN
    range_end = WIN_COUNT_UP_TO_MAX
    default = 25



class DeathLinkMode(Choice):
    """
    "Off": no DeathLink.

    "Dead": only a full death sends a DeathLink

    "Downed": being downed at all sends a DeathLink

    Can be changed while playing with the client's /deathlink command.

    New and not yet tested with other players - please report any feedback or bugs.
    """

    display_name = "Death Link"
    option_off = 0
    option_dead = 1
    option_downed = 2
    default = 0


class Goal(Choice):
    """What this slot needs to accomplish to complete its goal.

    "Night Aspect" (default): defeat Night Aspect - the vanilla game's own ending/credits boss.

    "All Bosses All Characters": defeat every boss with every included character. A titanic goal.

    "All Bosses": defeat every included Nightlord at least once, with any character.

    "Random": requires a random subset of objectives. With Check Style set to Boss per Character,
    each objective is a specific boss with a specific character; otherwise each is just a boss.

    Every goal except Night Aspect covers exactly what's in Included Nightlords and Included
    Characters, and each included Everdark Sovereign counts as its own boss.
    """

    display_name = "Goal"
    option_night_aspect = 0
    option_all_bosses_all_characters = 1
    option_all_bosses = 2
    option_random_subset = 3
    default = 0


class GoalRandomMin(Range):
    """Minimum number of objectives to require, when goal is random_subset. Each objective is a
    "Defeat X as Y" with Check Style set to Boss per Character, otherwise a "Defeat X".
    """

    display_name = "Random Goal Minimum Objectives"
    range_start = 1
    range_end = len(CHARACTERS) * len(ALL_NIGHTLORD_ENTRIES)  # the largest possible combo count.
    default = 3


class GoalRandomMax(Range):
    """Maximum number of objectives to require, when goal is random_subset. Each objective is a
    "Defeat X as Y" with Check Style set to Boss per Character, otherwise a "Defeat X".
    """

    display_name = "Random Goal Maximum Objectives"
    range_start = 1
    range_end = len(CHARACTERS) * len(ALL_NIGHTLORD_ENTRIES)
    default = 8


option_groups = [
    OptionGroup("Bosses", [
        IncludedNightlords,
        StartingBoss,
        GateBossAccess,
        UnlockAllBossesInGame,
        CheckStyle,
        ChecksPerBoss,
        NightChecks,
    ]),
    OptionGroup("Characters", [
        IncludedCharacters,
        StartingCharacter,
        GateCharacterAccess,
    ]),
    OptionGroup("Goal", [
        Goal,
        GoalRandomMin,
        GoalRandomMax,
    ]),
    OptionGroup("Items", [
        ReceiveWeapons,
        WeaponPool,
        PreferredWeaponChance,
        ReceiveTalismans,
        ReceiveMurk,
        StartingMurk,
        ReceiveRunes,
        ReceiveSovereignSigils,
        OtherworldOfferings,
    ]),
    OptionGroup("Metaprogression", [
        ProgressiveLevels,
        ProgressiveFlasks,
    ]),
    OptionGroup("Traps", [
        TrapPercentage,
        EnabledTraps,
    ]),
    OptionGroup("Extra Checks", [
        WinCountChecks,
        WinCountUpTo,
        # WeakRewardChecks,
        # StrongRewardChecks,
    ]),
    OptionGroup("Multiworld", [
        DeathLinkMode,
    ]),
]


@dataclass
class NightreignOptions(PerGameCommonOptions):
    included_characters: IncludedCharacters
    included_nightlords: IncludedNightlords
    check_style: CheckStyle
    checks_per_boss: ChecksPerBoss
    night_checks: NightChecks
    starting_boss: StartingBoss
    gate_boss_access: GateBossAccess
    unlock_all_bosses_in_game: UnlockAllBossesInGame
    starting_character: StartingCharacter
    gate_character_access: GateCharacterAccess
    receive_weapons: ReceiveWeapons
    weapon_pool: WeaponPool
    preferred_weapon_chance: PreferredWeaponChance
    receive_talismans: ReceiveTalismans
    receive_murk: ReceiveMurk
    starting_murk: StartingMurk
    receive_runes: ReceiveRunes
    receive_sovereign_sigils: ReceiveSovereignSigils
    otherworld_offerings: OtherworldOfferings
    progressive_levels: ProgressiveLevels
    progressive_flasks: ProgressiveFlasks
    trap_percentage: TrapPercentage
    enabled_traps: EnabledTraps
    win_count_checks: WinCountChecks
    win_count_up_to: WinCountUpTo
    # weak_reward_checks: WeakRewardChecks
    # strong_reward_checks: StrongRewardChecks
    goal: Goal
    goal_random_min: GoalRandomMin
    goal_random_max: GoalRandomMax
    death_link: DeathLinkMode
