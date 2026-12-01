"""AOBs and offsets for the client's lazily resolved write paths and WorldChrMan chains.

Pure constants and helpers with no pymem/AP imports. Generation never uses these; the domain data
it needs is in game_data.py. The GameMan/GameDataMan reads resolved at connect, and the EventFlag
and all-bosses patches, keep their AOBs in memory_reader.py.

All values were live-tested against game build 1.03.3.0 and are likely to move on a game patch.
"""

try:
    from .game_data import CURRENCIES
except ImportError:  # loaded by memory_reader.py run as a script
    from game_data import CURRENCIES  # type: ignore[no-redef]

# --- Item drop (filler weapons/talismans) ---
# Python port of the "Sly - ItemDrop" Cheat Engine script; see memory_writer.py's
# NightreignItemDropWriter.

# Pointer slot, but the `mov reg,[rip+disp32]` starts MAPITEMMAN_AOB_OFFSET bytes past the match
# (the CT table's registerBaseAddr() resolver) rather than at it.
MAPITEMMAN_AOB = "48 8B C8 E8 ?? ?? ?? ?? 0F 28 00 66 0F 7F 44 24 50"
MAPITEMMAN_AOB_OFFSET = 0x11

# The scan lands near the drop function, not on it.
ITEMDROP_CALL_AOB = "41 0F B6 E9 41 0F B6 F8 48 8B DA 48 8B F1 33 C0 48 89 44 24 30"
ITEMDROP_CALL_FUNC_OFFSET = -0x27  # drop-function entry = match_addr + this

# Used as-is; the trampoline reads the TLS index stored as data at match + 0xD.
TLS_SLOT_FETCHER_ITEMDROP_AOB = "8D 41 0F 03 C2 83 E0 F0 41 89 00 8B 0D"

# Weapon-tier lookup helper. "Aboba" is the CT script's own name for it, kept so it stays
# traceable to that source.
ABOBA_AOB = ("45 33 C0 33 D2 E8 ?? ?? ?? ?? 45 8B DF 48 85 C0 0F 84 ?? ?? ?? ?? "
             "48 8B 80 80 00 00 00 48 8B 90 80 00 00 00")
ABOBA_FUNC_OFFSET = -0x7A

# Module-relative address the faked TLS slot points at, so a CreateRemoteThread thread looks like a
# game thread to the drop function (see memory_writer.py's module docstring).
TLS_FAKE_CONTEXT_RVA = 0x3C1F918

# --- Currency grants (Murk / Runes / Sovereign Sigil filler) ---
# From the CT table's "Give Murk" / "Give Runes [Expedition]" / "Give Sovereign Sigil" scripts:
# fn(PlayerGameData*, amount), the same 2-argument shape as the EventFlag trampoline. Each AOB lands
# on the function entry. Resolved independently, so one breaking doesn't disable the others.
MURK_GRANT_AOB = "44 8B 81 D0 00 00 00 4C 8B D1 B9 FF C9 9A 3B 41 8D 04 10 3B C1 0F 4F C1"
SOVEREIGN_SIGIL_GRANT_AOB = "44 8B 41 5C 4C 8B D1 B9 FF C9 9A 3B 41 8D 04 10 3B C1 0F 4F C1"
RUNES_GRANT_AOB = "48 89 5C 24 08 57 48 83 EC 20 8B 79 6C 48 8B D9"

# PlayerGameData-relative counters each grant function reads first. The client reads them before
# and after a grant for logging only, never as a success/retry signal.
MURK_COUNTER_OFFSET = 0xD0
SOVEREIGN_SIGIL_COUNTER_OFFSET = 0x5C
RUNES_COUNTER_OFFSET = 0x6C
CURRENCY_COUNTER_OFFSETS = dict(zip(
    CURRENCIES, (MURK_COUNTER_OFFSET, RUNES_COUNTER_OFFSET, SOVEREIGN_SIGIL_COUNTER_OFFSET)))

