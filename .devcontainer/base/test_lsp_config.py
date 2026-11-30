import getpass
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


INSTALL = Path(__file__).parent / "features/lsp-config/install.sh"


@unittest.skipUnless(shutil.which("jq"), "jq is required")
class CopilotConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        copilot = self.bin / "copilot"
        copilot.write_text('#!/bin/sh\nmkdir -p "$HOME/.copilot"\n')
        copilot.chmod(0o755)
        self.marketplace = self.root / "marketplace"
        self.env = dict(os.environ, HOME=str(self.home),
                        PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
                        _REMOTE_USER=getpass.getuser(),
                        _REMOTE_USER_HOME=str(self.home),
                        BASE_AI_LSP_DIR=str(self.marketplace),
                        CLAUDELSPPLUGINS="false", CLAUDELSPBIAS="false",
                        COPILOTLSPPLUGINS="true")

    def install(self):
        subprocess.run(["bash", str(INSTALL.resolve())], env=self.env,
                       check=True, capture_output=True, text=True)

    def test_user_config_matches_all_copilot_manifests(self):
        self.install()
        config = json.loads((self.home / ".copilot/lsp-config.json").read_text())
        manifests = list(self.marketplace.glob(
            "plugins/*/.github/plugin/plugin.json"))
        servers = {}
        for manifest in manifests:
            servers.update(json.loads(manifest.read_text())["lspServers"])
        self.assertEqual(len(servers), 10)
        self.assertEqual(config["lspServers"], servers)

    def test_existing_settings_and_symlink_are_preserved(self):
        (self.home / ".copilot").mkdir()
        target = self.home / "custom.json"
        target.write_text(json.dumps({
            "other": 1,
            "lspServers": {"bash": {"disabled": True},
                           "custom": {"command": "custom"}}}))
        config = self.home / ".copilot/lsp-config.json"
        config.symlink_to(target)
        self.install()
        contents = json.loads(target.read_text())
        self.assertTrue(config.is_symlink())
        self.assertEqual(contents["other"], 1)
        self.assertEqual(contents["lspServers"]["bash"], {"disabled": True})
        self.assertEqual(contents["lspServers"]["custom"], {"command": "custom"})
        self.assertIn("pyright", contents["lspServers"])

    def test_disabled_copilot_option_does_not_create_config(self):
        self.env["COPILOTLSPPLUGINS"] = "false"
        self.install()
        self.assertFalse((self.home / ".copilot/lsp-config.json").exists())


if __name__ == "__main__":
    unittest.main()
