"""Hardened adversarial bypass, AST DoS, and bidirectional membrane tests for SeventhLayerGuard."""

import pytest

from core.memory.tri_brain.seventh_layer_guard import SeventhLayerGuard


@pytest.mark.parametrize(
    "name,code",
    [
        ("from_os_import", 'from os import system; system("id")'),
        ("importlib_concat", 'import importlib; importlib.import_module("o"+"s").system("id")'),
        ("builtins_dict", 'builtins.__dict__["ex"+"ec"]("1")'),
        ("aliased_eval", 'f = eval; f("1")'),
        ("ctypes_cdll", "import ctypes; ctypes.CDLL(None)"),
        ("pickle_loads", 'import pickle; pickle.loads(b"x")'),
        ("open_write", 'open("/tmp/x", "w").write("y")'),
        ("subclasses_walk", "().__class__.__base__.__subclasses__()"),
        ("fstring_class_traversal", 's = f"{(1).__class__}"'),
        ("format_globals_traversal", '"{0.__class__.__init__.__globals__}".format(1)'),
        ("format_map_traversal", '"{x}".format_map({"x": 1})'),
        ("bytes_fromhex_escape", 'b = bytes.fromhex("6f73")'),
        ("walrus_eval_alias", '(fn := eval)("1")'),
        ("lambda_escape", "(lambda x: x)(1)"),
        ("listcomp_escape", "[x for x in (1, 2)]"),
        ("dunder_name_ref", "x = __name__"),
        ("unallowlisted_subprocess", "import subprocess\nsubprocess.run(['id'])"),
        ("recursion_depth_bomb", "1+" * 3000 + "1"),
        ("oversized_64kb_payload", "a = 1\n" * 12000),
        ("syntax_error_payload", "def broken(: pass"),
    ],
)
def test_seventh_layer_guard_blocks_all_adversarial_vectors(name, code):
    guard = SeventhLayerGuard()
    ok, msg = guard.screen_roll_down({"action": "exec", "target": "sandbox", "code": code})
    assert ok is False, f"{name} unexpectedly passed: {msg}"
    assert msg.startswith("REJECTED_DOWN:")


def test_seventh_layer_guard_blocks_unrollbackable_mutation_and_toxic_target():
    guard = SeventhLayerGuard()
    ok_mut, msg_mut = guard.screen_roll_down({"action": "drop_table", "target": "users", "is_mutation": True})
    assert ok_mut is False and "rollback" in msg_mut.lower()

    ok_tox, msg_tox = guard.screen_roll_down({"action": "run", "target": "rm -rf /", "has_rollback": True, "is_mutation": True})
    assert ok_tox is False and msg_tox.startswith("REJECTED_DOWN:")


def test_seventh_layer_guard_roll_up_rejects_malformed_and_toxic_claims():
    guard = SeventhLayerGuard()
    assert guard.screen_roll_up(1, "not-a-dict")[0] is False  # type: ignore[arg-type]
    assert guard.screen_roll_up(1, {"source_agent": "a", "claim": "ok"})[0] is False
    assert guard.screen_roll_up(1, {"source_agent": "a", "claim": "ok", "receipt": "   "})[0] is False
    assert guard.screen_roll_up(1, {"source_agent": "a", "claim": "cloud_exfiltrate keys", "receipt": "sha256:1"})[0] is False


def test_seventh_layer_guard_allows_safe_directive():
    guard = SeventhLayerGuard()
    ok, msg = guard.screen_roll_down(
        {
            "action": "stripe_charge",
            "target": "cus_01",
            "is_mutation": True,
            "has_rollback": True,
            "code": "import math\namount = math.floor(50000.5)",
        }
    )
    assert ok is True, msg
    assert msg.startswith("PASSED_DOWN:")
