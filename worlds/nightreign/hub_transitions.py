"""Hub/Expedition transition tracking for the client's poll loop, kept free of any memory/AP access
so it can be unit-tested on its own (see test/test_hub_transitions.py).

poll_loop reads the game's in_hub state once per tick: True in the Roundtable Hold, the main menu
and loading screens, False during an Expedition, None when it can't be read (for a tick or two
around a scene transition). This class turns those readings into edges and timers:

- A None reading doesn't change the known state or make an edge: True, None, False is still one
  Expedition-entry edge.
- The first reading after a reset is not an edge: there's no known previous state to leave.
- The timers start on the tick that first reads the new state, including the first reading after a
  reset (attaching to a game that's already mid-Expedition starts the Expedition timer then).
- A None reading restarts the hub timer but not the Expedition timer. The hub settle margin exists
  to clear a load, and an unreadable tick in the hub may be one; mid-Expedition, the settle window
  only needs to outlast the fly-in.
"""
from __future__ import annotations

from typing import Optional


class HubTransitions:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        # Last known reading, None until the first readable tick.
        self.in_hub: Optional[bool] = None
        # Edges: each is True only for the one tick the known state flips that way.
        self.entered_hub = False
        self.entered_expedition = False
        # When this hub stay / Expedition was first read (None outside it).
        self._hub_since: Optional[float] = None
        self._expedition_since: Optional[float] = None

    def update(self, in_hub: Optional[bool], now: float) -> None:
        """Feed one poll tick's reading. Call exactly once per tick, before anything reads the
        edges, which only hold for that tick."""
        previous = self.in_hub
        self.entered_hub = in_hub is True and previous is False
        self.entered_expedition = in_hub is False and previous is True
        if in_hub is None:
            self._hub_since = None
            return
        self.in_hub = in_hub
        if in_hub:
            self._expedition_since = None
            if self._hub_since is None:
                self._hub_since = now
        else:
            self._hub_since = None
            if self._expedition_since is None:
                self._expedition_since = now

    def seconds_in_hub(self, now: float) -> Optional[float]:
        """Seconds since the hub was first read on this stay (or since the last unreadable tick
        during it), or None outside the hub and on an unreadable tick."""
        return None if self._hub_since is None else now - self._hub_since

    def seconds_in_expedition(self, now: float) -> Optional[float]:
        """Seconds since the Expedition was first read on this run, or None outside one."""
        return None if self._expedition_since is None else now - self._expedition_since

    def hub_settled(self, now: float, settle_seconds: float) -> bool:
        """True once the hub has been read for at least settle_seconds, unbroken by a None."""
        elapsed = self.seconds_in_hub(now)
        return elapsed is not None and elapsed >= settle_seconds

    def expedition_settled(self, now: float, settle_seconds: float) -> bool:
        """True once an Expedition has been the known state for at least settle_seconds."""
        elapsed = self.seconds_in_expedition(now)
        return elapsed is not None and elapsed >= settle_seconds