# The grant functions clamp the total at 999,999,999 themselves (`B9 FF C9 9A 3B`); this keeps one
# batched request inside a signed 32-bit int.
CURRENCY_GRANT_MAX = 999_999_999

# --- Metaprogression (Progressive Level / Progressive Flask) ---
# The CT table's "Set Max lvl" script: fn(PlayerGameData*, level). It writes PLAYER_LEVEL_OFFSET and
# then calls on into the game, which is why the client calls it instead of writing the level.
SET_LEVEL_AOB = "40 53 48 83 EC 40 89 51 68 44 8B C2 48 8D 54 24 20"
PLAYER_LEVEL_OFFSET = 0x68
# Max flask charges: a plain byte with no setter. Current charges are elsewhere and never touched.
MAX_FLASK_OFFSET = 0xFF

# --- WorldChrMan chains ---
# Pointer slot like GAMEMAN_AOB, but the object it points at moves between scenes, so every read
# re-walks the chain.
WORLDCHRMAN_AOB = "48 8B 05 ?? ?? ?? ?? 0F 28 F1 48 85 C0"
PLAYER_INS_OFFSET = 0x174E8  # [WorldChrMan]+this = the local player's PlayerIns

# [[[WorldChrMan+0x174E8]+0x1B8]+0x80]+0x98: the local player's "Current Animation" int.
WORLDCHRMAN_ANIM_OFFSETS = (PLAYER_INS_OFFSET, 0x1B8, 0x80)
WORLDCHRMAN_ANIM_FINAL_OFFSET = 0x98

# [[[WorldChrMan+0x174E8]+0x1B8]+0x00]+0x140: the local player's HP (int32), +0x144 max HP.
# Writing 0 plays out exactly like a fatal hit, which is DeathLink's receive path.
PLAYER_HP_OFFSETS = (PLAYER_INS_OFFSET, 0x1B8, 0x00)
PLAYER_HP_FINAL_OFFSET = 0x140
PLAYER_MAX_HP_FINAL_OFFSET = 0x144

# Animation bands seen live: ~2,000,000s grounded, ~20,000s hub/cutscene, ~60,000s flying,
# 8-9 digits attacks. Flying read 61020-69410; the range is rounded out because sampling can't
# have covered every flying sub-animation. Item drops wait until the player isn't flying.
FLYING_ANIMATION_RANGE = range(60000, 70000)


def is_flying_animation(current_animation: int) -> bool:
    return current_animation in FLYING_ANIMATION_RANGE


# The first animation after HP hits 0 shows within ~0.5s what the game decided. A death with no
# save coming goes 170xx -> 180xx and then respawns (or ends the run in a boss fight). A saved down
# (solo revive, Wending Grace) goes 173xx and comes back at 50% HP. 18xxx alone is NOT a death
# signal: 18300 showed up on saved downs too. Co-op teammate revives haven't been recorded.
DYING_ANIMATION_RANGE = range(17000, 17100)
DOWNED_ANIMATION_RANGE = range(17300, 17400)


def is_dying_animation(current_animation: int) -> bool:
    """True if `current_animation` is the start of a death with no save coming."""
    return current_animation in DYING_ANIMATION_RANGE


# --- Status-effect traps ---
# The game's apply-SpEffect function, called as fn(PlayerIns, sp_effect_id, 1); a port of the
# CE table's "Call SpEffect" script, which takes this match minus SPEFFECT_CALL_BACKOFF.
SPEFFECT_CALL_AOB = (
    "C6 44 24 58 01 44 0F B6 CB C6 44 24 50 00 4C 8B C6 C6 44 24 48 00 8B D7 C6 44 24 40 00 "
    "48 8B CE C6 44 24 38 00 C6 44 24 30 00 48 89 44 24 28 48 8D 84 24"
)
SPEFFECT_CALL_BACKOFF = 0x68
