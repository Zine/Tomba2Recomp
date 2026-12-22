import importlib.util
from pathlib import Path
import shlex
import sys
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "macos_runtime_config", ROOT / "tools/macos_runtime_config.py"
)
config_tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(config_tool)


class MacOSConfigTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="macos config 'spaces' ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.framework = self.root / "framework"
        recompiler = self.framework / "recompiler/build/psxrecomp-game"
        recompiler.parent.mkdir(parents=True)
        recompiler.write_text("#!/bin/sh\nexit 0\n")
        recompiler.chmod(0o755)
        self.dispatch = self.root / "dispatch.c"
        self.dispatch.write_text("extern int g_psx_cps_mode; g_psx_cps_mode = 1;\n")

    def render(self, profile="game.toml"):
        source = self.root / profile
        original = (ROOT / profile).read_text(encoding="utf-8")
        source.write_text(original, encoding="utf-8")
        output = self.root / "external build" / f"{profile}.macos.toml"
        rendered = config_tool.render_config(
            source, output, self.framework, self.dispatch, "/usr/bin/clang"
        )
        self.assertEqual(source.read_text(encoding="utf-8"), original)
        return tomllib.loads(original), tomllib.loads(rendered), output

    def test_profiles_preserve_game_behavior_and_resolve_paths(self):
        for profile in ("game.toml", "game_ita.toml"):
            with self.subTest(profile=profile):
                original, rendered, output = self.render(profile)
                command = shlex.split(rendered["runtime"]["overlay_autocompile_cmd"])
                self.assertEqual(command[0], sys.executable)
                self.assertEqual(command[1], str(self.framework / "tools/compile_overlays.py"))
                for flag, expected in (
                    ("--captures", str(output.parent / "overlay_captures.json")),
                    ("--out-dir", str(output.parent / "cache")),
                    ("--game-toml", str(self.root / profile)),
                    ("--recompiler", str(self.framework / "recompiler/build/psxrecomp-game")),
                    ("--gcc", "/usr/bin/clang"),
                    ("--jobs", "2"),
                ):
                    self.assertEqual(command[command.index(flag) + 1], expected)
                old_command = shlex.split(original["runtime"]["overlay_autocompile_cmd"])
                self.assertEqual(
                    command[command.index("--force-interior") + 1],
                    old_command[old_command.index("--force-interior") + 1],
                )
                self.assertIn("--cps", command)
                self.assertNotIn("&&", command)
                for section, key in config_tool.PATH_FIELDS:
                    self.assertEqual(
                        rendered[section][key], str((self.root / original[section][key]).resolve())
                    )
                    rendered[section][key] = original[section][key]
                rendered["runtime"]["overlay_autocompile_cmd"] = original["runtime"]["overlay_autocompile_cmd"]
                self.assertEqual(rendered, original)

    def test_non_cps_game_does_not_enable_cps_overlays(self):
        self.dispatch.write_text("int psx_game_is_function_entry(unsigned addr);\n")
        _, rendered, _ = self.render()
        self.assertNotIn("--cps", shlex.split(rendered["runtime"]["overlay_autocompile_cmd"]))

    def test_missing_recompiler_fails_explicitly(self):
        (self.framework / "recompiler/build/psxrecomp-game").unlink()
        with self.assertRaisesRegex(ValueError, "Build the native recompiler first"):
            self.render()

    def test_missing_dispatch_fails_explicitly(self):
        self.dispatch.unlink()
        with self.assertRaises(FileNotFoundError):
            self.render()

    def test_missing_key_is_not_silently_ignored(self):
        with self.assertRaisesRegex(ValueError, "Expected one"):
            config_tool.replace_value("[runtime]\noverlay_cache = true\n", "runtime", "missing", "value")


if __name__ == "__main__":
    unittest.main()
