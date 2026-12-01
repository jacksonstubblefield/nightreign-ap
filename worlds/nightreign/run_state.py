"""The per-seed run state file for Elden Ring Nightreign, kept free of any memory/AP access so it
can be tested on its own (see test/test_run_state.py).

One JSON file per AP seed + slot (client.py's _open_run_state picks the path), so switching
multiworld games never mixes up which locations were sent or which items were already dropped.
It holds:
- checked_locations: every location this client has sent, replayed to the server on reconnect.
- win_count: the seed's running win total for the "Win N Expeditions" checks.
- delivered_*_keys: (item index, sending player) keys of in-run items already dropped in game, so
  a reconnect never re-drops them. Currency keys are kept per currency.
- events: an append-only log of wins, checks, drops and unresolved boss_id detections.

Every field is defined once, in RunState, and read/written only by to_json()/from_json(). Fields
missing from an older file fall back to their defaults, and keys the client no longer uses (e.g.
the retired weak_reward_counts/strong_reward_counts) are ignored and dropped on the next save.
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

from .game_data import CURRENCIES

logger = logging.getLogger("NightreignClient")

# (item index, sending player) - one received AP item, see client.py's _pending_drop_keys.
DropKey = tuple[int, int]

DEFAULT_SEED_NAME = "unknown_seed"
DEFAULT_SLOT_NAME = "unknown_slot"


def _empty_currency_keys() -> dict[str, set[DropKey]]:
    return {name: set() for name in CURRENCIES}


def _keys_from_json(raw: Optional[Iterable]) -> set[DropKey]:
    return {(int(index), int(player)) for index, player in raw or []}


def _keys_to_json(keys: Iterable[DropKey]) -> list[list[int]]:
    return sorted([index, player] for index, player in keys)


@dataclass
class RunState:
    seed_name: str = DEFAULT_SEED_NAME
    slot_name: str = DEFAULT_SLOT_NAME
    checked_location_ids: set[int] = field(default_factory=set)
    win_count: int = 0
    delivered_weapon_keys: set[DropKey] = field(default_factory=set)
    delivered_talisman_keys: set[DropKey] = field(default_factory=set)
    delivered_currency_keys: dict[str, set[DropKey]] = field(default_factory=_empty_currency_keys)
    delivered_trap_keys: set[DropKey] = field(default_factory=set)
    events: list[dict] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        # Key order matches the files written before this module existed.
        return {
            "seed_name": self.seed_name,
            "slot_name": self.slot_name,
            "checked_locations": sorted(self.checked_location_ids),
            "win_count": self.win_count,
            "delivered_weapon_keys": _keys_to_json(self.delivered_weapon_keys),
            "delivered_talisman_keys": _keys_to_json(self.delivered_talisman_keys),
            "delivered_currency_keys": {
                name: _keys_to_json(keys) for name, keys in self.delivered_currency_keys.items()
            },
            "delivered_trap_keys": _keys_to_json(self.delivered_trap_keys),
            "events": list(self.events),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> RunState:
        """Raises ValueError/TypeError/AttributeError on a malformed file - load() turns those into
        the defaults."""
        if not isinstance(data, dict):
            raise TypeError(f"run state must be a JSON object, got {type(data).__name__}")
        saved_currency_keys = data.get("delivered_currency_keys") or {}
        events = data.get("events") or []
        if not isinstance(events, list):
            raise TypeError("run state 'events' must be a list")
        return cls(
            seed_name=str(data.get("seed_name", DEFAULT_SEED_NAME)),
            slot_name=str(data.get("slot_name", DEFAULT_SLOT_NAME)),
            checked_location_ids={int(x) for x in data.get("checked_locations") or []},
            win_count=int(data.get("win_count", 0)),
            delivered_weapon_keys=_keys_from_json(data.get("delivered_weapon_keys")),
            delivered_talisman_keys=_keys_from_json(data.get("delivered_talisman_keys")),
            # Only currencies the client can still grant; an unknown name is ignored.
            delivered_currency_keys={
                name: _keys_from_json(saved_currency_keys.get(name))
                for name in CURRENCIES
            },
            delivered_trap_keys=_keys_from_json(data.get("delivered_trap_keys")),
            events=list(events),
        )

    @classmethod
    def load(cls, path: str, seed_name: str = DEFAULT_SEED_NAME,
             slot_name: str = DEFAULT_SLOT_NAME) -> RunState:
        """Reads the file at `path`. A missing or unreadable file gives the defaults (a corrupt one
        is logged, and left alone until the next save overwrites it). seed_name/slot_name always
        come from the caller - they're what the path was built from."""
        state = cls()
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    state = cls.from_json(json.load(f))
            except (OSError, ValueError, TypeError, AttributeError) as e:
                logger.warning("Could not read existing Nightreign run state at %s: %s", path, e)
                state = cls()
        state.seed_name = seed_name
        state.slot_name = slot_name
        return state

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_json(), f, indent=2)

    def append_event(self, path: str, event: dict) -> None:
        """Logs `event` and saves the whole state, so every state change made alongside an event
        (a check sent, an item dropped, a win counted) is persisted at the same time."""
        self.events.append(event)
        self.save(path)
