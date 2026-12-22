"""V340-10 · Check the fleet_scope file fingerprints for Bandit B324.

The script resolves a registry at import time
(`REGISTRY = _find_registry()`), so the test pins AGET_FLEET_STATE and does not depend on the host.

`usedforsecurity` needs Python 3.9 or later. Requirement: CAP-SEC-009 (AGET_SECURITY_SPEC, core).
"""
import ast
import hashlib
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
TARGET = ROOT / "scripts" / "fleet_scope.py"
WEAK = {"md5", "sha1"}


def unmarked_weak_hash_calls(source):
    bad = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        f = node.func
        if f.attr in WEAK and isinstance(f.value, ast.Name) and f.value.id == "hashlib":
            ok = any(k.arg == "usedforsecurity" and isinstance(k.value, ast.Constant) and k.value.value is False
                     for k in node.keywords)
            if not ok:
                bad.append(node.lineno)
    return bad


def test_detector_flags_an_unmarked_md5_call():
    """CAP-SEC-009-01 (V340-10, weak file hashes)"""
    assert unmarked_weak_hash_calls("import hashlib\nhashlib.md5(b'x')\n") == [2]
    assert unmarked_weak_hash_calls("import hashlib\nhashlib.md5(b'x', usedforsecurity=False)\n") == []


def test_template_fleet_scope_has_no_unmarked_weak_hash():
    """CAP-SEC-009-01 (V340-10, weak file hashes)"""
    assert unmarked_weak_hash_calls(TARGET.read_text()) == []


def test_md5_fingerprint_value_is_unchanged(tmp_path, monkeypatch):
    """CAP-SEC-009-02 (V340-10, weak file hashes)"""
    monkeypatch.setenv("AGET_FLEET_STATE", str(tmp_path / "FLEET_STATE.yaml"))
    spec = importlib.util.spec_from_file_location("fleet_scope_b324_tpl_test", str(TARGET))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    f = tmp_path / "a.txt"
    f.write_bytes(b"same bytes\n")
    g = tmp_path / "b.txt"
    g.write_bytes(b"other bytes\n")
    assert module.md5(f) == hashlib.md5(b"same bytes\n", usedforsecurity=False).hexdigest()
    assert module.md5(f) != module.md5(g)
