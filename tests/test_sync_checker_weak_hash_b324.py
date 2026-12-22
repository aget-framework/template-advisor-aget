"""V340-10 · Check the sync_checker file fingerprints for Bandit B324.

Two MD5 calls compare file bytes (a content fingerprint, not a security control). The fix must not
change which files are reported as diverged. The behaviour test lays out the directory the script
expects (`<x>/<tpl>/scripts/sync_checker.py` with a sibling `<x>/aget-cli-agent-template`).

`usedforsecurity` needs Python 3.9 or later. Requirement: CAP-SEC-009 (AGET_SECURITY_SPEC, core).
"""
import ast
import importlib.util
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
TARGET = ROOT / "scripts" / "sync_checker.py"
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


def test_sync_checker_has_no_unmarked_weak_hash():
    """CAP-SEC-009-01 (V340-10, weak file hashes)"""
    assert unmarked_weak_hash_calls(TARGET.read_text()) == []


def test_divergence_report_is_unchanged(tmp_path):
    """CAP-SEC-009-02 (V340-10, weak file hashes)"""
    tpl = tmp_path / "tpl"
    ref = tmp_path / "aget-cli-agent-template"
    (tpl / "scripts").mkdir(parents=True)
    shutil.copy(TARGET, tpl / "scripts" / "sync_checker.py")
    for base in (tpl, ref):
        (base / "patterns" / "session").mkdir(parents=True)
    (tpl / "patterns/session/wake.py").write_bytes(b"same\n")
    (ref / "patterns/session/wake.py").write_bytes(b"same\n")
    (tpl / "patterns/session/wind_down.py").write_bytes(b"local\n")
    (ref / "patterns/session/wind_down.py").write_bytes(b"reference\n")
    # sign_off.py is absent locally
    spec = importlib.util.spec_from_file_location("sync_checker_b324_test", str(tpl / "scripts" / "sync_checker.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    issues = module.check_fundamental_files()
    assert any("Diverged fundamental: patterns/session/wind_down.py" in i for i in issues)
    assert not any("wake.py" in i for i in issues)
    assert any("Missing fundamental: patterns/session/sign_off.py" in i for i in issues)
