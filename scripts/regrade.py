"""Re-parse and re-grade every saved model reply (after a grader or parser change)."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from run_eval import OUT, parse  # noqa: E402
from storagecall import grade  # noqa: E402
from storagecall.suite import BY_ID  # noqa: E402

for path in sorted(OUT.glob("*/*.json")):
    if path.parent == OUT:
        continue
    rec = json.loads(path.read_text())
    t = BY_ID[rec["test"]]
    rec.pop("design", None), rec.pop("error", None)
    try:
        rec["design"] = grade.normalize(t, parse(rec["reply"]))
    except (ValueError, KeyError, TypeError) as e:
        rec["error"] = f"unparseable: {e}"
    rec["grade"] = grade.grade(t, rec.get("design"))
    path.write_text(json.dumps(rec, indent=1))
    print(rec["model"], t.id, rec["grade"]["verdict"], flush=True)
