import json
import os
import shutil
import tempfile

from export_script import ExportScript, ExportVerifier


def test_clean_round_trip():
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "mod_a.py"), "w", encoding="utf-8") as f:
            f.write("x = 1\n")
        with open(os.path.join(d, "mod_a_test.py"), "w", encoding="utf-8") as f:
            f.write("def test(): assert True\n")
        result = ExportScript(d, "gov-key-1", "preamble-hash-1").export(commit="a" * 40)
        assert result["root_hash"] == result["merkle_root"]
        assert result["bootstrap_token"]["signature"]
        contents = {
            "mod_a.py": "x = 1\n",
            "mod_a_test.py": "def test(): assert True\n",
        }
        ok, msg = ExportVerifier("gov-key-1").verify(result, contents)
        assert ok, msg
    finally:
        shutil.rmtree(d)


def test_flipped_byte():
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "mod_a.py"), "w", encoding="utf-8") as f:
            f.write("x = 1\n")
        result = ExportScript(d, "gov-key-1", "preamble-hash-1").export()
        ok, msg = ExportVerifier("gov-key-1").verify(result, {"mod_a.py": "x = 2\n"})
        assert not ok and "hash mismatch" in msg
    finally:
        shutil.rmtree(d)


def test_token_tamper_rejected():
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "mod_a.py"), "w", encoding="utf-8") as f:
            f.write("x = 1\n")
        result = ExportScript(d, "gov-key-1", "preamble-hash-1").export()
        token_payload = json.loads(result["bootstrap_token"]["payload"])
        token_payload["issued_at"] = "1970-01-01T00:00:00Z"
        result["bootstrap_token"]["payload"] = json.dumps(
            token_payload, sort_keys=True, separators=(",", ":")
        )
        ok, msg = ExportVerifier("gov-key-1").verify(result, {"mod_a.py": "x = 1\n"})
        assert not ok
    finally:
        shutil.rmtree(d)


def test_dirty_tree_rejected():
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "mod_a.py"), "w", encoding="utf-8") as f:
            f.write("x = 1\n")
        os.makedirs(os.path.join(d, "__pycache__"))
        with open(os.path.join(d, "__pycache__", "mod_a.pyc"), "w") as f:
            f.write("junk")
        try:
            ExportScript(d, "gov-key-1", "preamble-hash-1").build_manifest()
            raise AssertionError("should have raised")
        except ValueError as exc:
            assert "dirty tree" in str(exc)
    finally:
        shutil.rmtree(d)


def test_merkle_root_is_order_independent_and_path_bound():
    first = tempfile.mkdtemp()
    second = tempfile.mkdtemp()
    try:
        for name, content in [("a.py", "a = 1\n"), ("b.py", "b = 2\n")]:
            with open(os.path.join(first, name), "w", encoding="utf-8") as f:
                f.write(content)
        for name, content in [("b.py", "b = 2\n"), ("a.py", "a = 1\n")]:
            with open(os.path.join(second, name), "w", encoding="utf-8") as f:
                f.write(content)
        root_a = ExportScript(first).export()["merkle_root"]
        root_b = ExportScript(second).export()["merkle_root"]
        assert root_a == root_b

        os.rename(os.path.join(second, "b.py"), os.path.join(second, "renamed.py"))
        root_renamed = ExportScript(second).export()["merkle_root"]
        assert root_renamed != root_b
    finally:
        shutil.rmtree(first)
        shutil.rmtree(second)


def test_digest_only_token_is_explicit():
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "mod_a.py"), "w", encoding="utf-8") as f:
            f.write("x = 1\n")
        result = ExportScript(d, "", "preamble-hash-1").export()
        assert result["bootstrap_token"]["signature"] is None
        assert result["bootstrap_token"]["verification"] == "digest-only"
        ok, msg = ExportVerifier().verify(result, {"mod_a.py": "x = 1\n"})
        assert ok and "authenticity requires GitHub attestation" in msg
    finally:
        shutil.rmtree(d)


if __name__ == "__main__":
    tests = [
        test_clean_round_trip,
        test_flipped_byte,
        test_token_tamper_rejected,
        test_dirty_tree_rejected,
        test_merkle_root_is_order_independent_and_path_bound,
        test_digest_only_token_is_explicit,
    ]
    for test in tests:
        test()
        print(f"{test.__name__} passed")
    print(f"ALL {len(tests)} EXPORT TESTS PASSED")
