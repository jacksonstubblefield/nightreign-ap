"""Archipelago client for Elden Ring Nightreign.

Polls the running game through memory_reader.py (poll_loop, one _tick_* method per feature) and
writes to it through memory_writer.py.

Checks:
- Defeating a Nightlord sends "Defeat X" (or "Defeat Everdark X" for an included Everdark
  Sovereign, which is its own boss with its own Access item), plus checks_per_boss - 1 bonus
  locations, all on the first valid defeat. Wins are detected once per Expedition by
  _trigger_win from three signals: the buff-pick counter ticking in the Day 3 Nightlord arena
  (game_data.is_nightlord_kill_tick), the outcome pulse's rising edge, and, for Night Aspect,
  which never fires the pulse, the GameDataMan wins counter (game_data.is_night_aspect_clear).
- Night 1 / Night 2 Clear fire on the day/night phase's 1->2 and 3->4 transitions.
- "Win N Expeditions" counts every real win in the per-seed run state (run_state.py), whatever
  the boss, character or gating.

Gating: gate_boss_access / gate_character_access sync received Access items into the game as
EventFlags. The six secondary bosses share EventFlag 110, so receiving any one of their Access
items makes all six selectable in game. That is why every check is also gated client-side on the
specific Access item (_missing_access): a slot that only owns "Augur Access" can still queue into
Fissure in the Fog, and that win must be skipped. unlock_all_bosses_in_game patches the
Expeditions menu so every boss is selectable; it never changes AP's own unlock state.

Received items: weapons/talismans are rolled client-side and dropped at the player's feet, Runes
and status traps are applied in an Expedition, and Murk / Sovereign Sigils are granted in the
Roundtable Hold. In-run deliveries wait out the fly-in and are withheld (not lost) while the run's
boss or character is locked. With otherworld_offerings on, drops and Runes are held until the
player accepts them (offerings.py). Progressive Level / Flask copies set floors on the player's
level and max flasks.

Hub writes (the all-bosses patch, DLC character flags, Murk/Sigils) only happen once a save is
loaded: read_hub_state() reads "in hub" at the main menu too, and writes made there are lost, so
those ticks also check memory_reader's is_save_loaded().
"""

from __future__ import annotations

import asyncio
import functools
import logging
import os
import random
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import colorama

import Utils
from CommonClient import (ClientCommandProcessor, CommonContext, get_base_parser,
                          gui_enabled, server_loop)
from NetUtils import ClientStatus

from .game_data import (ACCESS_CHARACTERS, ACCESS_ITEM_EVENT_FLAGS, ACCESS_NIGHTLORDS,
                        CHARACTER_ACCESS_EVENT_FLAGS, CHARACTER_EVENT_FLAGS, CURRENCY_BUNDLES,
                        DAY_PHASE_DAY_2, DAY_PHASE_DAY_3, DAY_PHASE_NIGHT_1, DAY_PHASE_NIGHT_2,
                        EVERDARK_NIGHTLORDS, CHECKS_PER_BOSS_DEFAULT, DLC_CHARACTERS,
                        PROGRESSIVE_FLASK, PROGRESSIVE_LEVEL, STATUS_TRAPS, TRAP_APPLY_INTERVAL,
                        bonus_indices, boss_access_item, character_access_item,
                        currency_bundle_names, is_night_aspect_clear, is_nightlord_kill_tick,
                        level_floor, max_flask_floor, missing_access, nightlord_entry,
                        starting_free_characters, starting_free_everdark_nightlords,
                        starting_free_nightlords)
from .memory_offsets import (CURRENCY_COUNTER_OFFSETS, CURRENCY_GRANT_MAX, MAX_FLASK_OFFSET,
                             PLAYER_LEVEL_OFFSET, is_flying_animation)
from .death_link import DEATH_LINK_MODES, DeathLinkDetector
from .item_data import (EFFECT_CAP_MAP, TALISMAN_TABLE, WEAPON_ART_TABLE, WEAPON_TABLE,
                        natural_weapon_tier, roll_effect_tier, roll_upgrade_tier,
                        weapon_pool_for_character)
from .Items import lookup_id_to_name
from .offerings import ACCEPT_ALIASES, OFFERING_ITEMS, OFFERING_RUNES, OfferingQueue
from .hub_transitions import HubTransitions
from .run_state import RunState
from .Locations import (location_name, location_name_boss_only, location_name_everdark,
                        location_name_everdark_boss_only, location_name_kill_bonus,
                        location_name_night1, location_name_night2, location_name_to_id,
                        location_name_win_count)
from .memory_reader import (ARENA_CANDIDATE_OFFSETS, BossIdReading, EACDetectedError,
                            NightreignMemoryReader, PointerNotFoundError)
from .memory_writer import (NightreignCurrencyWriter, NightreignItemDropWriter,
                            NightreignLevelWriter, NightreignMemoryWriter,
                            NightreignSpEffectWriter, set_max_flasks, set_player_hp)
from . import tracker
from .overlay import NightreignOverlay

logger = logging.getLogger("NightreignClient")

# Tight enough to reliably catch the outcome pulse, which can be brief.
POLL_INTERVAL = 0.25
RECONNECT_INTERVAL = 2
BUILD_MISMATCH_BACKOFF = 30

# Covers the fly-in at the start of an Expedition, before in-run deliveries begin.
EXPEDITION_ENTRY_SETTLE_SECONDS = 30

# How long to wait after arriving in the Roundtable Hold before granting Murk/Sovereign Sigils -
# a margin past the load, same caution as EXPEDITION_ENTRY_SETTLE_SECONDS.
HUB_ENTRY_SETTLE_SECONDS = 5
# Minimum gap between two traps going off, so a backlog of received traps spreads out over the
# Expedition instead of landing at once (a second rot trap on an already-rotting player does nothing).
TRAP_COOLDOWN_SECONDS = 30
# Minimum gap between two attempts to raise the player's level - only matters if the game doesn't
# take one, so a write that isn't landing can't fire every tick.
LEVEL_FLOOR_RETRY_SECONDS = 10

# slot_data key -> currency name (see game_data.CURRENCIES). Runes are granted
# during an Expedition, the other two in the Roundtable Hold - see _tick_in_run_deliveries and
# _tick_hub_currency.
CURRENCY_SLOT_DATA_KEYS = {
    "receive_murk": "Murk",
    "receive_runes": "Runes",
    "receive_sovereign_sigils": "Sovereign Sigil",
}
HUB_CURRENCIES = ("Murk", "Sovereign Sigil")

# Item received toast duration. Long enough to read: eyes are usually on an enemy or the map.
TOAST_DURATION_SECONDS = 6.0
# Received-DeathLink toast.
DEATH_LINK_TOAST_SECONDS = 6.0

# Why _resolve_win_context found no check to send (WinContext.skip). _handle_win logs each as its
# own run-state event: unmatched_boss, or everdark_win_skipped with reason no_everdark_form /
# not_included. A character it can't read only gets a log line.
SKIP_CHARACTER_UNREADABLE = "character_unreadable"
SKIP_UNMATCHED_BOSS = "unmatched_boss"
SKIP_NO_EVERDARK_FORM = "no_everdark_form"
SKIP_EVERDARK_NOT_INCLUDED = "not_included"


@dataclass(frozen=True)
class WinContext:
    """One read of the current run for win/Night Clear checks (see _resolve_win_context)."""
    boss: BossIdReading
    # As read (None when unreadable) - run-state events record it even without per-character checks.
    character_name: Optional[str]
    # The character the check is keyed on: character_name with per_character_checks, else None.
    character: Optional[str]
    # The Everdark flag as read (only read once boss_id matches). When skip is None this is a
    # check-worthy Everdark Sovereign run: the boss has that form and the slot includes it.
    everdark: bool
    skip: Optional[str]  # a SKIP_* constant, or None when a check can be sent

    @property
    def nightlord(self) -> Optional[str]:
        return self.boss.name


