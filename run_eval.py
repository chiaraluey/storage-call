"""Ask a model for each Storage Call test, grade it, and save results/<model>/<test>.json.

  python run_eval.py --model qwen2.5:7b                                  # local Ollama
  OPENAI_API_KEY=... python run_eval.py --model M --base-url https://host/v1
"""
import argparse
import json
import os
import pathlib
import re
import time
import urllib.parse
import urllib.request

from storagecall import grade, prompt
from storagecall.suite import TESTS

OUT = pathlib.Path(__file__).resolve().parent / "results"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None     # never forward the API key to another origin


_open = urllib.request.build_opener(_NoRedirect).open


def is_local(base_url):
    return urllib.parse.urlparse(base_url).hostname in ("localhost", "127.0.0.1")


def ask(model, base_url, key, text, temperature):
    u = urllib.parse.urlparse(base_url)
    if u.scheme != "https" and not is_local(base_url):
        raise SystemExit("refusing to send an API key over plain http to a remote host")
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": text}],
                       "temperature": temperature, "max_tokens": 4096}).encode()
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions", body,
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    with _open(req, timeout=1800) as r:
        return json.load(r)["choices"][0]["message"]["content"] or ""


def parse(reply):
    reply = re.sub(r"<think>.*?</think>", "", reply, flags=re.S)
    m = re.findall(r"\{.*\}", reply, flags=re.S)
    if not m:
        raise ValueError("no JSON object in reply")
    s = m[-1]
    s = re.sub(r"(?<![:\w\\])//[^\n]*", "", s)      # JS-style comments
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)          # 1,444,919 -> 1444919
    s = re.sub(r",\s*([}\]])", r"\1", s)               # trailing commas
    return json.loads(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--base-url", default="http://localhost:11434/v1")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--tests", nargs="*")
    a = ap.parse_args()
    key = "ollama" if is_local(a.base_url) else os.environ.get("OPENAI_API_KEY", "")
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", a.model)
    for t in TESTS:
        if a.tests and t.id not in a.tests:
            continue
        path = OUT / safe / f"{t.id}.json"
        if path.exists():
            continue
        text = prompt.build(t)
        t0 = time.time()
        reply = ask(a.model, a.base_url, key, text, a.temperature)
        rec = {"model": a.model, "test": t.id, "prompt": text, "reply": reply, "seconds": round(time.time() - t0, 1)}
        try:
            rec["design"] = grade.normalize(t, parse(reply))
        except (ValueError, KeyError, TypeError) as e:
            rec["error"] = f"unparseable: {e}"
        rec["grade"] = grade.grade(t, rec.get("design"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rec, indent=1))
        g = rec["grade"]
        print(f"{a.model} {t.id}: {g['verdict']} capture={g['capture']} survival={g['survival']}", flush=True)


if __name__ == "__main__":
    main()
