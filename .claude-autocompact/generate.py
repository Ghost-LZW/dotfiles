#!/usr/bin/env python3
"""Write this machine's Claude Code autoCompactWindow table, from its own gateways' /v1/models.

The table is written to ~/.local/state/claude-autocompact/windows.json on this machine only; nothing about the
models is kept in the repository. Sources come from this machine only: ~/.config/claude-autocompact/sources.json,
--source NAME=SPEC, or (neither given) the gateway in each Claude Code settings file here that names one. A SPEC is one of
  settings:PATH            ANTHROPIC_BASE_URL and ANTHROPIC_AUTH_TOKEN / ANTHROPIC_API_KEY from a Claude Code
                           settings file's "env" (the gateway this machine already uses)
  url:URL                  the gateway's base URL; the key comes from --key NAME=KEYSPEC (or "key" in sources.json)
  command:SHELL            a command that prints the /v1/models JSON (e.g. this script with --fetch, run on a
                           machine that can reach that gateway)
  file:PATH                a saved /v1/models JSON ("-" for standard input)
A KEYSPEC is env:VAR, keychain:SERVICE (macOS Keychain), op:op://vault/item/field (1Password) or settings:PATH.
sources.json: {"home": {"source": "settings:~/.config/claude/settings.json"},
               "company": {"source": "url:https://…", "key": "op:op://…"}}

Kept: entries whose max_input_tokens_source is "operator" or "documented", except Claude models (Claude Code
already knows their windows). Value: 90% of max_input_tokens rounded down to 10k (minimum over every gateway and
declaration); a value in ~/.config/claude-autocompact/measured.json ({"<model id>": <tokens>}) wins. Keys: the id without "[1m]", once bare and once with
"anthropic-compat/"; an id a gateway declares itself keeps its own value, the other form takes the lowest of the
forms declared. Keys are read at run time and never printed or written.
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "claude-autocompact")
TABLE = os.path.join(STATE_DIR, "windows.json")
PREFIX = "anthropic-compat/"
SOURCES_OK = ("operator", "documented")
MEASURED_FILE = os.path.expanduser("~/.config/claude-autocompact/measured.json")


def measured():
    try:
        with open(MEASURED_FILE) as f:
            return {k: int(v) for k, v in json.load(f).items()}
    except (OSError, ValueError, AttributeError):
        return {}


def default_sources():
    """settings:<file> for each Claude Code settings file here whose env names a gateway (one per URL)."""
    sys.path.insert(0, HERE)
    from merge import candidates
    seen, out = set(), {}
    for path in candidates():
        try:
            url = (settings_env(path).get("ANTHROPIC_BASE_URL") or "").rstrip("/")
        except Exception:
            continue
        if url and url not in seen:
            seen.add(url)
            out["gw%d" % len(out)] = "settings:" + path
    return out


def die(msg):
    print(f"generate: {msg}", file=sys.stderr)
    sys.exit(1)


def settings_env(path):
    with open(os.path.expanduser(path)) as f:
        return json.load(f).get("env") or {}


def read_key(spec):
    kind, _, arg = spec.partition(":")
    if kind == "env":
        val = os.environ.get(arg, "")
    elif kind == "keychain":
        val = subprocess.run(["security", "find-generic-password", "-s", arg, "-w"],
                             capture_output=True, text=True).stdout
    elif kind == "op":
        val = subprocess.run(["op", "read", arg], capture_output=True, text=True).stdout
    elif kind == "settings":
        env = settings_env(arg)
        val = env.get("ANTHROPIC_AUTH_TOKEN") or env.get("ANTHROPIC_API_KEY") or ""
    else:
        die(f"unknown key kind {kind!r}")
    val = val.strip()
    if not val:
        die(f"no key from {kind}")  # never echo the key or the argument's value
    return val


def fetch(url, key):
    out, after = [], None
    while True:
        q = f"{url.rstrip('/')}/v1/models?limit=1000" + (f"&after_id={after}" if after else "")
        req = urllib.request.Request(q, headers={"x-api-key": key, "authorization": f"Bearer {key}",
                                                 "anthropic-version": "2023-06-01"})
        with urllib.request.urlopen(req, timeout=60) as r:
            page = json.load(r)
        out += page.get("data") or []
        if not page.get("has_more") or not page.get("last_id"):
            return {"data": out}
        after = page["last_id"]


def load(name, spec, keyspec):
    kind, _, arg = spec.partition(":")
    if kind == "settings":
        env = settings_env(arg)
        url = env.get("ANTHROPIC_BASE_URL") or die(f"{name}: no ANTHROPIC_BASE_URL in that settings file")
        return fetch(url, read_key(keyspec or spec))
    if kind == "url":
        return fetch(arg, read_key(keyspec or die(f"{name}: url: needs a key spec")))
    if kind == "command":
        r = subprocess.run(arg, shell=True, capture_output=True, text=True)
        if r.returncode != 0:
            die(f"{name}: command exited {r.returncode}: {r.stderr.strip()[-300:]}")
        return json.loads(r.stdout)
    if kind == "file":
        return json.load(sys.stdin) if arg == "-" else json.load(open(os.path.expanduser(arg)))
    die(f"{name}: unknown source kind {kind!r}")


def bare(mid):
    mid = mid.replace("[1m]", "")
    return mid[len(PREFIX):] if mid.startswith(PREFIX) else mid


def build(models_by_source):
    MEASURED = measured()
    declared = {}  # exact id (no [1m]) -> lowest window
    for models in models_by_source.values():
        for m in models.get("data") or []:
            mid, n = (m.get("id") or "").replace("[1m]", ""), m.get("max_input_tokens")
            if not mid or m.get("max_input_tokens_source") not in SOURCES_OK or not isinstance(n, int) or n <= 0:
                continue
            if bare(mid).startswith("claude-"):
                continue
            value = MEASURED.get(bare(mid), n * 9 // 10 // 10000 * 10000)
            declared[mid] = min(value, declared.get(mid, value))
    table = {}
    for mid in declared:
        b = bare(mid)
        forms = [f for f in (b, PREFIX + b) if f in declared]
        for key in (b, PREFIX + b):
            table[key] = declared[key] if key in declared else min(declared[f] for f in forms)
    return dict(sorted(table.items()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", action="append", default=[], metavar="NAME=SPEC")
    ap.add_argument("--key", action="append", default=[], metavar="NAME=KEYSPEC")
    ap.add_argument("--config", default="~/.config/claude-autocompact/sources.json")
    ap.add_argument("--fetch", action="store_true", help="print the first source's /v1/models JSON and stop")
    ap.add_argument("--check", action="store_true", help="exit 1 if the table would change; write nothing")
    a = ap.parse_args()

    sources, keys = {}, dict(k.split("=", 1) for k in a.key)
    if not a.source and os.path.exists(os.path.expanduser(a.config)):
        for name, s in json.load(open(os.path.expanduser(a.config))).items():
            sources[name] = s["source"]
            if s.get("key"):
                keys.setdefault(name, s["key"])
    for s in a.source:
        name, _, spec = s.partition("=")
        sources[name] = spec
    if not sources:
        sources = default_sources()
    if not sources:
        die(f"no sources: no gateway in this machine's Claude Code settings; pass --source NAME=SPEC or write {a.config}")

    if a.fetch:
        name, spec = next(iter(sources.items()))
        json.dump(load(name, spec, keys.get(name)), sys.stdout)
        return

    got, failed = {}, []
    for name, spec in sources.items():
        try:
            got[name] = load(name, spec, keys.get(name))
        except (SystemExit, Exception) as e:  # one unreachable gateway must not cost the others
            failed.append(name)
            print(f"generate: {name}: not read ({type(e).__name__})", file=sys.stderr)
    old = {}
    if os.path.exists(TABLE):
        old = json.load(open(TABLE)).get("windows", {})
    if not got:
        die("no gateway could be read; the table is left as it was")
    windows = build(got)
    if failed:  # a failed read is unknown, not empty: keep what we had for the rest
        windows = dict(sorted({**old, **windows}.items()))
    for k in sorted(set(old) | set(windows)):
        if old.get(k) != windows.get(k):
            print(f"{k}: {old.get(k, '-')} -> {windows.get(k, '-')}")
    counts = ", ".join("%s (%d models)" % (n, len(m.get("data") or [])) for n, m in got.items())
    print("%d keys from %s" % (len(windows), counts))
    if a.check:
        sys.exit(0 if old == windows else 1)
    doc = {"_": "Generated on this machine by generate.py from its gateways; machine-local, never committed.",
           "sources": sorted(got), "windows": windows}
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(TABLE, "w") as f:
        json.dump(doc, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