def _safe_filename_component(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_") or "unknown"


class NightreignCommandProcessor(ClientCommandProcessor):
    """Nightreign's client commands (/status, /deathlink, /unlock, /offerings, /accept)."""
    ctx: "NightreignContext"

    def _cmd_status(self):
        """Show the memory reader's current live readings."""
        self.ctx.print_status()

    def _cmd_deathlink(self, mode: str = "") -> bool:
        """Toggle DeathLink on/off, or set it: /deathlink [off|dead|downed]. Lasts until the
        client is closed."""
        mode = mode.lower()
        if not mode:
            if self.ctx.death_link_mode != "off":
                mode = "off"
            else:
                mode = self.ctx.slot_death_link_mode if self.ctx.slot_death_link_mode != "off" else "dead"
        if mode not in DEATH_LINK_MODES:
            self.output(f"Unknown DeathLink mode '{mode}' - use one of: {', '.join(DEATH_LINK_MODES)}.")
            return False
        self.ctx.set_death_link_mode(mode, from_command=True)
        self.output(f"DeathLink: {mode}")
        return True

    def _cmd_unlock(self) -> bool:
        """Re-apply every unlock you've received (bosses, characters - DLC ones included). Use it
        from the tutorial or the Roundtable Hold if something you own isn't selectable."""
        async def run() -> None:
            logging.getLogger("Client").info(await self.ctx.reapply_unlocks())

        asyncio.create_task(run())
        return True

    def _cmd_offerings(self) -> bool:
        """List the Otherworld Offerings you're holding."""
        if not self.ctx.otherworld_offerings:
            self.output("Otherworld Offerings are off for this slot - in-run items arrive "
                        "automatically.")
            return True
        held = self.ctx.offerings_held()
        if not held:
            self.output("This slot doesn't receive any items that can be held as offerings.")
            return True
        for name, (count, accepted) in held.items():
            self.output(f"{name}: {count} held" + (f", {accepted} accepted" if accepted else ""))
        status = self.ctx.offering_status()
        if status:
            self.output(status)
        return True

    def _cmd_accept(self, item: str = "", count: str = "1") -> bool:
        """Accept held offerings: /accept <weapon|talisman|runes|heroic> [count|all], or
        /accept cancel to take back every accepted offering that hasn't arrived yet."""
        item = item.lower()
        if item == "cancel":
            self.ctx.offering_queue.clear()
            self.output("Cancelled every accepted offering that hadn't arrived yet.")
            return True
        name = ACCEPT_ALIASES.get(item)
        if name is None:
            self.output(f"Usage: /accept <{'|'.join(ACCEPT_ALIASES)}> [count|all], "
                        "or /accept cancel.")
            return False
        if count.lower() == "all":
            amount = None
        elif count.isdigit() and int(count) > 0:
            amount = int(count)
        else:
            self.output(f"Unknown count '{count}' - use a number or all.")
            return False
        self.output(self.ctx.accept_offering(name, amount))
        return True


class NightreignContext(CommonContext):
    """Full client context for nightreign
    """
    game = "Elden Ring Nightreign"
    command_processor = NightreignCommandProcessor
    items_handling = 0b111
    reader: NightreignMemoryReader
    poll_task: Optional[asyncio.Task]
    run_state_path: Optional[str]
    run_state: RunState
    slot_data: dict
    gate_boss_access: bool
    gate_character_access: bool
    unlock_all_bosses_in_game: bool
    randomize_weapons: bool
    weapon_pool: str
    preferred_weapon_chance: int
    randomize_talismans: bool
    currency_items: set
    everdark_nightlords: set
    included_nightlords: list
    included_characters: list
    freed_nightlords: set
    freed_everdark_nightlords: set
    freed_characters: set
    per_character_checks: bool
    win_count_checks: bool
    win_count_thresholds: list
    _last_day_phase: Optional[int]
    _last_buff_pick_raw: Optional[int]
    _hub: HubTransitions
    _win_handled_this_run: bool
    _arena_trace: Optional[dict]
    goal: str
    goal_groups: list
    writer: Optional[NightreignMemoryWriter]
    overlay: Optional[NightreignOverlay]
    item_drop_writer: Optional[NightreignItemDropWriter]
    currency_writer: Optional[NightreignCurrencyWriter]
    status_traps: bool
    speffect_writer: Optional[NightreignSpEffectWriter]
    _trap_task: Optional[asyncio.Task]
    _last_trap_time: Optional[float]
    progressive_levels: bool
    progressive_flasks: bool
    level_writer: Optional[NightreignLevelWriter]
    _last_level_floor_attempt: Optional[float]
    _flask_floor_applied: Optional[int]
    _worldchrman_slot: Optional[int]
    _all_bosses_unlock_addr: Optional[int]
    _all_bosses_unlocked_this_hub: bool
    _dlc_character_flags_set_this_hub: bool

    _last_pulse: Optional[int]
    _synced_flags: set
    otherworld_offerings: bool
    offering_queue: OfferingQueue
    _offering_run_locked: bool
    _offering_flying: bool
    _locked_boss_warned: bool
    _locked_character_warned: bool
    _locked_run_drop_withheld_warned: bool
    _toast_text: Optional[str]
    _toast_style: str
    _toast_expiry: Optional[float]
    death_link_mode: str
    slot_death_link_mode: str
    _death_link_overridden: bool
    _death_link_detector: DeathLinkDetector
    _pending_death_link: Optional[dict]

    def __init__(self, server_address: Optional[str], password: Optional[str]):
        super().__init__(server_address, password)
        self.reader = NightreignMemoryReader()
        self.poll_task = None
        self.run_state_path = None
        self.run_state = RunState()
        self.slot_data = {}
        self.gate_boss_access = False
        self.gate_character_access = False
        self.unlock_all_bosses_in_game = False
        self.randomize_weapons = False
        self.weapon_pool = "any"
        self.preferred_weapon_chance = 85
        self.randomize_talismans = False
        self.currency_items = set()
        self.everdark_nightlords = set()
        self.included_nightlords = list(ACCESS_NIGHTLORDS)
        self.included_characters = list(ACCESS_CHARACTERS)
        self.freed_nightlords = set()
        self.freed_everdark_nightlords = set()
        self.freed_characters = set()
        self.per_character_checks = False
        self.checks_per_boss = CHECKS_PER_BOSS_DEFAULT
        self.night_checks = True
        self.win_count_checks = False
        self.win_count_thresholds = []
        self._last_day_phase = None
        self._last_buff_pick_raw = None
        self.goal = "all_bosses_all_characters"
        self.goal_groups = []
        self.overlay = None
        self.status_traps = False
        self._trap_task = None
        self._last_trap_time = None
        self.progressive_levels = False
        self.progressive_flasks = False
        self._last_pulse = None
        self.otherworld_offerings = False
        self.offering_queue = OfferingQueue()
        self._offering_run_locked = False
        self._offering_flying = False
        self._toast_text = None
        self._toast_style = "item"
        self._toast_expiry = None
        self.death_link_mode = "off"
        self.slot_death_link_mode = "off"
        self._death_link_overridden = False
        self._death_link_detector = DeathLinkDetector()
        self._pending_death_link = None
        # Everything tied to one attached game process (writers, resolved addresses, hub/run
        # edge state) is set in _reset_game_session, so its defaults live in one place.
        self._reset_game_session()

    def run_gui(self):
        # Deferred so generation, tests and the CLI client never import Kivy.
        from .client_gui import build_manager

        self.ui = build_manager(self)
        self.ui_task = asyncio.create_task(self.ui.async_run(), name="UI")

    async def server_auth(self, password_requested: bool = False):
        if password_requested and not self.password:
            await super().server_auth(password_requested)
        await self.get_username()
        await self.send_connect()

    def on_package(self, cmd: str, args: dict) -> None:
        if cmd == "RoomInfo":
            self.seed_name = args["seed_name"]

        if cmd == "Connected":
            # CommonContext doesn't store slot_data itself.
            self.slot_data = args.get("slot_data", {}) or {}
            self.gate_boss_access = bool(self.slot_data.get("gate_boss_access", False))
            self.gate_character_access = bool(self.slot_data.get("gate_character_access", False))
            self.unlock_all_bosses_in_game = bool(
                self.slot_data.get("unlock_all_bosses_in_game", False)
            )
            # The slot_data keys are receive_weapons/receive_talismans, not randomize_*.
            self.randomize_weapons = bool(self.slot_data.get("receive_weapons", False))
            self.weapon_pool = self.slot_data.get("weapon_pool", "any")
            self.preferred_weapon_chance = int(self.slot_data.get("preferred_weapon_chance", 85))
            self.randomize_talismans = bool(self.slot_data.get("receive_talismans", False))
            self.currency_items = {
                name for key, name in CURRENCY_SLOT_DATA_KEYS.items()
                if self.slot_data.get(key, False)
            }
            # starting_murk arrives as start-inventory Murk bundles - deliverable through the
            # same Murk path even when receive_murk (Murk as filler) is off.
            if self.slot_data.get("starting_murk", 0):
                self.currency_items.add("Murk")
            self.status_traps = bool(self.slot_data.get("status_traps", False))
            self.progressive_levels = bool(self.slot_data.get("progressive_levels", 0))
            self.progressive_flasks = bool(self.slot_data.get("progressive_flasks", 0))
            self.otherworld_offerings = bool(self.slot_data.get("otherworld_offerings", False))
            # Accepted offerings are per-session, never carried over to another slot.
            self.offering_queue.clear()
            self.everdark_nightlords = set(self.slot_data.get("everdark_nightlords") or [])
            # Seeds generated before these keys existed fall back to every boss/character.
            self.included_nightlords = list(
                self.slot_data.get("included_nightlords") or ACCESS_NIGHTLORDS
            )
            self.included_characters = list(
                self.slot_data.get("included_characters") or ACCESS_CHARACTERS
            )
            # An Everdark starting_boss frees only the Everdark Sovereign, not its base Nightlord.
            starting_boss = self.slot_data.get("starting_boss", "Tricephalos")
            if bool(self.slot_data.get("starting_boss_everdark", False)):
                self.freed_nightlords = set()
                self.freed_everdark_nightlords = set(
                    starting_free_everdark_nightlords(starting_boss)
                )
            else:
                self.freed_nightlords = set(starting_free_nightlords(starting_boss))
                self.freed_everdark_nightlords = set()
            self.freed_characters = set(
                starting_free_characters(self.slot_data.get("starting_character", "Wylder"))
            )
            self.per_character_checks = (
                self.slot_data.get("check_style", "boss") == "boss_per_character"
            )
            # Defaults match seeds from before these were options (fixed 5 checks, nights always on).
            self.checks_per_boss = int(
                self.slot_data.get("checks_per_boss", CHECKS_PER_BOSS_DEFAULT)
            )
            self.night_checks = bool(self.slot_data.get("night_checks", True))
            self.win_count_checks = bool(self.slot_data.get("win_count_checks", False))
            # Already capped at this slot's win_count_up_to by generate_early().
            self.win_count_thresholds = list(self.slot_data.get("win_count_thresholds") or [])
            self.goal = self.slot_data.get("goal", "all_bosses_all_characters")
            self.goal_groups = self.slot_data.get("goal_groups") or []
            self.slot_death_link_mode = self.slot_data.get("death_link", "off")
            # A /deathlink typed this session wins over the slot's setting across reconnects.
            self.set_death_link_mode(
                self.death_link_mode if self._death_link_overridden else self.slot_death_link_mode
            )
            logger.info("gate_boss_access=%s for this slot.", self.gate_boss_access)
            logger.info("gate_character_access=%s for this slot.", self.gate_character_access)

            # A flag write only confirms dispatch, not that it landed in game, so every AP
            # connection re-sends every flag. Reconnecting is a retry path.
            self._synced_flags.clear()

            self._open_run_state()
            # Replay anything our local state already thinks is checked, in case the server and
            # our local record ever drifted (e.g. a connection dropped mid-send).
            # check_locations() only sends what's still in ctx.missing_locations, so this is safe.
            if self.run_state.checked_location_ids:
                asyncio.create_task(self.check_locations(self.run_state.checked_location_ids))
            asyncio.create_task(self._maybe_declare_goal())
            # The game may have attached before these options were known (see _build_game_writers).
            self._build_game_writers()

        if cmd == "ReceivedItems":
            if self.gate_boss_access or self.gate_character_access:
                asyncio.create_task(self._sync_event_flags())
            # Drops, currency and traps recompute what's pending from items_received every tick.

        if cmd == "RoomUpdate":
            # The base handler updates missing_locations from this packet before this hook runs,
            # so this is where "nothing left to check" can be seen.
            asyncio.create_task(self._maybe_declare_goal())

    def _goal_complete(self) -> bool:
        # goal_groups is a list of groups, each satisfied by ANY one of its location ids; the goal
        # needs EVERY group. Older seeds without goal_groups fall back to "nothing left to check".
        # Only locations this client sent count: with collect on "auto", another player finishing
        # marks our locations holding their items as checked, Defeat locations included, with no
        # kill.
        if not self.goal_groups:
            return not self.missing_locations
        return tracker.goal_complete(self.goal_groups, self.run_state.checked_location_ids)

    async def _maybe_declare_goal(self) -> None:
        # The goal is only observable client-side, so the client sends the goal StatusUpdate.
        if not self.finished_game and self.slot is not None and self._goal_complete():
            self.finished_game = True
            await self.send_msgs([{"cmd": "StatusUpdate", "status": ClientStatus.CLIENT_GOAL}])
            logger.info("Goal '%s' complete!", self.goal)

    # --- Boss/character-access gating ---
    # SetEventFlag(110) for any one of the 6 secondary-boss Access items reveals all 6 in the game's
    # menu. Character flags are one per character.

    def _owned_item_names(self) -> set:
        # The starting boss/character are added as synthetic Access item names, so everything
        # downstream treats them like received items.
        owned = {lookup_id_to_name.get(i.item) for i in self.items_received}
        owned |= {boss_access_item(name) for name in self.freed_nightlords}
        owned |= {boss_access_item(name, everdark=True) for name in self.freed_everdark_nightlords}
        owned |= {character_access_item(name) for name in self.freed_characters}
        return owned

    def _missing_access(
        self, nightlord: Optional[str], everdark: bool, character: Optional[str],
    ) -> tuple[Optional[str], Optional[str]]:
        """The client's one owned/locked check: (missing boss Access item, missing Character
        Access item) for this boss/character pair under this slot's gate_boss_access/
        gate_character_access, each None when owned or ungated. Pass None for a half that
        doesn't apply. Used by the locked-run warnings, drop withholding (_current_run_is_locked),
        _handle_win and the Night 1/Night 2 Clear checks, so they can't disagree."""
        return missing_access(self._owned_item_names(), nightlord, everdark, character,
                              self.gate_boss_access, self.gate_character_access)

    def _read_run_boss(self) -> tuple[Optional[str], bool]:
        """(Nightlord, is an Everdark Sovereign run) for the Expedition in progress, or
        (None, False) while boss_id isn't matched (it reads "unset" for a tick or two around
        scene transitions). The Everdark flag only counts for a boss with an Everdark form."""
        boss = self.reader.read_boss_id()
        if boss.status != "matched":
            return None, False
        everdark = bool(self.reader.read_everdark_flag())
        return boss.name, everdark and boss.name in EVERDARK_NIGHTLORDS

    def tracker_state(self) -> dict:
        """Rows for the client's Unlocks tab (see tracker.py for the color rules). Characters are
        only listed when gated - ungated, there's nothing to receive. Bosses are always listed,
        since their checks are worth tracking either way."""
        owned = self._owned_item_names()
        slot_locations = set(self.checked_locations) | set(self.missing_locations)
        checked = self.run_state.checked_location_ids
        sent = set(self.checked_locations) | checked
        return {
            "bosses": tracker.boss_rows(
                owned, slot_locations, sent, self.included_nightlords, self.everdark_nightlords,
                self.included_characters, self.per_character_checks, self.gate_boss_access,
                self.gate_character_access,
            ),
            "characters": (tracker.character_rows(owned, self.included_characters)
                           if self.gate_character_access else []),
            "wins": tracker.win_count_rows(slot_locations, sent, self.win_count_thresholds),
            "win_count": self.run_state.win_count,
            "goal": self.goal,
            # The goal uses only our own sends (see _goal_complete) - a collected Defeat location
            # stays gray in the Bosses list (nothing left to unlock) but not in the goal.
            "goal_rows": tracker.goal_rows(self.goal_groups, owned, checked,
                                           self.gate_boss_access, self.gate_character_access),
            "goal_progress": tracker.goal_progress(self.goal_groups, checked),
        }

    def _owned_unlock_flags(self) -> dict:
        """{EventFlag: owned Access item names it unlocks} for every Access item this slot owns
        that has a flag - several names can share one (see EVENT_FLAG_SECONDARY_BOSSES)."""
        owned_names = self._owned_item_names()
        flags = {}
        for name, flag in (*ACCESS_ITEM_EVENT_FLAGS.items(), *CHARACTER_ACCESS_EVENT_FLAGS.items()):
            if name in owned_names:
                flags.setdefault(flag, []).append(name)
        return flags

    async def _sync_event_flags(self) -> None:
        if not (self.gate_boss_access or self.gate_character_access) or self.writer is None:
            return
        needed_flags = set(self._owned_unlock_flags()) - self._synced_flags
        if not needed_flags:
            return
        loop = asyncio.get_running_loop()
        for flag in needed_flags:
            ok = await loop.run_in_executor(None, self.writer.set_event_flag, flag, True)
            if ok:
                self._synced_flags.add(flag)
                logger.info("SetEventFlag(%s, 1) succeeded.", flag)
            else:
                # poll_loop calls this every tick, which is the retry: the starting boss's flag
                # never arrives as a ReceivedItems packet.
                logger.warning(
                    "SetEventFlag(%s, 1) skipped - game not ready, will retry on next sync.", flag
                )

    # --- Game-session setup and teardown ---
    # The game process attaching and the AP 'Connected' packet (which sets every option) race each
    # other, and either can win. _build_game_writers runs on both sides of that race (on_package
    # Connected and poll_loop's connect edge); each _ensure_*_ready step builds once both its
    # option and the game connection are known, and is a no-op once built.

    def _build_game_writers(self) -> None:
        """Builds every writer/resolved address the slot's options need for the attached game.
        Safe to call any number of times - each step is a no-op once built or when its option is
        off, so whichever side of the race runs second does the real work."""
        self._ensure_gating_ready()
        self._ensure_overlay_ready()
        asyncio.create_task(self._sync_event_flags())
        self._ensure_item_drop_ready()
        self._ensure_animation_ready()
        self._ensure_currency_ready()
        self._ensure_trap_ready()
        self._ensure_metaprogression_ready()
        self._ensure_all_bosses_unlock_ready()
        self._ensure_dlc_character_unlock_ready()

    def _reset_game_session(self) -> None:
        """Defaults for all state tied to one attached game process: writers and resolved
        addresses (which hold addresses in that process), plus hub/run edge state. Called from
        __init__ and on every poll_loop tick while the game isn't attached, so a restarted game
        starts from scratch. The overlay is kept - it follows the new pid by itself."""
        self.writer = None
        self.item_drop_writer = None
        self.currency_writer = None
        self.speffect_writer = None
        self.level_writer = None
        self._worldchrman_slot = None
        self._all_bosses_unlock_addr = None
        # A flag write only confirms dispatch, so a fresh attach re-verifies every flag rather
        # than trusting bookkeeping from a writer that's gone.
        self._synced_flags = set()
        self._last_level_floor_attempt = None
        self._flask_floor_applied = None
        self._hub = HubTransitions()
        self._all_bosses_unlocked_this_hub = False
        self._dlc_character_flags_set_this_hub = False
        self._locked_boss_warned = False
        self._locked_character_warned = False
        self._locked_run_drop_withheld_warned = False
        self._win_handled_this_run = False
        self._arena_trace = None
        self._death_link_detector.reset()

    def _resolve_worldchrman(self) -> int:
        """The WorldChrMan pointer slot (player animation/HP/PlayerIns reads and is_save_loaded),
        resolved once per game session and shared by every feature that needs it. Raises
        PointerNotFoundError on failure without caching it, so each caller still handles (and
        logs) the failure for its own feature, and a later caller retries the resolve."""
        if self._worldchrman_slot is None:
            self._worldchrman_slot = self.reader.resolve_current_animation_target()
        return self._worldchrman_slot

    def _ensure_gating_ready(self) -> None:
        """Builds the writer once gate_boss_access/gate_character_access/unlock_all_bosses_in_game
        and the game connection are known (see _build_game_writers). A no-op once the writer
        already exists."""
        if (not (self.gate_boss_access or self.gate_character_access
                 or self.unlock_all_bosses_in_game)
                or not self.reader.connected or self.writer is not None):
            return
        self._try_build_writer()

    def _ensure_overlay_ready(self) -> None:
        """Builds the overlay once the game is attached, for every slot: its debug panel helps
        diagnose missed win checks whatever the options. A no-op once built."""
        if not self.reader.connected or self.overlay is not None:
            return
        self.overlay = NightreignOverlay(self.reader.pm.process_id)
        self.overlay.start()
        logger.info("Overlay started (pid=%s).", self.reader.pm.process_id)

    def _warn_if_boss_locked(self, boss_name: str, everdark: bool = False) -> None:
        """Logs (and records to run state) an Expedition started on a Nightlord, or its Everdark
        Sovereign, whose Access item this slot hasn't received. The shared EventFlag 110 lets the
        player pick a secondary boss they don't own, so this warns them the run won't pay out."""
        missing, _ = self._missing_access(boss_name, everdark, None)
        # Only bosses with an EventFlag warn: not Everdark runs, Tricephalos, Balancers or Dreglord.
        if missing is None or missing not in ACCESS_ITEM_EVENT_FLAGS:
            return
        logger.warning(
            "Expedition started on %s, but its Access item hasn't been received yet for this "
            "slot - this Nightlord is still locked for AP purposes.", boss_name
        )
        self._append_event({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "type": "locked_boss_attempt",
            "boss": boss_name,
            "everdark": everdark,
        })

    def _warn_if_character_locked(self, character_name: str) -> None:
        """Character version of _warn_if_boss_locked. Character flags are one per character, but
        a save can already have characters unlocked outside AP."""
        _, missing = self._missing_access(None, False, character_name)
        if missing is None or missing not in CHARACTER_ACCESS_EVENT_FLAGS:
            return
        logger.warning(
            "Expedition started as %s, but its Character Access item hasn't been received yet "
            "for this slot - this character is still locked for AP purposes.", character_name
        )
        self._append_event({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "type": "locked_character_attempt",
            "character": character_name,
        })

    def _current_run_is_locked(self) -> bool:
        """True if the Expedition in progress is on a boss and/or character this slot hasn't
        received the Access item for yet (same _missing_access check as _handle_win's
        locked_boss_win_skipped/locked_character_win_skipped). Used to withhold randomized
        weapon/talisman/rune deliveries, so an earned item isn't spent on a run that won't pay out.
        Unlike _handle_win, the character counts even without per_character_checks: a gated
        character the slot hasn't earned withholds drops in "boss" mode too. Reads fresh every
        call; boss_id/character can read "unset"/None for a tick or two around scene transitions,
        which counts as "not locked" (fail open) - delivery is retried every tick, so the
        transient case corrects itself."""
        nightlord, everdark = self._read_run_boss() if self.gate_boss_access else (None, False)
        character = self.reader.read_character_class_name() if self.gate_character_access else None
        return any(self._missing_access(nightlord, everdark, character))

    def _try_build_writer(self) -> None:
        try:
            ptr_slot, base_a_addr = self.reader.resolve_event_flag_targets()
        except PointerNotFoundError as e:
            logger.error("Boss/character-gating write path unavailable (%s) - disabling gating "
                         "this session, the read-only tracker is unaffected.", e)
            self.gate_boss_access = False
            self.gate_character_access = False
            self.unlock_all_bosses_in_game = False
            return
        self.writer = NightreignMemoryWriter(self.reader.pm, ptr_slot, base_a_addr)
        logger.info("Boss/character-gating writer resolved (ptr_slot=0x%X, base_a=0x%X).",
                    ptr_slot, base_a_addr)

    def _ensure_all_bosses_unlock_ready(self) -> None:
        """Resolves the all-bosses-unlock patch address plus the shared WorldChrMan slot (used
        only to tell the hub apart from the main menu - see memory_reader.py's is_save_loaded())
        once unlock_all_bosses_in_game and the game connection are known. A failure of either
        disables only this feature. Requires self.writer already built (see
        _ensure_gating_ready)."""
        if (not self.unlock_all_bosses_in_game or not self.reader.connected
                or self.writer is None or self._all_bosses_unlock_addr is not None):
            return
        try:
            unlock_addr = self.reader.resolve_all_bosses_unlock_target()
            self._resolve_worldchrman()
        except PointerNotFoundError as e:
            logger.error("All-bosses-unlock write path unavailable (%s) - disabling "
                         "unlock_all_bosses_in_game this session, the read-only tracker is "
                         "unaffected.", e)
            self.unlock_all_bosses_in_game = False
            return
        self._all_bosses_unlock_addr = unlock_addr

    def _dlc_character_reapply_wanted(self) -> bool:
        """True if this slot gates characters and includes a DLC character, whose flag has to be
        re-fired in the Roundtable Hold (see _set_dlc_character_flags)."""
        return (self.gate_character_access
                and any(name in self.included_characters for name in DLC_CHARACTERS))

    def _ensure_dlc_character_unlock_ready(self) -> None:
        """Resolves the shared WorldChrMan slot for _set_dlc_character_flags' "save actually
        loaded" check, once the DLC re-apply is wanted and the game connection is known. A
        failure only stops the re-apply. Requires self.writer already built (see
        _ensure_gating_ready)."""
        if (not self._dlc_character_reapply_wanted() or not self.reader.connected
                or self.writer is None or self._worldchrman_slot is not None):
            return
        try:
            self._resolve_worldchrman()
        except PointerNotFoundError as e:
            logger.error("DLC character unlock path unavailable (%s) - Scholar/Undertaker Access "
                         "won't be re-applied in the Roundtable Hold this session.", e)

    async def _set_dlc_character_flags(self) -> bool:
        """Fires the unlock flag of every owned DLC character (see game_data.DLC_CHARACTERS) -
        called once per hub visit with a save loaded, since _sync_event_flags' one-shot write is
        lost if it lands before the save is loaded. Re-setting an already-set flag is harmless.
        Returns True only if every write was dispatched, so a failure retries next tick."""
        owned_names = self._owned_item_names()
        loop = asyncio.get_running_loop()
        all_ok = True
        for name in DLC_CHARACTERS:
            if character_access_item(name) not in owned_names:
                continue
            flag = CHARACTER_EVENT_FLAGS[name]
            ok = await loop.run_in_executor(None, self.writer.set_event_flag, flag, True)
            if ok:
                logger.info("SetEventFlag(%s, 1) re-applied for %s in the Roundtable Hold.",
                            flag, name)
            all_ok = all_ok and ok
        return all_ok

    async def reapply_unlocks(self) -> str:
        """Manual backup behind /unlock and the Unlocks tab's button: re-fires every unlock flag
        this slot owns, ignoring _synced_flags, plus unlock_all_bosses_in_game's menu patch - for
        when an earlier write didn't stick (e.g. a DLC character missing from the Roundtable Hold,
        see game_data.DLC_CHARACTERS). Refuses at the main menu, where writes are lost. Returns a
        one-line result for the caller to show."""
        if not self.reader.connected:
            return "Not attached to nightreign.exe yet - launch the game first."
        if self.writer is None:
            return ("Nothing to unlock - connect to a slot with gate_boss_access, "
                    "gate_character_access or unlock_all_bosses_in_game on.")
        loop = asyncio.get_running_loop()
        worldchrman_slot = self._worldchrman_slot
        if worldchrman_slot is None:
            try:
                worldchrman_slot = await loop.run_in_executor(None, self._resolve_worldchrman)
            except PointerNotFoundError as e:
                return f"Couldn't tell whether a save is loaded ({e}) - nothing was written."
        if not self.reader.is_save_loaded(worldchrman_slot):
            return ("Load your save first (the tutorial or the Roundtable Hold) - unlocks written "
                    "from the main menu don't stick.")

        applied, failed = [], []
        if self.gate_boss_access or self.gate_character_access:
            flags = self._owned_unlock_flags()
            self._synced_flags -= set(flags)
            await self._sync_event_flags()
            for flag, names in sorted(flags.items()):
                (applied if flag in self._synced_flags else failed).extend(names)
        if self.unlock_all_bosses_in_game and self._all_bosses_unlock_addr is not None:
            ok = self.writer.set_all_bosses_unlocked(self._all_bosses_unlock_addr, True)
            self._all_bosses_unlocked_this_hub = ok
            (applied if ok else failed).append("All bosses selectable")

        if not applied and not failed:
            return "Nothing to unlock yet - no Access items with an in-game unlock received."
        result = f"Re-applied: {', '.join(applied)}." if applied else ""
        if failed:
            result += f" Failed (game busy - try again in a moment): {', '.join(failed)}."
        return result.strip()

    # --- Randomized item-drop write path (weapons and talismans) ---
    # Off unless randomize_weapons/randomize_talismans is on. A received item is rolled into a
    # real item and dropped once poll_loop confirms in an Expedition and grounded (not mid-flight).

    def _ensure_item_drop_ready(self) -> None:
        """Builds the item-drop writer once randomize_weapons/randomize_talismans and the game
        connection are known (see _build_game_writers). A no-op once the writer already exists."""
        if (not (self.randomize_weapons or self.randomize_talismans) or not self.reader.connected
                or self.item_drop_writer is not None):
            return
        try:
            targets = self.reader.resolve_item_drop_targets()
        except PointerNotFoundError as e:
            logger.error("Randomized item-drop write path unavailable (%s) - disabling "
                         "randomize_weapons/randomize_talismans this session, the read-only "
                         "tracker is unaffected.", e)
            self.randomize_weapons = False
            self.randomize_talismans = False
            return
        self.item_drop_writer = NightreignItemDropWriter(self.reader.pm, targets)
        logger.info("Randomized item-drop writer resolved.")

    def _ensure_animation_ready(self) -> None:
        """Resolves the shared WorldChrMan slot once drops or DeathLink are on and the game is
        attached (see _build_game_writers). A no-op once resolved. Drops need it to tell flying
        from grounded, so a failure disables drops (and DeathLink) for the session rather than
        risk dropping mid-air."""
        if (not (self.randomize_weapons or self.randomize_talismans or self.death_link_mode != "off")
                or not self.reader.connected or self._worldchrman_slot is not None):
            return
        try:
            self._resolve_worldchrman()
        except PointerNotFoundError as e:
            logger.error("Player animation/HP read path unavailable (%s) - disabling "
                         "randomize_weapons/randomize_talismans and DeathLink this session, the "
                         "read-only tracker is unaffected.", e)
            self.randomize_weapons = False
            self.randomize_talismans = False
            self.set_death_link_mode("off")

    def _pending_drop_keys(self, item_name: str, delivered_keys: set) -> set:
        """(index, player) keys for every received `item_name` not yet delivered, recomputed from
        items_received on each call. Keyed on the item's position in items_received rather than
        its location, because items sent outside a location check (e.g. !getitem, location -1)
        would all share one location key. The server replays the same history on reconnect, so
        positions are stable."""
        received = {
            (index, i.player) for index, i in enumerate(self.items_received)
            if lookup_id_to_name.get(i.item) == item_name
        }
        return received - delivered_keys

    def _roll_weapon_drop(self, index: int, player: int, character: Optional[str] = None) -> dict:
        """Deterministic roll for one "Randomized Weapon", seeded by seed_name + index + player,
        so a reconnect or retried drop reproduces the same weapon. Each axis is rolled
        independently: weapon id (uniform over item_data.WEAPON_TABLE), upgrade tier
        (roll_upgrade_tier), weapon_art and wep_effect (uniform, including "None"), and effect_tier
        (roll_effect_tier; drop_item zeroes it with no effect and caps it at the effect's maximum).
        magic_skill_1/2 stay "None".

        roll_upgrade_tier gives an ABSOLUTE tier (0=Default .. 3=Orange). Some weapons only exist
        above tier 0 (item_data.WEAPON_NATURAL_TIER), so the requested upgrade_level is the gap
        above the weapon's natural tier, never negative. drop_item also clamps to the weapon's own
        max reinforcement.

        With weapon_pool "character_preferred", character joins the seed, and
        preferred_weapon_chance percent of the time the id comes from
        item_data.weapon_pool_for_character instead of the full table. character None keeps the
        full-table roll and seed.
        """
        if character is None:
            rng = random.Random(f"{self.seed_name}:{index}:{player}:weapon")
            pool = list(WEAPON_TABLE)
        else:
            rng = random.Random(f"{self.seed_name}:{index}:{player}:weapon:{character}")
            if rng.randint(1, 100) <= self.preferred_weapon_chance:
                pool = weapon_pool_for_character(character)
            else:
                pool = list(WEAPON_TABLE)
        item_id = rng.choice(pool)
        target_tier = roll_upgrade_tier(rng.randint(0, 100))
        return {
            "item_id": item_id,
            "upgrade_level": max(0, target_tier - natural_weapon_tier(item_id)),
            "weapon_art": rng.choice([-1] + list(WEAPON_ART_TABLE)),
            "wep_effect": rng.choice([-1] + list(EFFECT_CAP_MAP)),
            "effect_tier": roll_effect_tier(rng.randint(0, 100)),
        }

    def _roll_talisman_drop(self, index: int, player: int) -> dict:
        """Deterministic roll for one "Randomized Talisman", seeded like _roll_weapon_drop: a
        uniform pick over item_data.TALISMAN_TABLE. drop_item's weapon-only arguments keep their
        defaults."""
        rng = random.Random(f"{self.seed_name}:{index}:{player}:talisman")
        return {"item_id": rng.choice(list(TALISMAN_TABLE))}

    def _show_toast(self, text: str, style: str = "item",
                    duration: float = TOAST_DURATION_SECONDS) -> None:
        """Arms the overlay's toast for `duration` seconds. _tick_overlay passes the text on each
        tick until it expires, so the Tk thread has no clock of its own."""
        self._toast_text = text
        self._toast_style = style
        self._toast_expiry = time.monotonic() + duration

    async def _deliver_pending_drops(
        self, item_name: str, roll_fn, delivered_keys: set, event_type: str, log_label: str,
        toast_text: str,
    ) -> None:
        if self.item_drop_writer is None:
            return
        pending = self._accepted(item_name, self._pending_drop_keys(item_name, delivered_keys))
        if not pending:
            return
        loop = asyncio.get_running_loop()
        for index, player in pending:
            roll = roll_fn(index, player)
            ok = await loop.run_in_executor(
                None, functools.partial(self.item_drop_writer.drop_item, **roll)
            )
            if ok:
                delivered_keys.add((index, player))
                self._mark_offering_delivered(item_name)
                self._append_event({
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "type": event_type,
                    "index": index,
                    "player": player,
                    **roll,
                })
                logger.info("Dropped %s 0x%X for index=%s player=%s.",
                            log_label, roll["item_id"], index, player)
                if self.overlay is not None:
                    self._show_toast(toast_text)
            else:
                # Still pending, so a later tick tries again.
                logger.warning("%s drop skipped for index=%s player=%s - game not ready, "
                                "will retry on next Expedition entry.", log_label, index, player)

    async def _deliver_pending_weapons(self) -> None:
        roll_fn = self._roll_weapon_drop
        if self.weapon_pool == "character_preferred":
            character = self.reader.read_character_class_name()
            if character is None:
                # Left pending, retried next tick - better than spending it on a random weapon.
                return
            roll_fn = functools.partial(self._roll_weapon_drop, character=character)
        await self._deliver_pending_drops(
            "Randomized Weapon", roll_fn, self.run_state.delivered_weapon_keys,
            "weapon_drop", "randomized weapon", "Weapon received"
        )

    async def _deliver_pending_talismans(self) -> None:
        await self._deliver_pending_drops(
            "Randomized Talisman", self._roll_talisman_drop, self.run_state.delivered_talisman_keys,
            "talisman_drop", "randomized talisman", "Talisman received"
        )

    # --- Otherworld Offerings (see offerings.py) ---
    # Off unless otherworld_offerings is on. Held offerings are just items still pending - the
    # delivery paths above and below only let through what the player has accepted.

    def _accepted(self, item_name: str, pending: set):
        """`pending` cut down to what's been accepted when `item_name` is held as an offering,
        else `pending` unchanged."""
        if self.otherworld_offerings and item_name in OFFERING_ITEMS:
            return self.offering_queue.take(item_name, pending)
        return pending

    def _mark_offering_delivered(self, item_name: str) -> None:
        if self.otherworld_offerings and item_name in OFFERING_ITEMS:
            self.offering_queue.delivered(item_name)

    def offerings_held(self) -> dict:
        """Item name -> (held, accepted) for every offering this slot receives, in OFFERING_ITEMS
        order."""
        delivered = {}
        if self.randomize_weapons:
            delivered["Randomized Weapon"] = self.run_state.delivered_weapon_keys
        if self.randomize_talismans:
            delivered["Randomized Talisman"] = self.run_state.delivered_talisman_keys
        if "Runes" in self.currency_items:
            for bundle in OFFERING_RUNES:
                delivered[bundle] = self.run_state.delivered_currency_keys["Runes"]
        return {
            name: (len(self._pending_drop_keys(name, delivered[name])),
                   self.offering_queue.queued(name))
            for name in OFFERING_ITEMS if name in delivered
        }

    def accept_offering(self, item_name: str, count: Optional[int]) -> str:
        """Accepts `count` (None = every held copy) of `item_name` and returns a line describing
        the result, for /accept and the Offerings tab."""
        if not self.otherworld_offerings:
            return "Otherworld Offerings are off for this slot."
        held = self.offerings_held()
        if item_name not in held:
            return f"This slot doesn't receive {item_name}s."
        count_held, _accepted = held[item_name]
        added = self.offering_queue.request(
            item_name, count_held if count is None else count, count_held
        )
        if not added:
            return f"No more {item_name}s held to accept."
        logger.info("Accepted %s %s offering(s).", added, item_name)
        return (f"Accepted {added} {item_name}{'s' if added != 1 else ''}. "
                f"{self.offering_status()}")

    def offering_status(self) -> str:
        """Why accepted offerings haven't arrived yet, or "" with none accepted."""
        if not self.offering_queue.any_queued():
            return ""
        if not self.reader.connected:
            return "Waiting for the game."
        in_expedition = self._hub.seconds_in_expedition(time.monotonic())
        if in_expedition is None:
            return "Arrives in your next Expedition."
        if in_expedition < EXPEDITION_ENTRY_SETTLE_SECONDS:
            return "Arrives once the Expedition has started."
        if self._offering_run_locked:
            return "Waiting - this run's boss or character isn't unlocked yet."
        if self._offering_flying:
            return "Weapons and talismans land once you're on the ground."
        return "Arriving now."

    # --- Currency grant write path (Murk, Runes, Sovereign Sigils) ---
    # Off unless the matching receive_* option is on. Unlike weapons/talismans, nothing is rolled
    # or dropped - every pending copy of a currency is summed and granted in one direct call.

    def _receives_in_run_items(self) -> bool:
        """True if anything is delivered during an Expedition (see _tick_in_run_deliveries) -
        weapon/talisman drops, Runes, traps, or Progressive Level/Flask."""
        return (self.randomize_weapons or self.randomize_talismans
                or "Runes" in self.currency_items or self.status_traps
                or self.progressive_levels or self.progressive_flasks)

    def _ensure_currency_ready(self) -> None:
        """Builds the currency writer once a currency option and the game connection are known
        (see _build_game_writers). Each currency's AOB is resolved independently - a failure only
        drops that one currency for the session. Murk/Sigils also need the shared WorldChrMan slot
        (for is_save_loaded(), their hub gate); if it fails, only those two are dropped."""
        if not self.currency_items or not self.reader.connected or self.currency_writer is not None:
            return
        func_addrs = {}
        for currency in sorted(self.currency_items):
            try:
                func_addrs[currency] = self.reader.resolve_currency_target(currency)
            except PointerNotFoundError as e:
                logger.error("%s grant write path unavailable (%s) - disabling it this session, "
                             "the read-only tracker is unaffected.", currency, e)
                self.currency_items.discard(currency)
        if self.currency_items.intersection(HUB_CURRENCIES):
            try:
                self._resolve_worldchrman()
            except PointerNotFoundError as e:
                logger.error("Save-loaded read path unavailable (%s) - disabling Murk/Sovereign "
                             "Sigil grants this session.", e)
                self.currency_items.difference_update(HUB_CURRENCIES)
                func_addrs = {k: v for k, v in func_addrs.items() if k not in HUB_CURRENCIES}
        if not func_addrs:
            return
        self.currency_writer = NightreignCurrencyWriter(self.reader.pm, func_addrs)
        logger.info("Currency grant writer resolved for: %s.", ", ".join(sorted(func_addrs)))

    async def _deliver_pending_currency(self, currency: str) -> None:
        """Grants every pending bundle of `currency` (game_data.CURRENCY_BUNDLES) in one call,
        with the same (index, player) keys as _deliver_pending_drops. Marked delivered once the
        call is dispatched and NEVER retried off the before/after counter reads, which only go to
        the log: a counter that read wrong would otherwise re-grant every tick, far worse than
        one missed grant."""
        if self.currency_writer is None or not self.currency_writer.supports(currency):
            return
        delivered_keys = self.run_state.delivered_currency_keys[currency]
        # (index, player) -> bundle item name, for every pending bundle of this currency.
        pending = {
            key: bundle
            for bundle in currency_bundle_names(currency)
            for key in self._accepted(bundle, self._pending_drop_keys(bundle, delivered_keys))
        }
        if not pending:
            return
        player_data = self.reader.read_player_data_base()
        if player_data is None:
            return  # transiently unreadable - retried next tick
        amount = min(sum(CURRENCY_BUNDLES[bundle][1] for bundle in pending.values()),
                     CURRENCY_GRANT_MAX)
        counter_offset = CURRENCY_COUNTER_OFFSETS[currency]
        before = self.reader.read_player_data_uint(counter_offset)
        ok = await asyncio.get_running_loop().run_in_executor(
            None, self.currency_writer.grant, currency, player_data, amount
        )
        if not ok:
            logger.warning("%s grant skipped - game not ready, will retry.", currency)
            return
        delivered_keys.update(pending)
        for bundle in pending.values():
            self._mark_offering_delivered(bundle)
        after = self.reader.read_player_data_uint(counter_offset)
        self._append_event({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "type": "currency_grant",
            "currency": currency,
            "amount": amount,
            "bundles": sorted([index, player, bundle] for (index, player), bundle in pending.items()),
            "before": before,
            "after": after,
        })
        logger.info("Granted %s %s from %s; counter %s -> %s.", amount, currency,
                    ", ".join(sorted(pending.values())), before, after)
        if self.overlay is not None:
            self._show_toast(f"+{amount:,} {currency}")

    def _ensure_trap_ready(self) -> None:
        """Builds the trap SpEffect writer once status_traps and the game connection are known
        (see _build_game_writers). Also needs the shared WorldChrMan slot (PlayerIns and HP); a
        failure of either only stops traps."""
        if not self.status_traps or not self.reader.connected or self.speffect_writer is not None:
            return
        try:
            func_addr = self.reader.resolve_speffect_target()
            self._resolve_worldchrman()
        except PointerNotFoundError as e:
            logger.error("Trap write path unavailable (%s) - traps won't go off this session, "
                         "the read-only tracker is unaffected.", e)
            return
        self.speffect_writer = NightreignSpEffectWriter(self.reader.pm, func_addr)
        logger.info("Trap SpEffect writer resolved.")

    def _maybe_start_trap(self) -> None:
        """Starts the oldest pending trap, one at a time and at most one per TRAP_COOLDOWN_SECONDS.
        Runs as a background task rather than awaited: a trap's applications are
        TRAP_APPLY_INTERVAL apart (several seconds in all), which would otherwise stall
        poll_loop's win detection."""
        if self.speffect_writer is None or self._worldchrman_slot is None:
            return
        if self._trap_task is not None and not self._trap_task.done():
            return
        if (self._last_trap_time is not None
                and time.monotonic() - self._last_trap_time < TRAP_COOLDOWN_SECONDS):
            return
        pending = sorted(
            (key, name) for name in STATUS_TRAPS
            for key in self._pending_drop_keys(name, self.run_state.delivered_trap_keys)
        )
        if pending:
            key, name = pending[0]
            self._trap_task = asyncio.create_task(self._fire_trap(key, name))

    async def _fire_trap(self, key: tuple, name: str) -> None:
        """Applies one trap's SpEffect STATUS_TRAPS[name] times to the player. Skipped (and
        retried next tick) while the player is dead/downed, so a trap isn't wasted on a corpse.
        Marked delivered on the first application that runs, so a disconnect partway through
        can't fire it twice."""
        sp_effect_id, applications = STATUS_TRAPS[name]
        hp = self.reader.read_player_hp(self._worldchrman_slot)
        if hp is None or hp[0] <= 0:
            return
        loop = asyncio.get_running_loop()
        applied = 0
        for i in range(applications):
            if i:
                await asyncio.sleep(TRAP_APPLY_INTERVAL)
            writer = self.speffect_writer
            player_ins = (self.reader.read_player_ins(self._worldchrman_slot)
                          if writer is not None and self.reader.connected else None)
            if player_ins is None:
                break
            if not await loop.run_in_executor(None, writer.apply, player_ins, sp_effect_id):
                break
            if not applied:
                self.run_state.delivered_trap_keys.add(key)
                self._last_trap_time = time.monotonic()
                self._announce_trap(name, key[1])
            applied += 1
        if not applied:
            return
        index, player = key
        self._append_event({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "type": "trap",
            "trap": name,
            "sp_effect_id": sp_effect_id,
            "applications": applied,
            "index": index,
            "player": player,
        })
        logger.info("%s went off (SpEffect %s x%s).", name, sp_effect_id, applied)

    def _announce_trap(self, name: str, sender: int) -> None:
        """Says which trap went off and who sent it, once its first application lands: a toast
        (DeathLink's style) plus the "Client" logger, since this module's logger doesn't reach the
        client window's main tab."""
        if sender == self.slot:
            text = f"\u2620 {name}!"
            message = f"{name} went off (from your own world)."
        else:
            sender_name = self.player_names.get(sender, "Archipelago")
            text = f"\u2620 {name} from {sender_name}"
            message = f"{name} from {sender_name} went off."
        logging.getLogger("Client").info(message)
        if self.overlay is not None:
            self._show_toast(text, style="death_link", duration=DEATH_LINK_TOAST_SECONDS)

    # --- Metaprogression (Progressive Level / Progressive Flask) ---

    def _ensure_metaprogression_ready(self) -> None:
        """Builds the level writer once progressive_levels and the game connection are known (see
        _build_game_writers). Only the level needs a resolved function - max flasks are a plain
        byte write."""
        if not self.progressive_levels or not self.reader.connected or self.level_writer is not None:
            return
        try:
            func_addr = self.reader.resolve_set_level_target()
        except PointerNotFoundError as e:
            logger.error("Progressive Level write path unavailable (%s) - your level won't be "
                         "raised this session, the read-only tracker is unaffected.", e)
            return
        self.level_writer = NightreignLevelWriter(self.reader.pm, func_addr)
        logger.info("Progressive Level writer resolved.")

    def _received_count(self, item_name: str) -> int:
        return sum(1 for i in self.items_received if lookup_id_to_name.get(i.item) == item_name)

    async def _apply_metaprogression_floors(self) -> None:
        """Raises the player's level and max flask charges to the floors this slot's received
        Progressive Level/Flask copies set (see game_data.level_floor/max_flask_floor). Only ever
        raises, so natural level-ups and flask pickups above the floor still count. Level is
        re-checked every tick, since it can drop mid-run; max flasks never drop, so they're only
        written once per Expedition (again if a new Progressive Flask arrives mid-run). A read of
        0 means PlayerGameData isn't populated yet and is skipped, never "raised"."""
        player_data = self.reader.read_player_data_base()
        if player_data is None:
            return

        now = time.monotonic()
        if self.level_writer is not None and (
            self._last_level_floor_attempt is None
            or now - self._last_level_floor_attempt >= LEVEL_FLOOR_RETRY_SECONDS
        ):
            level = self.reader.read_player_data_uint(PLAYER_LEVEL_OFFSET)
            floor = level_floor(self._received_count(PROGRESSIVE_LEVEL))
            if level and level < floor:
                self._last_level_floor_attempt = now
                ok = await asyncio.get_running_loop().run_in_executor(
                    None, self.level_writer.set_level, player_data, floor
                )
                if ok:
                    self._report_floor("level", level, floor, f"Level raised to {floor}")

        if self.progressive_flasks:
            floor = max_flask_floor(self._received_count(PROGRESSIVE_FLASK))
            if self._flask_floor_applied is None or self._flask_floor_applied < floor:
                flasks = self.reader.read_player_data_ubyte(MAX_FLASK_OFFSET)
                if not flasks:
                    return
                if flasks >= floor:
                    self._flask_floor_applied = floor
                elif set_max_flasks(self.reader.pm, player_data + MAX_FLASK_OFFSET, floor):
                    self._flask_floor_applied = floor
                    self._report_floor("max_flasks", flasks, floor, f"Max flasks raised to {floor}")

    def _report_floor(self, stat: str, before: int, after: int, toast: str) -> None:
        self._append_event({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "type": "metaprogression_floor",
            "stat": stat,
            "before": before,
            "after": after,
        })
        logger.info("Raised %s from %s to %s.", stat, before, after)
        if self.overlay is not None:
            self._show_toast(toast)

    # --- Per-run local state file ---
    # One file per AP world/slot (keyed by seed + slot name), so switching multiworld games
    # never mixes up which locations were sent. Also logs wins and unresolved boss_id detections.

    def _run_state_key(self) -> tuple[str, str]:
        seed_name = self.seed_name or "unknown_seed"
        slot_name = self.player_names.get(self.slot, self.auth or "unknown_slot")
        return seed_name, slot_name

    def _open_run_state(self) -> None:
        seed_name, slot_name = self._run_state_key()
        directory = Utils.user_path("nightreign")
        os.makedirs(directory, exist_ok=True)
        filename = (
            f"{_safe_filename_component(seed_name)}_{_safe_filename_component(slot_name)}.json"
        )
        self.run_state_path = os.path.join(directory, filename)
        existed = os.path.exists(self.run_state_path)
        self.run_state = RunState.load(self.run_state_path, seed_name, slot_name)
        if not existed:
            self.run_state.save(self.run_state_path)
        logger.info("Nightreign run state file: %s", self.run_state_path)

    def _append_event(self, event: dict) -> None:
        if not self.run_state_path:
            return
        self.run_state.append_event(self.run_state_path, event)

    # --- Memory polling ---
    # poll_loop attaches to the game, then runs one tick per POLL_INTERVAL: in_hub is read once and
    # fed to self._hub (hub/Expedition edges and settle timers, see hub_transitions.py), then each
    # feature's tick runs. Order that matters: _tick_win_signals checks the outcome pulse before
    # re-arming on Expedition entry, and gives the Night Aspect backup its last look on the hub flip
    # before the arena trace closes.

    async def poll_loop(self) -> None:
        """Polls the game process for wins and other state changes, and handles them."""
        while True:
            try:
                if not self.reader.connected:
                    attached = await self._attach_game()
                    if attached is None:
                        return
                    if not attached:
                        continue
                # A no-op once synced. This is the only retry for a failed write of the starting
                # boss/character's flag, which never arrives as a ReceivedItems packet.
                await self._sync_event_flags()
                # True in hub/menu/loading, False in an active run, None if transiently unreadable.
                in_hub = self.reader.read_hub_state()
                self._hub.update(in_hub, time.monotonic())
                await self._tick_win_signals()
                if self.death_link_mode != "off" or self._pending_death_link is not None:
                    await self._poll_death_link(in_hub)
                self._tick_all_bosses_patch(in_hub)
                await self._tick_dlc_reapply(in_hub)
                self._tick_lock_warnings(in_hub)
                await self._tick_hub_currency(in_hub)
                await self._tick_in_run_counters(in_hub)
                await self._tick_in_run_deliveries(in_hub)
                self._tick_overlay()
            except Exception:
                logger.exception("Error in Nightreign poll loop")
            await asyncio.sleep(POLL_INTERVAL)

    async def _attach_game(self) -> Optional[bool]:
        """One attempt to attach to nightreign.exe. True once attached (writers built), False after
        waiting out a retry delay, None if EasyAntiCheat is running and the client is shutting
        down."""
        # Writers from a dead process handle must not be reused.
        self._reset_game_session()
        try:
            if self.reader.connect():
                logger.info("Connected to nightreign.exe")
                self._build_game_writers()
                return True
            await asyncio.sleep(RECONNECT_INTERVAL)
            return False
        except EACDetectedError as e:
            # Not retried: nothing this client does is safe with EAC loaded, so the whole client
            # stops, not just polling.
            message = (
                f"EasyAntiCheat detected - {e} Shutting down; relaunch the game "
                "offline with Anti-Cheat disabled, then restart this client."
            )
            logger.error(message)
            # This module's logger doesn't reach the GUI's main tab, and this message must be
            # seen, so it also goes to the "Client" logger.
            logging.getLogger("Client").error(message)
            # Same as CommonClient's /exit. exit_event alone doesn't close the Kivy GUI, and
            # shutdown() would then wait on ui_task forever, so stop the UI too.
            if self.ui:
                self.ui.stop()
            self.exit_event.set()
            return None
        except PointerNotFoundError as e:
            logger.error("%s - is the game up to date with this client? Retrying in %ss.",
                         e, BUILD_MISMATCH_BACKOFF)
            await asyncio.sleep(BUILD_MISMATCH_BACKOFF)
            return False

    async def _tick_win_signals(self) -> None:
        """The outcome pulse (the fallback win signal - the primary is the buff-pick counter's
        Nightlord-kill tick in _tick_in_run_counters; the pulse never fires for Night Aspect, whose
        backup is the clear counter, _check_night_aspect_backup) and the hub edges that re-arm and
        close win detection. Must run after self._hub.update for this tick."""
        pulse = self.reader.read_outcome_pulse()
        if pulse == 1 and self._last_pulse == 0:
            await self._trigger_win("outcome pulse")
        if pulse is not None:
            self._last_pulse = pulse
        if self._hub.entered_expedition:
            # Re-arm win detection on Expedition entry only, not on hub arrival: the pulse can
            # still be held high after in_hub flips True (the results screen), and re-arming there
            # would let it count the same win twice.
            self._win_handled_this_run = False
            self._arena_trace = None
        if self._hub.entered_hub:
            # Last look before the arena trace closes, in case the counter's write landed between
            # the previous in-run tick and the hub flip.
            await self._check_night_aspect_backup()
            self._report_arena_exit_without_win()

    def _tick_all_bosses_patch(self, in_hub: Optional[bool]) -> None:
        """unlock_all_bosses_in_game's menu patch, written once per hub visit (it's a write to
        live game code, so not every tick). in_hub also reads True at the main menu, so
        is_save_loaded() keeps the patch out of the main menu, where it has never been tested. A
        failed write leaves the latch unset and retries next tick."""
        if in_hub is False:
            # Re-arm on every Expedition (also after a /unlock mid-run), so the next hub visit
            # patches once more.
            self._all_bosses_unlocked_this_hub = False
        if (self.unlock_all_bosses_in_game and self.writer is not None
                and self._all_bosses_unlock_addr is not None
                and self._worldchrman_slot is not None and in_hub
                and not self._all_bosses_unlocked_this_hub
                and self.reader.is_save_loaded(self._worldchrman_slot)):
            self._all_bosses_unlocked_this_hub = self.writer.set_all_bosses_unlocked(
                self._all_bosses_unlock_addr, True
            )

    async def _tick_dlc_reapply(self, in_hub: Optional[bool]) -> None:
        """DLC characters' flags only stick once a save is loaded (see game_data.DLC_CHARACTERS),
        so re-fire them once per hub visit, after the same settle margin as Murk/Sigils and the
        same is_save_loaded() main-menu guard."""
        if not (self.writer is not None and self._worldchrman_slot is not None
                and self._dlc_character_reapply_wanted()):
            return
        if in_hub is False:
            self._dlc_character_flags_set_this_hub = False
        elif (in_hub and not self._dlc_character_flags_set_this_hub
              and self._hub.hub_settled(time.monotonic(), HUB_ENTRY_SETTLE_SECONDS)
              and self.reader.is_save_loaded(self._worldchrman_slot)):
            self._dlc_character_flags_set_this_hub = await self._set_dlc_character_flags()

    def _tick_lock_warnings(self, in_hub: Optional[bool]) -> None:
        """One locked-boss and one locked-character warning per Expedition (see
        _warn_if_boss_locked/_warn_if_character_locked). Re-armed on every hub tick, including a
        fresh connection's first ticks before any Expedition. boss_id and the character can lag a
        tick or two behind the hub-exit edge (the same drift win detection tolerates), so an
        unreadable value just means try again next tick."""
        if self.gate_boss_access:
            if in_hub:
                self._locked_boss_warned = False
            elif in_hub is False and not self._locked_boss_warned:
                nightlord, everdark = self._read_run_boss()
                if nightlord is not None:
                    self._locked_boss_warned = True
                    self._warn_if_boss_locked(nightlord, everdark)

        if self.gate_character_access:
            if in_hub:
                self._locked_character_warned = False
            elif in_hub is False and not self._locked_character_warned:
                character_name = self.reader.read_character_class_name()
                if character_name is not None:
                    self._locked_character_warned = True
                    self._warn_if_character_locked(character_name)

    async def _tick_hub_currency(self, in_hub: Optional[bool]) -> None:
        """Grants pending Murk/Sovereign Sigils once the hub has settled. in_hub alone also reads
        True at the main menu, so is_save_loaded() makes sure they only go into a loaded save."""
        if not self.currency_items.intersection(HUB_CURRENCIES):
            return
        if (in_hub and self._hub.hub_settled(time.monotonic(), HUB_ENTRY_SETTLE_SECONDS)
                and self._worldchrman_slot is not None
                and self.reader.is_save_loaded(self._worldchrman_slot)):
            for currency in HUB_CURRENCIES:
                if currency in self.currency_items:
                    await self._deliver_pending_currency(currency)

    async def _tick_in_run_counters(self, in_hub: Optional[bool]) -> None:
        """Day phase (Night 1/Night 2 Clear checks) and the buff-pick counter (the primary
        Nightlord-kill signal, see game_data.is_nightlord_kill_tick), read on every in-run tick,
        plus the arena trace and Night Aspect backup that hang off them."""
        if in_hub:
            # Reset in the hub, so the previous Expedition's readings can't make a false edge in
            # the next one.
            self._last_day_phase = None
            self._last_buff_pick_raw = None
            return
        if in_hub is None:
            return
        timestamp = datetime.now(timezone.utc).isoformat()

        # Always read (cheap); _credit_night_phase_check itself skips sending when night_checks
        # is off.
        day_phase = self.reader.read_day_phase()
        if day_phase is not None:
            if self._last_day_phase == DAY_PHASE_NIGHT_1 and day_phase == DAY_PHASE_DAY_2:
                await self._credit_night_phase_check(location_name_night1, "night1_clear", timestamp)
            if self._last_day_phase == DAY_PHASE_NIGHT_2 and day_phase == DAY_PHASE_DAY_3:
                await self._credit_night_phase_check(location_name_night2, "night2_clear", timestamp)
            self._last_day_phase = day_phase

        buff_raw = self.reader.read_buff_pick_count()
        self._trace_arena(day_phase, buff_raw)
        await self._check_night_aspect_backup()
        if buff_raw is not None:
            if self._last_buff_pick_raw is not None and buff_raw != self._last_buff_pick_raw:
                # Logged all run, not just in the arena: a report whose log never shows this line
                # had a dead counter, i.e. no primary win signal.
                logger.info("Buff-pick counter %s -> %s (day phase %s).",
                            self._last_buff_pick_raw, buff_raw, day_phase)
            if is_nightlord_kill_tick(self._last_buff_pick_raw, buff_raw, day_phase):
                await self._trigger_win("buff-pick counter in the Nightlord arena")
            self._last_buff_pick_raw = buff_raw

    async def _tick_in_run_deliveries(self, in_hub: Optional[bool]) -> None:
        """Traps, Progressive Level/Flask floors, Runes and weapon/talisman drops, once the
        Expedition has been running EXPEDITION_ENTRY_SETTLE_SECONDS (past the fly-in)."""
        if not self._receives_in_run_items():
            return
        if in_hub:
            self._locked_run_drop_withheld_warned = False
            # Every Expedition starts back at the game's own max flasks.
            self._flask_floor_applied = None
            return
        if in_hub is None or not self._hub.expedition_settled(time.monotonic(),
                                                              EXPEDITION_ENTRY_SETTLE_SECONDS):
            return
        # Traps aren't rewards, so unlike drops below they still go off on a locked run.
        if self.status_traps:
            self._maybe_start_trap()
        # Nothing is spent raising level/flasks, so this also applies on a locked run.
        if self.progressive_levels or self.progressive_flasks:
            await self._apply_metaprogression_floors()
        self._offering_run_locked = self._current_run_is_locked()
        if self._offering_run_locked:
            # This run's win won't be sent, so don't spend drops/Runes on it. They stay pending
            # for a later, unlocked run. Warned once per run.
            if not self._locked_run_drop_withheld_warned:
                self._locked_run_drop_withheld_warned = True
                logger.info(
                    "Withholding weapon/talisman/rune deliveries this run - the "
                    "current boss and/or character isn't unlocked for this slot yet."
                )
            return
        # Runes are a counter increment, so flying doesn't matter.
        if "Runes" in self.currency_items:
            await self._deliver_pending_currency("Runes")
        # Checked every tick: a drop only lands while the player is grounded
        # (memory_offsets.is_flying_animation). Delivered keys dedupe retries.
        animation = (
            self.reader.read_current_animation(self._worldchrman_slot)
            if self._worldchrman_slot is not None else None
        )
        self._offering_flying = animation is None or is_flying_animation(animation)
        if not self._offering_flying:
            if self.randomize_weapons:
                await self._deliver_pending_weapons()
            if self.randomize_talismans:
                await self._deliver_pending_talismans()

    def _tick_overlay(self) -> None:
        """Boss/character debug panel plus the toast, for every slot, updated every tick in both
        the hub and an Expedition so readings can be compared across that boundary."""
        if self.overlay is None:
            return
        debug_boss = self.reader.read_boss_id()
        boss_desc = debug_boss.name or debug_boss.message or debug_boss.status
        character = self.reader.read_character_class_name()
        everdark = self.reader.read_everdark_flag()

        # Re-send the toast every tick until its expiry (set by _show_toast), then clear it.
        toast_text = None
        if self._toast_expiry is not None:
            if time.monotonic() < self._toast_expiry:
                toast_text = self._toast_text
            else:
                self._toast_text = None
                self._toast_expiry = None

        # The overlay outlives a game restart, so pass the current pid every tick.
        self.overlay.state.update(
            self.reader.pm.process_id, debug_boss.raw, boss_desc, character, everdark,
            toast_text, self._toast_style,
        )

    # --- DeathLink ---
    # See death_link.py for how a down/death is detected and why a down caused by a received
    # DeathLink is never sent back out.

    def set_death_link_mode(self, mode: str, from_command: bool = False) -> None:
        self.death_link_mode = mode
        if from_command:
            self._death_link_overridden = True
        self._death_link_detector.reset()
        asyncio.create_task(self.update_death_link(mode != "off"))
        self._ensure_animation_ready()

    def on_deathlink(self, data: dict) -> None:
        super().on_deathlink(data)
        if self.death_link_mode != "off":
            # Applied (or dropped) on the next poll tick, which has the live run/HP state.
            self._pending_death_link = data

    async def _poll_death_link(self, in_hub: Optional[bool]) -> None:
        pending, self._pending_death_link = self._pending_death_link, None
        source = pending.get("source", "someone") if pending else None
        now = time.monotonic()

        if in_hub:
            if self._hub.entered_hub and self._death_link_detector.run_ended(
                    self.death_link_mode, won=self._win_handled_this_run):
                await self._send_death_link()
            if pending:
                logger.info("DeathLink from %s ignored - not in an Expedition.", source)
            return
        if in_hub is None or self._worldchrman_slot is None:
            if pending:
                logger.info("DeathLink from %s ignored - game state unreadable right now.", source)
            return

        hp_reading = self.reader.read_player_hp(self._worldchrman_slot)
        animation = self.reader.read_current_animation(self._worldchrman_slot)
        if pending:
            self._apply_death_link(pending, hp_reading, animation, now)
        hp, max_hp = hp_reading if hp_reading else (None, None)
        if self._death_link_detector.update(hp, max_hp, animation, self.death_link_mode, now):
            await self._send_death_link()

    def _apply_death_link(self, data: dict, hp_reading: Optional[tuple], animation: Optional[int],
                          now: float) -> None:
        source = data.get("source", "someone")
        if hp_reading is None or hp_reading[0] <= 0 or self._death_link_detector.downed:
            logger.info("DeathLink from %s ignored - already down.", source)
            return
        if animation is not None and is_flying_animation(animation):
            # Mid-flight (the Expedition fly-in, or respawning after a death) - untested there.
            logger.info("DeathLink from %s ignored - mid-flight.", source)
            return
        address = self.reader.player_hp_address(self._worldchrman_slot)
        if address is None or not set_player_hp(self.reader.pm, address, 0):
            logger.warning("DeathLink from %s couldn't be applied - HP write failed.", source)
            return
        self._death_link_detector.link_applied(now)
        cause = data.get("cause") or f"{source} died"
        if self.overlay is not None:
            self._show_toast(f"\u2620 DeathLink: {cause}", style="death_link",
                             duration=DEATH_LINK_TOAST_SECONDS)

    async def _send_death_link(self) -> None:
        name = self.player_names.get(self.slot, self.auth or "Someone")
        await self.send_death(f"{name} fell to the night.")
        if self.overlay is not None:
            self._show_toast("\u2620 DeathLink sent", style="death_link")

    def _resolve_win_context(self) -> WinContext:
        """Reads boss_id/character (and everdark, once boss_id matches) together and says which
        check they point at, or why none (WinContext.skip). Shared by _handle_win, which logs each
        skip reason as its own run-state event, and the Night 1/Night 2 Clear checks, which fire
        from poll_loop independently of the win pulse and just skip. Access isn't checked here -
        callers use _missing_access, so _handle_win can keep its locked-character skip ahead of
        the boss skips."""
        boss = self.reader.read_boss_id()
        character_name = self.reader.read_character_class_name()
        character = character_name if self.per_character_checks else None

        def context(skip: Optional[str], everdark: bool = False) -> WinContext:
            return WinContext(boss, character_name, character, everdark, skip)

        if self.per_character_checks and character_name is None:
            return context(SKIP_CHARACTER_UNREADABLE)
        if boss.status != "matched":
            return context(SKIP_UNMATCHED_BOSS)
        everdark = bool(self.reader.read_everdark_flag())  # None (unreadable) treated as False
        if everdark and boss.name not in EVERDARK_NIGHTLORDS:
            return context(SKIP_NO_EVERDARK_FORM, everdark)
        if everdark and boss.name not in self.everdark_nightlords:
            return context(SKIP_EVERDARK_NOT_INCLUDED, everdark)
        return context(None, everdark)

    async def _credit_threshold(
        self, new_total: int, thresholds: list, name_fn, event_type: str,
    ) -> None:
        """Sends every threshold location up to new_total not yet in checked_location_ids - all
        of them, not just the one just crossed, so an earlier one can't stay unsent.
        name_fn(threshold) gives the location name. The caller updates the counter and logs its
        own event."""
        newly_earned = []  # (location_id, name)
        for threshold in thresholds:
            if threshold > new_total:
                break
            name = name_fn(threshold)
            location_id = location_name_to_id.get(name)
            if location_id is not None and location_id not in self.run_state.checked_location_ids:
                self.run_state.checked_location_ids.add(location_id)
                newly_earned.append((location_id, name))
        if not newly_earned:
            return
        for _location_id, name in newly_earned:
            logger.info("%s threshold reached: %s (total=%s)", event_type, name, new_total)
        await self.check_locations([location_id for location_id, _name in newly_earned])

    async def _credit_single_check(self, name: str, event_type: str, timestamp: str) -> None:
        """Sends one location unless it's already in run_state.checked_location_ids."""
        location_id = location_name_to_id.get(name)
        if location_id is None or location_id in self.run_state.checked_location_ids:
            return
        self.run_state.checked_location_ids.add(location_id)
        logger.info("%s check sent: %s", event_type, name)
        self._append_event({"timestamp": timestamp, "type": event_type, "location": name})
        await self.check_locations([location_id])

    async def _credit_night_phase_check(self, name_fn, event_type: str, timestamp: str) -> None:
        """Night 1/Night 2 Clear: sends the one location for the current Nightlord/character/
        Everdark combo when the context resolves and the slot has access. Does nothing with
        night_checks off."""
        if not self.night_checks:
            return
        ctx = self._resolve_win_context()
        if ctx.skip is not None or any(self._missing_access(ctx.nightlord, ctx.everdark,
                                                            ctx.character)):
            return
        await self._credit_single_check(name_fn(ctx.nightlord, ctx.character, ctx.everdark),
                                        event_type, timestamp)

    async def _handle_win_count(self, timestamp: str) -> None:
        """Increments this seed's win count and sends any newly crossed threshold. Deliberately
        ignores gating, check style and the included bosses/characters: the threshold isn't tied
        to any boss or character, so every real win counts."""
        self.run_state.win_count += 1
        self._append_event({
            "timestamp": timestamp, "type": "win_count", "win_count": self.run_state.win_count,
        })
        await self._credit_threshold(
            self.run_state.win_count, self.win_count_thresholds, location_name_win_count, "win_count",
        )

    def _trace_arena(self, day_phase: Optional[int], buff_raw: Optional[int]) -> None:
        """Diagnostics only: records the win signals seen from Day 3 Nightlord-arena entry until
        the hub, so a run that ends without a detected win (see _report_arena_exit_without_win)
        leaves enough in the log/event file to tell which signal failed. Also logs every change of
        memory_reader.ARENA_CANDIDATE_OFFSETS (unverified Night Aspect kill signals), and takes the
        arena-entry baseline for the backup Night Aspect trigger (_check_night_aspect_backup).
        Keeps watching after day_phase leaves Day 3: the kill-time writes may land after it."""
        if self._arena_trace is None:
            if day_phase != DAY_PHASE_DAY_3:
                return
            boss = self.reader.read_boss_id()
            candidates = {offset: self.reader.read_gamedataman_ubyte(offset)
                          for offset in ARENA_CANDIDATE_OFFSETS}
            self._arena_trace = {
                "raw_boss_id": boss.raw, "boss": boss.name, "buff_picks_at_entry": buff_raw,
                "buff_picks_last": buff_raw, "pulse_seen": False,
                # None unless the boss is Night Aspect - the backup trigger only covers it.
                "na_clear_baseline": (self.reader.read_night_aspect_clear_count()
                                      if boss.name == "Night Aspect" else None),
                "candidates_at_entry": {f"{o:#x}": v for o, v in candidates.items()},
                "candidates_last": {f"{o:#x}": v for o, v in candidates.items()},
            }
            logger.info("Entered the Nightlord arena (boss_id=%s, %s, buff_picks=%s, "
                        "GameDataMan candidates %s).", boss.raw, boss.name or boss.status, buff_raw,
                        self._format_candidates(self._arena_trace["candidates_at_entry"]))
            if buff_raw == 0:
                logger.warning(
                    "The buff-pick counter is still 0 in the Nightlord arena - normally the Night "
                    "1/2 boss rewards have moved it by now, so its kill tick may not fire. The win "
                    "falls back to the outcome pulse (Night Aspect: the clear counter).")
            return
        if buff_raw is not None and buff_raw != self._arena_trace["buff_picks_last"]:
            self._arena_trace["buff_picks_last"] = buff_raw
        last = self._arena_trace["candidates_last"]
        for offset in ARENA_CANDIDATE_OFFSETS:
            key = f"{offset:#x}"
            value = self.reader.read_gamedataman_ubyte(offset)
            if value is not None and value != last[key]:
                logger.info("Nightlord arena: GameDataMan+%s %s -> %s (day phase %s).",
                            key, last[key], value, day_phase)
                last[key] = value
        if self._last_pulse == 1:
            self._arena_trace["pulse_seen"] = True

    @staticmethod
    def _format_candidates(values: dict) -> str:
        return " ".join(f"{key}={value}" for key, value in values.items())

    async def _check_night_aspect_backup(self) -> None:
        """Backup Night Aspect win trigger (game_data.is_night_aspect_clear). Night Aspect never
        fires the outcome pulse, so without this its only signal is the buff-pick kill tick, which
        can stay at 0 for a whole run (seen in a co-op host's log)."""
        trace = self._arena_trace
        if trace is None or self._win_handled_this_run or trace["na_clear_baseline"] is None:
            return
        count = self.reader.read_night_aspect_clear_count()
        if is_night_aspect_clear(trace["na_clear_baseline"], count):
            await self._trigger_win(
                f"Night Aspect clear counter {trace['na_clear_baseline']} -> {count} (backup)")

    def _report_arena_exit_without_win(self) -> None:
        if self._arena_trace is None or self._win_handled_this_run:
            return
        trace = self._arena_trace
        self._arena_trace = None
        logger.warning(
            "Left the Nightlord arena without detecting a win (boss_id=%s, buff_picks %s -> %s, "
            "outcome pulse %s, Night Aspect clear counter baseline %s, GameDataMan candidates "
            "%s -> %s). If you won this fight, please report it with this log file.",
            trace["raw_boss_id"], trace["buff_picks_at_entry"], trace["buff_picks_last"],
            "seen" if trace["pulse_seen"] else "never fired", trace["na_clear_baseline"],
            self._format_candidates(trace["candidates_at_entry"]),
            self._format_candidates(trace["candidates_last"]),
        )
        self._append_event({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "type": "arena_exit_without_win",
            **trace,
        })

    async def _trigger_win(self, source: str) -> None:
        """Runs _handle_win at most once per Expedition. Several independent signals can report
        the same win - the buff-pick counter's Nightlord-kill tick, ~7s later the outcome pulse,
        and for Night Aspect the clear counter (_check_night_aspect_backup) - and without this a
        win would double-increment win_count. Re-armed on Expedition entry in _tick_win_signals."""
        if self._win_handled_this_run:
            return
        self._win_handled_this_run = True
        logger.info("Nightlord win detected via %s.", source)
        await self._handle_win()

    async def _handle_win(self) -> None:
        ctx = self._resolve_win_context()
        boss, character_name = ctx.boss, ctx.character_name
        timestamp = datetime.now(timezone.utc).isoformat()

        if self.win_count_checks and boss.status == "matched":
            await self._handle_win_count(timestamp)

        if ctx.skip == SKIP_CHARACTER_UNREADABLE:
            logger.warning("Detected a win, but couldn't read the character class - skipping "
                            "this check.")
            return

        # Checked before the boss skips, and only with per_character_checks (ctx.character is
        # None otherwise). The flag write should already stop the player picking the character,
        # but a save can have it unlocked anyway, or the flag sync can fail.
        _, missing_character = self._missing_access(None, False, ctx.character)
        if missing_character is not None:
            logger.info(
                "Win detected as %s, but this slot hasn't received %s's Character Access item "
                "yet - not sending.", character_name, character_name,
            )
            self._append_event({
                "timestamp": timestamp,
                "type": "locked_character_win_skipped",
                "character": character_name,
            })
            return

        if ctx.skip == SKIP_UNMATCHED_BOSS:
            message = (
                boss.message or f"boss_id {boss.raw} could not be resolved (status={boss.status})"
            )
            logger.warning(message)
            self._append_event({
                "timestamp": timestamp,
                "type": "unmatched_boss",
                "character": character_name,
                "raw_boss_id": boss.raw,
                "status": boss.status,
                "message": message,
            })
            return

        if ctx.skip == SKIP_NO_EVERDARK_FORM:
            # Shouldn't happen. Deliberately not credited as the normal "Defeat X", which isn't
            # what was fought.
            logger.info(
                "Win detected as Everdark %s, but this Nightlord has no Everdark form - not "
                "sending.", boss.name,
            )
            self._append_event({
                "timestamp": timestamp, "type": "everdark_win_skipped", "character": character_name,
                "boss": boss.name, "raw_boss_id": boss.raw, "reason": "no_everdark_form",
            })
            return

        if ctx.skip == SKIP_EVERDARK_NOT_INCLUDED:
            # everdark_nightlords is this slot's included "Everdark X" entries; without one there's
            # no location or Access item for it.
            logger.info(
                "Win detected as Everdark %s, but this slot's included_nightlords doesn't "
                "include \"Everdark %s\" - not sending.", boss.name, boss.name,
            )
            self._append_event({
                "timestamp": timestamp, "type": "everdark_win_skipped", "character": character_name,
                "boss": boss.name, "raw_boss_id": boss.raw, "reason": "not_included",
            })
            return

        # Past the skips above, ctx.everdark means an included Everdark Sovereign, a separate boss
        # with its own "Everdark X Access" item.
        is_everdark_win = ctx.everdark
        missing_boss, _ = self._missing_access(boss.name, is_everdark_win, None)
        if missing_boss is not None:
            # The real gate, not just a backstop: the 6 secondary bosses share EventFlag 110, so
            # owning only "Augur Access" still lets the player queue into Fissure in the Fog.
            # Everdark Sovereigns have no EventFlag at all, so this is their only gate.
            logger.info(
                "Win detected against %s, but this slot hasn't received %s yet - not sending.",
                nightlord_entry(boss.name, is_everdark_win), missing_boss,
            )
            self._append_event({
                "timestamp": timestamp,
                "type": "locked_boss_win_skipped",
                "character": character_name,
                "boss": boss.name,
                "everdark": is_everdark_win,
            })
            return

        if is_everdark_win:
            name = (location_name_everdark(character_name, boss.name) if self.per_character_checks
                    else location_name_everdark_boss_only(boss.name))
        else:
            name = (location_name(character_name, boss.name) if self.per_character_checks
                    else location_name_boss_only(boss.name))
        location_id = location_name_to_id.get(name)
        if location_id is None:
            # Not in this player's included_characters/included_nightlords - nothing to send.
            logger.info(
                "Win detected (%s) but that location isn't in this slot's options - not sending.",
                name,
            )
            self._append_event({
                "timestamp": timestamp, "type": "win_location_not_in_slot", "location": name,
                "raw_boss_id": boss.raw, "everdark": is_everdark_win,
            })
            return

        logger.info("Win detected: %s (boss_id=%s)", name, boss.raw)
        self.run_state.checked_location_ids.add(location_id)
        self._append_event({
            "timestamp": timestamp,
            "type": "win",
            "everdark": is_everdark_win,
            "character": character_name,
            "raw_boss_id": boss.raw,
            "matched": boss.name,
            "location": name,
        })
        await self.check_locations([location_id])

        # The checks_per_boss - 1 bonus locations for the same combination, covered by the access
        # checks above. A repeat defeat sends nothing: they're already in checked_location_ids.
        character_key = character_name if self.per_character_checks else None
        bonus_sent = []  # (location_id, name)
        for index in bonus_indices(self.checks_per_boss):
            bonus_name = location_name_kill_bonus(boss.name, index, character_key, is_everdark_win)
            bonus_id = location_name_to_id.get(bonus_name)
            if bonus_id is not None and bonus_id not in self.run_state.checked_location_ids:
                self.run_state.checked_location_ids.add(bonus_id)
                bonus_sent.append((bonus_id, bonus_name))
        if bonus_sent:
            for _bonus_id, bonus_name in bonus_sent:
                logger.info("Nightlord bonus check sent: %s", bonus_name)
            self._append_event({
                "timestamp": timestamp, "type": "nightlord_bonus",
                "locations": [name for _bonus_id, name in bonus_sent],
            })
            await self.check_locations([bonus_id for bonus_id, _name in bonus_sent])

        # If the Defeat location was already collected server-side, check_locations() sends
        # nothing and no RoomUpdate comes back to trigger this - so check the goal here too.
        await self._maybe_declare_goal()

    def print_status(self) -> None:
        """Prints the memory reader's live readings, for debugging. Logged via "Client" so it
        shows in the GUI's main tab."""
        output = logging.getLogger("Client")
        if not self.reader.connected:
            output.info("Nightreign: not connected to the game process.")
            return
        character = self.reader.read_character_class_name()
        boss = self.reader.read_boss_id()
        in_hub = self.reader.read_hub_state()
        pulse = self.reader.read_outcome_pulse()
        boss_desc = boss.name or boss.message or boss.status
        output.info(
            "Nightreign status: character=%s  boss_id=%s (%s)  in_hub=%s  outcome_pulse=%s  "
            "day_phase=%s  buff_picks=%s  weapon_pickups=%s  night_aspect_clears=%s  "
            "death_link=%s  run_state=%s",
            character, boss.raw, boss_desc, in_hub, pulse, self.reader.read_day_phase(),
            self.reader.read_buff_pick_count(), self.reader.read_weapon_pickup_count(),
            self.reader.read_night_aspect_clear_count(), self.death_link_mode, self.run_state_path
        )


async def main(args) -> None:
    """Main entry point for the Nightreign client."""
    ctx = NightreignContext(args.connect, args.password)
    ctx.auth = args.name
    ctx.server_task = asyncio.create_task(server_loop(ctx), name="server loop")
    ctx.poll_task = asyncio.create_task(ctx.poll_loop(), name="Nightreign poll loop")

    if gui_enabled:
        ctx.run_gui()
    ctx.run_cli()

    await ctx.exit_event.wait()
    await ctx.shutdown()


def launch(*launch_args: str) -> None:
    # Writes logs/NightreignClient_<timestamp>.txt, so a failed run leaves a log to report.
    Utils.init_logging("NightreignClient", exception_logger="Client")
    colorama.just_fix_windows_console()
    parser = get_base_parser(description="Archipelago Elden Ring Nightreign Client")
    parser.add_argument("--name", default=None, help="Slot Name to connect as.")
    args = parser.parse_args(launch_args)
    asyncio.run(main(args))
    colorama.deinit()
