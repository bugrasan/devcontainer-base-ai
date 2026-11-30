import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "lsp_check", Path(__file__).with_name("lsp-check.py"))
lsp_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lsp_check)


class CopilotServersTest(unittest.TestCase):
    def test_plugin_server_resolves_marketplace_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            marketplace = Path(tmp)
            (marketplace / ".claude-plugin").mkdir()
            (marketplace / ".claude-plugin/marketplace.json").write_text(
                json.dumps({"plugins": [{"name": "bash-lsp",
                                         "source": "./custom/bash"}]}))
            root = marketplace / "custom/bash"
            (root / ".github/plugin").mkdir(parents=True)
            (root / ".github/plugin/plugin.json").write_text(json.dumps({
                "lspServers": {"bash": {"command": "bash-language-server",
                                        "args": ["start"]}}}))
            entries = [{"id": "bash", "fileExtensions": [".sh"],
                        "sourcePlugin": "bash-lsp"}]
            plugins = [{"name": "bash-lsp", "enabled": True,
                        "installedFrom": str(marketplace)}]
            with patch.object(lsp_check, "run_json", side_effect=[entries, plugins]):
                self.assertEqual(lsp_check.copilot_servers(None), [(
                    "bash", {"command": "bash-language-server",
                             "args": ["start"], "fileExtensions": [".sh"]})])

    def test_plugin_root_path_takes_precedence(self):
        self.assertEqual(
            lsp_check.copilot_plugin_root({"rootPath": "/plugin"}),
            Path("/plugin"))

    def test_unknown_marketplace_plugin_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            marketplace = Path(tmp)
            (marketplace / ".claude-plugin").mkdir()
            (marketplace / ".claude-plugin/marketplace.json").write_text(
                '{"plugins": []}')
            with self.assertRaisesRegex(ValueError, "cannot resolve Copilot plugin"):
                lsp_check.copilot_plugin_root(
                    {"name": "missing", "installedFrom": str(marketplace)})


if __name__ == "__main__":
    unittest.main()
