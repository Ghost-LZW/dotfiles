"""Offline regression tests. Run with python3 -B .claude-autocompact/test_artifacts.py."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import merge


ROOT = Path(__file__).resolve().parents[1]
CHEZMOI = shutil.which("chezmoi")
KEY = "CLAUDE_CODE_DISABLE_ARTIFACT"
DEFAULT = {"enableArtifact": False, "env": {KEY: "1"}}


def put(path, content, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    path.chmod(mode)
    return path


def snapshot(path):
    return path.read_bytes(), path.stat().st_mode & 0o777, path.stat().st_ino


class Artifacts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.default = self.home / ".claude/settings.json"
        self.profiles = self.home / ".config/agent-profiles"
        env = patch.dict(os.environ, {"HOME": str(self.home), "PATH": os.defpath,
                                     "CLAUDE_CONFIG_DIR": str(self.home / "custom")}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def render(self, hook, system):
        template = ROOT / (".chezmoiscripts/run_after_claude-%s.sh.tmpl" % hook)
        data = json.dumps({"chezmoi": {"os": system}})
        script = subprocess.check_output([CHEZMOI, "--source", str(ROOT), "--override-data", data,
                                          "execute-template"], input=template.read_bytes())
        subprocess.run(["sh", "-n"], input=script, check=True)
        return script

    def run_hook(self, script):
        return subprocess.run(["sh"], input=script, capture_output=True, check=True).stderr.splitlines()

    def test_fresh(self):
        # Hide machine-wide installs, keeping real PATH and home checks inside the fixture.
        os.environ["PATH"] = str(self.home / "tools")
        isfile = os.path.isfile
        with patch.object(os.path, "isfile", lambda p: str(p).startswith(str(self.home) + "/") and isfile(p)):
            merge.disable_artifacts()
            self.assertEqual(list(self.home.iterdir()), [])
            for location in ("tools/claude", ".local/bin/claude"):
                binary = put(self.home / location, b"", 0o700)
                merge.disable_artifacts()
                self.assertEqual(json.loads(self.default.read_bytes()), DEFAULT)
                self.assertEqual(snapshot(self.default)[1], 0o600)
                self.assertEqual(self.default.parent.stat().st_mode & 0o777, 0o700)
                binary.unlink()
                self.default.unlink()
                self.default.parent.rmdir()

    def test_render_and_merge(self):
        files = [put(Path(path), b'{}') for path, profile in merge.paths() if not profile]
        self.assertEqual(len(files), 7)
        put(self.default, b'{\r\n    "enableArtifact": true,\r\n    "other": [7]\r\n}\r\n', 0o644)
        target = put(self.home / "target", b'{\n\t"enableArtifact": 0,\n\t"env": {"KEEP":"yes",'
                     b'"CLAUDE_CODE_DISABLE_ARTIFACT":1}\n}')
        link = self.profiles / "link.json"
        link.parent.mkdir(parents=True)
        link.symlink_to(target)
        files.extend([target, put(self.home / ".config/claude-ag/one.json", b'{"permissions":{}}'),
                      put(self.home / ".persona/profiles/one/settings.json", b'{"env":{"CLAUDE_TEST":"x"}}')])
        untouched = [put(self.profiles / name, b'{"enableArtifact":true}') for name in
                     ("one.bak", "one.bak2.json", "generated.json", "one.expired.json")]
        untouched.extend([put(self.profiles / "other.json", b'{"env":{"OTHER":"x"}}'),
                          put(self.profiles / "array.json", b'[]'), put(self.profiles / "bad.json", b'{')])
        before = [snapshot(p) for p in untouched]
        for system in ("darwin", "linux"):
            script = self.render("artifacts", system)
            errors = self.run_hook(script)
            self.assertEqual(len(errors), 1, errors)
            self.assertIn(b"bad.json", errors[0])
            self.assertTrue(link.is_symlink())
            self.assertEqual([snapshot(p) for p in untouched], before)
            for p in files:
                data = json.loads(p.read_bytes())
                self.assertIs(data["enableArtifact"], False)
                self.assertEqual(data["env"][KEY], "1")
                self.assertEqual(snapshot(p)[1], 0o644 if p == self.default else 0o600)
            self.assertEqual(json.loads(self.default.read_bytes()), dict(DEFAULT, other=[7]))
            self.assertIn(b'\r\n    "env"', self.default.read_bytes())
            self.assertTrue(self.default.read_bytes().endswith(b"}\r\n"))
            self.assertIn(b'\n\t\t"KEEP": "yes"', target.read_bytes())
            self.assertTrue(target.read_bytes().endswith(b"}"))
            after = [snapshot(p) for p in files]
            self.assertEqual(self.run_hook(script), errors)
            self.assertEqual([snapshot(p) for p in files], after)

    def test_independent_hooks(self):
        for system in ("darwin", "linux"):
            artifacts = self.render("artifacts", system)
            compact = self.render("autocompact", system)
            other = put(self.profiles / "other.json", b'{"other":true}')
            profile = put(self.profiles / "active.json", b'{"enabledPlugins":{}}')
            put(self.home / ".local/state/claude-autocompact/windows.json", b'{"windows":{"test":100}}')
            self.assertIn(b"table not refreshed", b"\n".join(self.run_hook(compact)))
            self.assertEqual(self.run_hook(artifacts), [])
            self.assertFalse(self.default.exists())
            self.assertEqual(json.loads(profile.read_bytes()), dict(DEFAULT, enabledPlugins={},
                             modelSettings={"test": {"autoCompactWindow": 100}}))
            self.assertEqual(other.read_bytes(), b'{"other":true}')
            # A failed Artifacts command must still let the next hook run.
            put(profile, b'{"enabledPlugins":{}}')
            self.assertIn(b"update failed", b"\n".join(self.run_hook(artifacts.replace(b"python3 - ", b"false "))))
            self.run_hook(compact)
            self.assertIn("modelSettings", json.loads(profile.read_bytes()))


if __name__ == "__main__":
    unittest.main()
