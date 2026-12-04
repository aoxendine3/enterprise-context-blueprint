"""Standalone adversarial bypass and DoS regression suite for xoras-gate."""

import pytest

from xoras_gate import SecurityViolation, screen_payload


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
def test_blocks_all_20_adversarial_vectors(name, code):
    with pytest.raises(SecurityViolation):
        screen_payload(code)


def test_allows_safe_math_payload():
    res = screen_payload("import math\namount = math.floor(50000.5)\n")
    assert res.ok is True
    assert res.ast_nodes > 0
    assert len(res.sha256) == 64
