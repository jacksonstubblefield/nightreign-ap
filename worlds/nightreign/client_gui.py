"""Kivy GUI for the Nightreign client: the Unlocks tab (tracker rows plus the Re-apply button)
and the Offerings tab (held Otherworld Offerings with Accept/Cancel buttons).

Only imported from NightreignContext.run_gui, so generation, tests and the CLI client never load
Kivy. kvui has to be imported before any kivy module - it sets Kivy's environment/config first.
"""
from __future__ import annotations

import asyncio
import functools
import logging
from typing import TYPE_CHECKING

from kvui import GameManager  # must come first - see the module docstring

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonText
from kivymd.uix.label import MDLabel
from kivymd.uix.scrollview import MDScrollView

from . import tracker
from .game_data import CURRENCY_BUNDLES

if TYPE_CHECKING:
    from .client import NightreignContext

# slot_data "goal" key (Options.py's Goal) -> Unlocks tab header text
GOAL_DISPLAY_NAMES = {
    "night_aspect": "Night Aspect",
    "all_bosses_all_characters": "All Bosses All Characters",
    "all_bosses": "All Bosses",
    "random_subset": "Random",
}

STATUS_COLORS = {
    tracker.LOCKED: (0.90, 0.30, 0.30, 1),
    tracker.AVAILABLE: (0.30, 0.80, 0.35, 1),
    tracker.DONE: (0.55, 0.55, 0.55, 1),
}


def status_label(text: str, status: str, **kwargs) -> MDLabel:
    return MDLabel(text=text, adaptive_height=True, theme_text_color="Custom",
                   text_color=STATUS_COLORS[status], **kwargs)


def scrolled(*sections) -> MDScrollView:
    body = MDBoxLayout(orientation="vertical", adaptive_height=True)
    for section in sections:
        body.add_widget(section)
    scroll = MDScrollView()
    scroll.add_widget(body)
    return scroll


def count_done(rows: list) -> int:
    return sum(1 for r in rows if r.status == tracker.DONE)


def button(text: str, on_release, disabled: bool = False) -> MDButton:
    return MDButton(MDButtonText(text=text), style="tonal", disabled=disabled,
                    pos_hint={"center_y": 0.5}, on_release=lambda *_args: on_release())


class ToggleLabel(ButtonBehavior, MDLabel):
    pass


class TrackerSection(MDBoxLayout):
    """A bold title over a list of colored rows. Rows with children (bosses in
    boss-with-character mode) render collapsed behind a +/- toggle."""

    def __init__(self, title: str, expanded: set, **kwargs):
        super().__init__(orientation="vertical", adaptive_height=True, spacing=dp(2),
                         padding=(dp(8), dp(8), dp(8), dp(8)), **kwargs)
        self.expanded = expanded  # shared with the manager so it survives rebuilds
        self.header = MDLabel(text=title, bold=True, adaptive_height=True)
        self.add_widget(self.header)
        self.rows = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(2))
        self.add_widget(self.rows)

    def set_rows(self, title: str, rows: list, empty_text: str) -> None:
        self.header.text = title
        self.rows.clear_widgets()
        if not rows:
            self.rows.add_widget(MDLabel(text=empty_text, adaptive_height=True))
            return
        for row in rows:
            if not row.children:
                self.rows.add_widget(status_label(row.name, row.status))
                continue
            self._add_collapsible(row)

    def _add_collapsible(self, row) -> None:
        children_box = MDBoxLayout(orientation="vertical", adaptive_height=True,
                                   padding=(dp(24), 0, 0, 0))
        for child in row.children:
            children_box.add_widget(status_label(child.name, child.status))
        toggle = ToggleLabel(adaptive_height=True, theme_text_color="Custom",
                             text_color=STATUS_COLORS[row.status])

        def render(*_args) -> None:
            is_open = row.name in self.expanded
            toggle.text = f"{'-' if is_open else '+'} {row.name}"
            index = self.rows.children.index(toggle)
            if is_open and children_box.parent is None:
                # Kivy's add_widget index counts from the end - this lands right below.
                self.rows.add_widget(children_box, index=index)
            elif not is_open and children_box.parent is not None:
                self.rows.remove_widget(children_box)

        def on_release(*_args) -> None:
            self.expanded.symmetric_difference_update({row.name})
            render()

        toggle.bind(on_release=on_release)
        self.rows.add_widget(toggle)
        render()


