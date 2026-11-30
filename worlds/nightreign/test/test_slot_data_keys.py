"""Keeps the slot_data keys client.py reads in agreement with what fill_slot_data() sends.

A mismatch here fails silently in play: client.py reads every key with a default, so a renamed
or misspelled key just falls back to that default regardless of the player's YAML. This has
shipped twice already ("bosses_with_characters" vs "check_granularity", "randomize_weapons" vs
"receive_weapons").

The client side is read by parsing client.py's source with ast rather than importing it, since
client.py pulls in pymem/kivy. Recognised reads:
  - <anything>.slot_data.get("key", ...) / slot_data.get("key", ...)
  - <anything>.slot_data["key"] / slot_data["key"]
  - slot_data.get(name) where name is a loop/comprehension variable over a module-level
    *SLOT_DATA_KEYS constant (e.g. CURRENCY_SLOT_DATA_KEYS) - that constant's keys count as reads.
Any other non-literal key fails the test, so a new kind of dynamic read can't slip past unchecked.
"""

import ast
import os
import unittest
from typing import Dict, List, Set, Tuple

from test.bases import WorldTestBase

CLIENT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "client.py")

# Keys fill_slot_data() may send without client.py reading them (e.g. for a tracker). Every entry
# needs a reason - an unread key is otherwise most likely the sending half of a rename mismatch.
SENT_BUT_NOT_READ_BY_CLIENT: Set[str] = set()


def _is_slot_data(node: ast.AST) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr == "slot_data") or (
        isinstance(node, ast.Name) and node.id == "slot_data"
    )


def _const_str(node: ast.AST):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _key_constants(tree: ast.Module) -> Dict[str, Set[str]]:
    """Module-level NAME = {...}/(...)/[...] constants whose name ends in SLOT_DATA_KEYS."""
    constants: Dict[str, Set[str]] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            targets, value = stmt.targets, stmt.value
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            targets, value = [stmt.target], stmt.value
        else:
            continue
        for target in targets:
            if not (isinstance(target, ast.Name) and target.id.endswith("SLOT_DATA_KEYS")):
                continue
            elements = value.keys if isinstance(value, ast.Dict) else getattr(value, "elts", None)
            if elements is None:
                raise AssertionError(f"{target.id} must be a literal dict/tuple/list/set of keys")
            keys = [_const_str(e) for e in elements]
            if None in keys:
                raise AssertionError(f"{target.id} must contain only string literal keys")
            constants[target.id] = set(keys)
    return constants


def _loop_bindings(tree: ast.AST, constants: Dict[str, Set[str]]) -> Dict[str, Set[str]]:
    """Loop/comprehension variable name -> keys of the *SLOT_DATA_KEYS constant it iterates.

    Only the first (or only) target name is bound to the keys, matching iteration over the
    constant itself, .keys() or .items()."""
    bindings: Dict[str, Set[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            source = node.iter
            if isinstance(source, ast.Call) and isinstance(source.func, ast.Attribute) \
                    and source.func.attr in ("keys", "items"):
                source = source.func.value
            if not (isinstance(source, ast.Name) and source.id in constants):
                continue
            target = node.target
            if isinstance(target, ast.Tuple) and target.elts:
                target = target.elts[0]
            if isinstance(target, ast.Name):
                bindings.setdefault(target.id, set()).update(constants[source.id])
    return bindings


def slot_data_reads(source: str) -> Tuple[Set[str], List[str]]:
    """Returns (keys read from slot_data, descriptions of reads whose key couldn't be resolved)."""
    tree = ast.parse(source)
    bindings = _loop_bindings(tree, _key_constants(tree))
    keys: Set[str] = set()
    unresolved: List[str] = []

    def record(key_node: ast.AST, lineno: int) -> None:
        key = _const_str(key_node)
        if key is not None:
            keys.add(key)
        elif isinstance(key_node, ast.Name) and key_node.id in bindings:
            keys.update(bindings[key_node.id])
        else:
            unresolved.append(f"line {lineno}: {ast.unparse(key_node)}")

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "get" and _is_slot_data(node.func.value):
            if node.args:
                record(node.args[0], node.lineno)
        elif isinstance(node, ast.Subscript) and _is_slot_data(node.value) \
                and isinstance(node.ctx, ast.Load):
            record(node.slice, node.lineno)
    return keys, unresolved


class TestSlotDataReadParser(unittest.TestCase):
    """Negative controls - the agreement test is only as good as the parser feeding it."""

    def test_finds_literal_get_and_subscript_reads(self) -> None:
        keys, unresolved = slot_data_reads(
            "x = self.slot_data.get('a', 1)\n"
            "y = ctx.slot_data['b']\n"
            "z = slot_data.get('c')\n"
            "w = other.get('not_slot_data')\n"
        )
        self.assertEqual(keys, {"a", "b", "c"})
        self.assertEqual(unresolved, [])

    def test_resolves_keys_constant_loops(self) -> None:
        keys, unresolved = slot_data_reads(
            "CURRENCY_SLOT_DATA_KEYS = {'receive_x': 'X', 'receive_y': 'Y'}\n"
            "s = {n for k, n in CURRENCY_SLOT_DATA_KEYS.items() if self.slot_data.get(k)}\n"
        )
        self.assertEqual(keys, {"receive_x", "receive_y"})
        self.assertEqual(unresolved, [])

    def test_flags_unresolvable_dynamic_reads(self) -> None:
        _, unresolved = slot_data_reads("for k in some_list:\n    self.slot_data.get(k)\n")
        self.assertEqual(len(unresolved), 1)

    def test_finds_the_real_clients_reads(self) -> None:
        with open(CLIENT_PATH, encoding="utf-8") as f:
            keys, _ = slot_data_reads(f.read())
        # The two keys that have shipped mismatched before, plus a dynamic (currency) read.
        for key in ("check_style", "receive_weapons", "receive_talismans", "receive_runes"):
            self.assertIn(key, keys)


class TestSlotDataKeyAgreement(WorldTestBase):
    game = "Elden Ring Nightreign"

    def setUp(self) -> None:
        super().setUp()
        with open(CLIENT_PATH, encoding="utf-8") as f:
            self.read_keys, self.unresolved = slot_data_reads(f.read())
        self.sent_keys = set(self.multiworld.worlds[self.player].fill_slot_data())

    def test_every_client_read_is_resolvable(self) -> None:
        self.assertEqual(
            self.unresolved, [],
            "client.py reads slot_data with a key this test can't resolve - use a string literal "
            "or loop over a module-level *SLOT_DATA_KEYS constant",
        )

    def test_every_key_client_reads_is_sent(self) -> None:
        missing = self.read_keys - self.sent_keys
        self.assertEqual(
            missing, set(),
            f"client.py reads slot_data keys fill_slot_data() never sends: {sorted(missing)}",
        )

    def test_every_key_sent_is_read_by_client(self) -> None:
        unread = self.sent_keys - self.read_keys - SENT_BUT_NOT_READ_BY_CLIENT
        self.assertEqual(
            unread, set(),
            f"fill_slot_data() sends keys client.py never reads: {sorted(unread)} - fix the "
            "mismatch, or add the key to SENT_BUT_NOT_READ_BY_CLIENT with a reason",
        )


if __name__ == "__main__":
    unittest.main()
