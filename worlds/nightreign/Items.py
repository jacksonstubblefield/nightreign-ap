from typing import NamedTuple

from BaseClasses import Item, ItemClassification

from .game_data import (ACCESS_CHARACTERS, ACCESS_NIGHTLORDS, CURRENCY_BUNDLES, EVERDARK_NIGHTLORDS,
                        METAPROGRESSION_ITEMS, NIGHTLORDS, STATUS_TRAPS, boss_access_item,
                        character_access_item)


class NightreignItem(Item):
    """Base Nightreign item class, used to set the game name for all items in this world.

    Args:
        Item (_type_): _description_
    """
    game: str = "Elden Ring Nightreign"


class ItemData(NamedTuple):
    """Item data for Nightreign items, used to store the item code and classification.

    Args:
        NamedTuple (_type_): _description_
    """
    code: int
    classification: ItemClassification = ItemClassification.filler


BASE_ID = 3939000

# One progression "Access" item per Nightlord tracking whether it's been earned (see
# ACCESS_NIGHTLORDS). BASE_ID+0..7 were retired flavor-only "Trophy" items; Access items start
# at BASE_ID+8.. to avoid colliding with any old seed still holding a Trophy item id.
item_table = {
    boss_access_item(name): ItemData(BASE_ID + len(NIGHTLORDS) + i, ItemClassification.progression)
    for i, name in enumerate(ACCESS_NIGHTLORDS)
} | {
    # Client-side, receiving this resolves to a real dropped weapon (see client.py's
    # _roll_weapon_drop) only when randomize_weapons is on for this slot - with it off, this
    # item is never placed in the pool at all (see __init__.py's get_filler_item_name).
    "Randomized Weapon": ItemData(BASE_ID + len(NIGHTLORDS) + len(ACCESS_NIGHTLORDS)),
    # Same shape as "Randomized Weapon" above, gated by the randomize_talismans option instead.
    "Randomized Talisman": ItemData(BASE_ID + len(NIGHTLORDS) + len(ACCESS_NIGHTLORDS) + 1),
} | {
    # One progression "Character Access" item per playable character (see ACCESS_CHARACTERS) -
    # same shape as the Nightlord Access items above, distinctly named so the two never collide.
    # Appended after everything above (ids continue sequentially) to avoid disturbing any existing
    # seed's item ids.
    character_access_item(name): ItemData(
        BASE_ID + len(NIGHTLORDS) + len(ACCESS_NIGHTLORDS) + 2 + i, ItemClassification.progression
    )
    for i, name in enumerate(ACCESS_CHARACTERS)
} | {
    # One progression "Everdark X Access" item per EVERDARK_NIGHTLORDS - Everdark Sovereigns are
    # treated as entirely separate bosses from their base Nightlord (own checks, own access item),
    # not a variant unlocked by the base Nightlord's own Access item. Appended after everything
    # above (ids continue sequentially) to avoid disturbing any existing seed's item ids.
    boss_access_item(name, everdark=True): ItemData(
        BASE_ID + len(NIGHTLORDS) + len(ACCESS_NIGHTLORDS) + 2 + len(ACCESS_CHARACTERS) + i,
        ItemClassification.progression,
    )
    for i, name in enumerate(EVERDARK_NIGHTLORDS)
} | {
    # Currency filler (see game_data.CURRENCY_BUNDLES), gated per currency by its receive_*
    # option (see __init__.py's get_filler_item_name) and granted client-side via a direct
    # game-function call rather than a ground drop (see client.py's _deliver_pending_currency).
    # Appended after everything above (ids continue sequentially) to avoid disturbing any existing
    # seed's item ids.
    name: ItemData(
        BASE_ID + len(NIGHTLORDS) + len(ACCESS_NIGHTLORDS) + 2 + len(ACCESS_CHARACTERS)
        + len(EVERDARK_NIGHTLORDS) + i
    )
    for i, name in enumerate(CURRENCY_BUNDLES)
} | {
    # Status-effect traps (see game_data.STATUS_TRAPS), mixed into filler by trap_percentage (see
    # __init__.py's get_filler_item_name) and applied client-side via the game's own SpEffect call
    # (see client.py's _deliver_pending_traps). Appended after everything above (ids continue
    # sequentially) to avoid disturbing any existing seed's item ids.
    name: ItemData(
        BASE_ID + len(NIGHTLORDS) + len(ACCESS_NIGHTLORDS) + 2 + len(ACCESS_CHARACTERS)
        + len(EVERDARK_NIGHTLORDS) + len(CURRENCY_BUNDLES) + i,
        ItemClassification.trap,
    )
    for i, name in enumerate(STATUS_TRAPS)
} | {
    # Metaprogression (see game_data.METAPROGRESSION_ITEMS): each copy received raises the level/
    # max flask floor the client holds the player to during an Expedition (see client.py's
    # _apply_metaprogression_floors). Useful, not progression - no location's logic expects them.
    # Appended after everything above (ids continue sequentially) to avoid disturbing any existing
    # seed's item ids.
    name: ItemData(
        BASE_ID + len(NIGHTLORDS) + len(ACCESS_NIGHTLORDS) + 2 + len(ACCESS_CHARACTERS)
        + len(EVERDARK_NIGHTLORDS) + len(CURRENCY_BUNDLES) + len(STATUS_TRAPS) + i,
        ItemClassification.useful,
    )
    for i, name in enumerate(METAPROGRESSION_ITEMS)
}

# get_filler_item_name() must only ever choose from FILLER_ITEM_NAMES, not item_table's full key
# set - otherwise AP's pool-repair logic could hand out a progression Access item as "random
# filler". No item is unconditionally filler anymore, so this starts empty.
FILLER_ITEM_NAMES: list[str] = []

item_name_to_id = {name: data.code for name, data in item_table.items()}
lookup_id_to_name = {data.code: name for name, data in item_table.items()}
