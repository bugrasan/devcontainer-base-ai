"""Tests for cleanup-base-go.sh with stubbed gh and docker (stdlib only).

Run: python3 .github/scripts/test_cleanup_base_go.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parent / "cleanup-base-go.sh"
API = "users/bugrasan/packages/container/devcontainer-base-ai%2Fbase-go"
NOW = 1_800_000_000  # fixed clock for the script's NOW override
DAY = 86400

# gh stub: "api [--paginate] <path> [--jq .[]]" prints the versions fixture,
# or fails with HTTP 404; "api -X DELETE <path>" logs the path.
GH = """\
#!/bin/bash
if [ "$2" = "-X" ]; then echo "$4" >> "$STUB/deletes"; exit 0; fi
if [ -f "$STUB/404" ]; then echo "gh: Not Found (HTTP 404)" >&2; exit 1; fi
jq -c '.[]' "$STUB/versions.json"
"""
# docker stub: "buildx imagetools inspect [--raw] <ref>" prints the raw
# manifest fixture for the digest after "@", or fails if there is none.
DOCKER = """\
#!/bin/bash
ref="${@: -1}"
if [ "$ref" = "${ref%@*}" ]; then
  [ -f "$STUB/registry-has-latest" ] && exit 0
  [ -f "$STUB/registry-down" ] && { echo "connection refused" >&2; exit 1; }
  # GHCR's answer for a missing package (checked 2026-12-14).
  echo "ERROR: failed to authorize: failed to fetch anonymous token: unexpected status from GET request to https://ghcr.io/token: 403 Forbidden" >&2
  exit 1
fi
f="$STUB/manifests/${ref#*@}.json"
[ -f "$f" ] || { echo "not found: $ref" >&2; exit 1; }
cat "$f"
"""


def iso(ts):
    return subprocess.run(
        ["date", "-u", "-d", f"@{ts}", "+%Y-%m-%dT%H:%M:%SZ"],
        check=True, capture_output=True, text=True).stdout.strip()


def version(vid, digest, age_days, tags=()):
    return {"id": vid, "name": digest, "created_at": iso(NOW - age_days * DAY),
            "metadata": {"container": {"tags": list(tags)}}}


def index(*children):
    return {"manifests": [{"digest": c} for c in children]}


@unittest.skipUnless(shutil.which("jq"), "jq is required")
class CleanupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stub = Path(tmp.name)
        (self.stub / "manifests").mkdir()
        for name, body in (("gh", GH), ("docker", DOCKER)):
            path = self.stub / name
            path.write_text(body)
            path.chmod(0o755)

    def run_script(self, versions=None, manifests=None):
        if versions is not None:
            (self.stub / "versions.json").write_text(json.dumps(versions))
        for digest, body in (manifests or {}).items():
            (self.stub / "manifests" / f"{digest}.json").write_text(
                json.dumps(body))
        env = dict(os.environ, STUB=str(self.stub), NOW=str(NOW),
                   PATH=f"{self.stub}:{os.environ['PATH']}")
        return subprocess.run(["bash", str(SCRIPT)], env=env,
                              capture_output=True, text=True)

    def deletes(self):
        log = self.stub / "deletes"
        return log.read_text().split() if log.exists() else []

    def test_missing_package_is_a_no_op(self):
        (self.stub / "404").touch()
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.deletes(), [])

    def test_hidden_package_fails(self):
        # API says 404 but the registry still serves :latest.
        (self.stub / "404").touch()
        (self.stub / "registry-has-latest").touch()
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.deletes(), [])

    def test_registry_error_on_hidden_check_fails(self):
        # API says 404 and the registry check fails for another reason.
        (self.stub / "404").touch()
        (self.stub / "registry-down").touch()
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.deletes(), [])

    def test_expired_latest_deletes_package(self):
        result = self.run_script([version(1, "sha256:a", 7, ["latest"])])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.deletes(), [API])

    def test_expired_without_latest_tag_deletes_package(self):
        result = self.run_script([version(1, "sha256:a", 9),
                                  version(2, "sha256:b", 8)])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.deletes(), [API])

    def test_fresh_latest_prunes_unreferenced_versions_only(self):
        versions = [
            version(1, "sha256:idx", 1, ["latest"]),
            version(2, "sha256:amd", 1, ["latest-linux-amd64"]),
            version(3, "sha256:amd-img", 1),
            version(4, "sha256:amd-att", 1),
            version(5, "sha256:old-idx", 3),
            version(6, "sha256:old-img", 3),
        ]
        manifests = {
            "sha256:idx": index("sha256:amd"),
            "sha256:amd": index("sha256:amd-img", "sha256:amd-att"),
            "sha256:amd-img": {"layers": []},
            "sha256:amd-att": {"layers": []},
        }
        result = self.run_script(versions, manifests)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.deletes(),
                         [f"{API}/versions/5", f"{API}/versions/6"])

    def test_failed_lookup_deletes_nothing(self):
        versions = [version(1, "sha256:idx", 1, ["latest"]),
                    version(2, "sha256:old", 3)]
        # No manifest fixture for sha256:idx: the lookup fails.
        result = self.run_script(versions)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.deletes(), [])


if __name__ == "__main__":
    unittest.main()
