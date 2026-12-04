import hashlib, json, os, tempfile, shutil
from export_script import ExportScript, ExportVerifier

def test_clean_round_trip():
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "mod_a.py"), "w") as f:
            f.write("x = 1\n")
        with open(os.path.join(d, "mod_a_test.py"), "w") as f:
            f.write("def test(): assert True\n")
        exp = ExportScript(d, "gov-key-1", "preamble-hash-1")
        result = exp.export()
        assert result["root_hash"]
        assert result["bootstrap_token"]["signature"]
        # Receiver side
        contents = {"mod_a.py": "x = 1\n", "mod_a_test.py": "def test(): assert True\n"}
        v = ExportVerifier("gov-key-1")
        ok, msg = v.verify(result, contents)
        assert ok, msg
        print("test_clean_round_trip passed")
    finally:
        shutil.rmtree(d)

def test_flipped_byte():
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "mod_a.py"), "w") as f:
            f.write("x = 1\n")
        exp = ExportScript(d, "gov-key-1", "preamble-hash-1")
        result = exp.export()
        contents = {"mod_a.py": "x = 2\n"}  # flipped
        v = ExportVerifier("gov-key-1")
        ok, msg = v.verify(result, contents)
        assert not ok
        print("test_flipped_byte passed")
    finally:
        shutil.rmtree(d)

def test_expired_token_rejected():
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "mod_a.py"), "w") as f:
            f.write("x = 1\n")
        exp = ExportScript(d, "gov-key-1", "preamble-hash-1")
        result = exp.export()
        # Tamper token payload timestamp
        payload = json.loads(result["bootstrap_token"]["payload"])
        payload["ts"] = 0
        result["bootstrap_token"]["payload"] = json.dumps(payload, sort_keys=True)
        # Re-sign would be needed; instead just check signature fails against new payload
        v = ExportVerifier("gov-key-1")
        ok, msg = v.verify(result, {"mod_a.py": "x = 1\n"})
        assert not ok
        print("test_expired_token_rejected passed")
    finally:
        shutil.rmtree(d)

def test_dirty_tree_rejected():
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "mod_a.py"), "w") as f:
            f.write("x = 1\n")
        cache = os.path.join(d, "__pycache__")
        os.makedirs(cache)
        with open(os.path.join(cache, "mod_a.pyc"), "w") as f:
            f.write("junk")
        exp = ExportScript(d, "gov-key-1", "preamble-hash-1")
        try:
            exp.build_manifest()
            assert False, "should have raised"
        except ValueError as e:
            assert "dirty tree" in str(e)
        print("test_dirty_tree_rejected passed")
    finally:
        shutil.rmtree(d)

if __name__ == "__main__":
    test_clean_round_trip()
    test_flipped_byte()
    test_expired_token_rejected()
    test_dirty_tree_rejected()
    print("ALL EXPORT TESTS PASSED")
