#!/usr/bin/env python3
"""Merge this machine's windows.json into Claude Code settings files as modelSettings.<model id>.autoCompactWindow.

chezmoi runs this through .chezmoiscripts/run_after_claude-autocompact.sh.tmpl, after generate.py. Without chezmoi:
  python3 merge.py [--table PATH] [SETTINGS_FILE ...]
The table defaults to ~/.local/state/claude-autocompact/windows.json, written by generate.py on this machine.
The files default to every Claude Code settings file found under $HOME (candidates() below).
Only autoCompactWindow under modelSettings changes; other keys, indent, mode and symlinks stay. A value set lower
by hand is kept; one set above the table is lowered; one this script wrote itself (recorded in
~/.local/state/claude-autocompact/written.json) follows the table both ways. Values are capped at the file's own
env.CLAUDE_CODE_AUTO_COMPACT_WINDOW. A file that fails is skipped; the exit status is always 0. Python 3.7+.
"""
import glob
import json
import os
import sys
import tempfile
import urllib.request

STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                     "claude-autocompact", "written.json")


def candidates():
    """Claude Code settings files under $HOME. Keep in step with the glob list in the chezmoi script."""
    home = os.path.expanduser("~")
    files = [os.path.join(home, p) for p in (
        ".claude/settings.json", ".config/claude/settings.json", ".config/claude/setting.json",
        ".claude-ag-settings.json", ".claude-config/settings.json", ".config/astergate/claude/settings.json")]
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        files.append(os.path.join(os.path.expanduser(os.environ["CLAUDE_CONFIG_DIR"]), "settings.json"))
    for pattern in (".config/agent-profiles/*.json", ".config/claude-ag/*.json", ".persona/profiles/*/settings.json"):
        files += sorted(glob.glob(os.path.join(home, pattern)))
    return files


def as_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def indent_of(text):
    """The indent the file already uses (Claude Code writes 2 spaces), so only the changed lines differ."""
    for line in text.splitlines()[1:]:
        body = line.lstrip(" \t")
        if body and body != line:
            lead = line[: len(line) - len(body)]
            return len(lead) if lead.strip(" ") == "" else lead
    return 2


def merge(path, table, written):
    """Set the table's windows in one file; written: {key: value} this script wrote there before.
    Returns (number of keys set, the new written map)."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    data = json.loads(text)
    ms = data.get("modelSettings", {}) if isinstance(data, dict) else None
    if not isinstance(ms, dict):
        return 0, written
    env = data.get("env")
    cap = as_int(env.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW")) if isinstance(env, dict) else None
    written, changed = dict(written), 0
    for key, value in table.items():
        want = min(value, cap) if cap else value  # this file's env wins anyway; do not claim more
        entry = ms.get(key, {})
        if not isinstance(entry, dict):
            continue
        have = entry.get("autoCompactWindow")
        if have is not None and have != want:
            have_n = as_int(have)
            if have_n is None:
                continue  # not a number: leave it alone
            if have_n < want and written.get(key) != have_n:
                continue  # set lower by someone else (not this script): keep it
        if have != want:
            entry["autoCompactWindow"] = want
            ms[key] = entry
            changed += 1
        written[key] = want
    if not changed:
        return 0, written
    data["modelSettings"] = ms
    out = json.dumps(data, indent=indent_of(text), ensure_ascii=False) + ("\n" if text.endswith("\n") else "")
    mode = os.stat(path).st_mode & 0o7777
    fd, tmp = tempfile.mkstemp(prefix=".autocompact-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(out)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise
    return changed, written


def load_table(src):
    if src.startswith(("https://", "http://")):
        with urllib.request.urlopen(src, timeout=30) as r:
            return json.load(r)["windows"]
    with open(src) as f:
        return json.load(f)["windows"]


def run(table, files):
    try:
        with open(STATE) as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}
    seen = set()
    for path in files:
        real = os.path.realpath(path)  # write the real file: a symlink stays a link
        if real in seen or not os.path.isfile(real):
            continue
        seen.add(real)
        try:
            n, state[real] = merge(real, table, state.get(real, {}))
            if n:
                print("claude autocompact: %s: %d window(s) set" % (path, n))
        except Exception as e:
            print("claude autocompact: %s: skipped (%s)" % (path, type(e).__name__), file=sys.stderr)
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE, "w") as f:
            json.dump(state, f, indent=2, sort_keys=True)
    except OSError:
        pass


def main():
    # The chezmoi script defines EMBEDDED_TABLE and EMBEDDED_FILES before this file's text.
    table, files = globals().get("EMBEDDED_TABLE"), globals().get("EMBEDDED_FILES")
    if table is None:
        args = sys.argv[1:]
        src = None
        if args[:1] == ["--table"] and len(args) > 1:
            src, args = args[1], args[2:]
        if src is None:
            src = os.path.join(os.path.dirname(STATE), "windows.json")
        try:
            table = load_table(src)
        except Exception as e:
            print("claude autocompact: cannot read the table (%s)" % type(e).__name__, file=sys.stderr)
            return
        files = args or None
    run(table, files if files else candidates())


if __name__ == "__main__":
    main()