class OfferingsTab(MDBoxLayout):
    """Held Otherworld Offerings with accept buttons - see offerings.py. Every button goes
    through the same ctx methods as /offerings and /accept."""

    def __init__(self, ctx: NightreignContext, **kwargs):
        super().__init__(orientation="vertical", adaptive_height=True, spacing=dp(6),
                         padding=(dp(8), dp(8), dp(8), dp(8)), **kwargs)
        self.ctx = ctx
        self._last_state = ()  # never equal to a real state, so the first tick renders

    def label(self, text: str, **kwargs) -> MDLabel:
        return MDLabel(text=text, adaptive_height=True, pos_hint={"center_y": 0.5},
                       **kwargs)

    def row(self, *widgets) -> None:
        box = MDBoxLayout(orientation="horizontal", adaptive_height=True, spacing=dp(8))
        for widget in widgets:
            box.add_widget(widget)
        self.add_widget(box)

    def act(self, action) -> None:
        # Via "Client", the logger the GUI's visible Archipelago tab follows.
        logging.getLogger("Client").info(action())
        self._last_state = ()
        self.refresh()

    def refresh(self) -> None:
        ctx = self.ctx
        state = (tuple(ctx.offerings_held().items()), ctx.offering_status())
        if state == self._last_state:
            return
        self._last_state = state
        held, status = state
        self.clear_widgets()
        self.add_widget(self.label("Offerings from Beyond the Night", bold=True))
        self.add_widget(self.label(
            "Gifts from other worlds. They await your acceptance."
        ))
        if not held:
            self.add_widget(self.label(
                "This slot doesn't receive any items that can be held as offerings."
            ))
            return
        for name, (count, accepted) in held:
            text = name
            if name in CURRENCY_BUNDLES:
                text += f" ({CURRENCY_BUNDLES[name][1]:,} runes)"
            text += f": {count} held" + (f", {accepted} accepted" if accepted else "")
            full = accepted >= count
            self.row(
                self.label(text),
                button("Accept 1", functools.partial(self.act, functools.partial(
                    ctx.accept_offering, name, 1)), disabled=full),
                button("All", functools.partial(self.act, functools.partial(
                    ctx.accept_offering, name, None)), disabled=full),
            )
        if status:
            def cancel() -> str:
                ctx.offering_queue.clear()
                return "Cancelled every accepted offering that hadn't arrived yet."

            self.row(self.label(status, italic=True),
                     button("Cancel", lambda: self.act(cancel)))


class NightreignManager(GameManager):
    logging_pairs = [("Client", "Archipelago")]
    base_title = "Archipelago Nightreign Client"
    ctx: NightreignContext

    def build(self):
        container = super().build()
        self.expanded_bosses = set()  # every boss starts collapsed
        self.bosses_section = TrackerSection("Bosses", self.expanded_bosses)
        self.characters_section = TrackerSection("Characters", set())
        self.wins_section = TrackerSection("Win Count", set())
        self.goal_section = TrackerSection("Goal", set())
        columns = MDBoxLayout(orientation="horizontal")
        columns.add_widget(scrolled(self.bosses_section))
        columns.add_widget(scrolled(self.goal_section, self.characters_section,
                                    self.wins_section))

        async def reapply() -> None:
            logging.getLogger("Client").info(await self.ctx.reapply_unlocks())

        # Same backup as /unlock, for when something received isn't selectable in-game.
        actions = MDBoxLayout(orientation="horizontal", adaptive_height=True,
                              padding=(dp(8), dp(8), dp(8), 0), spacing=dp(8))
        actions.add_widget(button("Re-apply unlocks",
                                  lambda: asyncio.create_task(reapply())))
        actions.add_widget(MDLabel(
            text="Received something that isn't selectable? Press this in the Roundtable "
                 "Hold.", adaptive_height=True, pos_hint={"center_y": 0.5}))
        unlocks = MDBoxLayout(orientation="vertical")
        unlocks.add_widget(actions)
        unlocks.add_widget(columns)
        self.add_client_tab("Unlocks", unlocks)
        # Added once a slot with otherworld_offerings on connects - see refresh_offerings.
        self.offerings = None
        self.offerings_tab = None
        self._last_unlocks = ()  # never equal to a real state, so the first tick renders
        Clock.schedule_interval(self.refresh_unlocks, 1)
        return container

    def refresh_offerings(self) -> None:
        # slot_data only arrives on connect, after build(), so the tab can't be decided
        # up front - shown only while the connected slot has otherworld_offerings on.
        wanted = self.ctx.slot is not None and self.ctx.otherworld_offerings
        if wanted and self.offerings_tab is None:
            self.offerings = OfferingsTab(self.ctx)
            self.offerings_tab = self.add_client_tab("Offerings", scrolled(self.offerings))
        elif not wanted and self.offerings_tab is not None:
            self.remove_client_tab(self.offerings_tab)
            self.offerings = self.offerings_tab = None
        if self.offerings is not None:
            self.offerings.refresh()

    def refresh_unlocks(self, _dt) -> None:
        # Only rebuilt on change - received items, checked locations and slot_data all land
        # asynchronously, so polling once a second is simpler than hooking every path.
        self.refresh_offerings()
        state = None if self.ctx.slot is None else self.ctx.tracker_state()
        if state == self._last_unlocks:
            return
        self._last_unlocks = state
        if state is None:
            for section, title in ((self.goal_section, "Goal"),
                                   (self.bosses_section, "Bosses"),
                                   (self.characters_section, "Characters"),
                                   (self.wins_section, "Win Count")):
                section.set_rows(title, [], "Connect to a slot to see this.")
            return
        bosses, characters, wins = state["bosses"], state["characters"], state["wins"]
        goal_done, goal_total = state["goal_progress"]
        self.goal_section.set_rows(
            f"Goal: {GOAL_DISPLAY_NAMES.get(state['goal'], state['goal'])} "
            f"({goal_done}/{goal_total})", state["goal_rows"],
            "No goal list in this seed - the goal is checking every location.",
        )
        self.bosses_section.set_rows(
            f"Bosses ({count_done(bosses)}/{len(bosses)} cleared)", bosses,
            "No boss checks in this slot.",
        )
        received = sum(1 for r in characters if r.status == tracker.AVAILABLE)
        self.characters_section.set_rows(
            f"Characters ({received}/{len(characters)} unlocked)", characters,
            "Character access isn't gated for this slot.",
        )
        self.wins_section.set_rows(
            f"Win Count ({state['win_count']} wins)", wins,
            "Win count checks are off for this slot.",
        )


def build_manager(ctx: NightreignContext) -> NightreignManager:
    """The client's GameManager, with the Unlocks and Offerings tabs."""
    return NightreignManager(ctx)
