"""Run the test_*.py files for the languages named on the command line (default: all)."""
import importlib, sys, traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
langs = sys.argv[1:] or ["c", "cpp", "rust", "go", "bash", "python"]
failed = 0
for lang in langs:
    mod = importlib.import_module(f"test_{lang}")
    for name in sorted(n for n in dir(mod) if n.startswith("test_")):
        try:
            getattr(mod, name)()
            print(f"ok   {lang}: {name[5:].replace('_', ' ')}", flush=True)
        except Exception:
            failed += 1
            print(f"FAIL {lang}: {name[5:].replace('_', ' ')}\n{traceback.format_exc()}", flush=True)
sys.exit(1 if failed else 0)
