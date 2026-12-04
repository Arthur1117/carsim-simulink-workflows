import json
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import EXPORTS, IMPORTS, sha256
from deploy import SetupProblem, find_abs_base, official_setup, register_carsim
from workflow import matlab_parameters


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(__file__).resolve().parents[1] / ".state" / "test-scratch"
        scratch.mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_registration_preserves_existing_settings_and_reuses_installation(self):
        settings = self.root / "config.toml"
        settings.write_text('model = "keep-me"\n[mcp_servers.other]\ncommand = "unchanged"\n', encoding="utf-8")
        original = settings.read_bytes()
        config_file = self.root / "project.json"
        register_carsim(self.root, config_file)
        first = settings.read_bytes()
        updated = tomllib.loads(first.decode())
        self.assertEqual(updated["model"], "keep-me")
        self.assertEqual(updated["mcp_servers"]["other"]["command"], "unchanged")
        self.assertEqual(updated["mcp_servers"]["carsim2021"]["args"][-1], str(config_file))
        self.assertTrue((self.root / "skills/carsim-2021-simulink/SKILL.md").is_file())
        register_carsim(self.root, config_file)
        self.assertEqual(settings.read_bytes(), first)
        with self.assertRaises(SetupProblem):
            register_carsim(self.root, self.root / "another-project.json")
        self.assertEqual(settings.read_bytes(), first)
        self.assertEqual(next(self.root.glob("backups/*/*.toml")).read_bytes(), original)

    def test_abs_discovery_requires_matching_scenario_and_channels(self):
        model = self.root / "Results" / "Run" / "Run_all.par"
        model.parent.mkdir(parents=True)
        header = 'PARSFILE\n#FullDataName CarSim Run Control\x60Ext. ABS: Split Mu\x60Fixture\n'
        channels = [f"IMPORT {channel}" for channel in IMPORTS] + [f"EXPORT {channel}" for channel in EXPORTS]
        model.write_text(header + "\n".join(channels) + "\nEND\n", encoding="latin-1")
        bound = find_abs_base(self.root, None, {})
        self.assertEqual(bound, model)
        config = {"abs_base": str(bound.relative_to(self.root)), "abs_base_sha256": sha256(bound)}
        self.assertEqual(find_abs_base(self.root, None, config), model)
        model.write_text(header + "\n".join(channels) + "\n! modified\nEND\n", encoding="latin-1")
        with self.assertRaisesRegex(SetupProblem, "已变化"):
            find_abs_base(self.root, None, config)
        model.write_text(header + "\n".join(reversed(channels)) + "\nEND\n", encoding="latin-1")
        with self.assertRaises(SetupProblem):
            find_abs_base(self.root, None, {})

    def test_matlab_existing_session_normalizes_both_argument_formats(self):
        path = self.root / "config.toml"
        args = ["--matlab-session-mode", "auto", "--matlab-root=D:/MATLAB",
                "--matlab-display-mode", "desktop", "--extension-file", "tools.json"]
        path.write_text('[mcp_servers.matlab]\ncommand = "matlab-mcp-server"\nargs = '
                        + json.dumps(args), encoding="utf-8")
        parameters = matlab_parameters(path)
        self.assertEqual(parameters.args, ["--extension-file", "tools.json", "--matlab-session-mode=existing"])

    def test_official_install_runs_both_toolkit_configuration_steps(self):
        installer = self.root / "official-installer.exe"
        installer.touch()
        with patch("deploy.matlab_server", side_effect=[None, "matlab"]), \
             patch("deploy.has_other_agents", return_value=False), \
             patch("deploy.OFFICIAL_SKILLS", ()), patch("deploy.subprocess.run") as launch:
            self.assertEqual(official_setup(self.root, self.root, installer, self.root), "matlab")
        install, configure = [call.args[0] for call in launch.call_args_list]
        self.assertEqual(install[1:4], ["install", "--non-interactive", "--skip-configure"])
        self.assertEqual(configure[1:5], ["configure", "--non-interactive", "--scope", "user"])
        self.assertIn("matlab-agentic-toolkit", configure)
        self.assertIn("simulink-agentic-toolkit", configure)


if __name__ == "__main__":
    unittest.main()
