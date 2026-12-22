"""Generate a build-local macOS config without changing shared game profiles."""

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import sys
import tomllib


PATH_FIELDS = (
    ("game", "exe"),
    ("game", "disc"),
    ("recompiler", "seeds"),
    ("recompiler", "out_dir"),
    ("runtime", "memcard_dir"),
)


def replace_value(text, section, key, value):
    lines = text.splitlines(keepends=True)
    current = ""
    matches = 0
    for index, line in enumerate(lines):
        table = re.fullmatch(r"\s*\[([^\[\]]+)\]\s*(?:#.*)?", line.rstrip())
        if table:
            current = table.group(1)
        elif line.lstrip().startswith("[["):
            current = ""
        if current == section and re.match(rf"^\s*{re.escape(key)}\s*=", line):
            lines[index] = f"{key} = {json.dumps(value, ensure_ascii=False)}\n"
            matches += 1
    if matches != 1:
        raise ValueError(f"Expected one [{section}] {key}, found {matches}")
    return "".join(lines)


def set_option(arguments, flag, value):
    if flag in arguments:
        index = arguments.index(flag) + 1
        if index == len(arguments):
            raise ValueError(f"Missing value for {flag}")
        arguments[index] = str(value)
    else:
        arguments.extend((flag, str(value)))


def render_config(source, output, framework, dispatch, compiler):
    source, output, framework = source.resolve(), output.resolve(), framework.resolve()
    text = source.read_text(encoding="utf-8")
    config = tomllib.loads(text)
    recompiler = framework / "recompiler/build/psxrecomp-game"
    if not recompiler.is_file() or not os.access(recompiler, os.X_OK):
        raise ValueError(f"Build the native recompiler first: {recompiler}")

    # Preserve title-owned compiler options, not the Windows-only vault command.
    original = shlex.split(config["runtime"]["overlay_autocompile_cmd"])
    if "&&" in original:
        original = original[:original.index("&&")]
    scripts = [i for i, arg in enumerate(original) if Path(arg).name == "compile_overlays.py"]
    if len(scripts) != 1:
        raise ValueError("Expected one compile_overlays.py command in the source profile")
    arguments = original[scripts[0] + 1:]
    for flag, value in (
        ("--captures", output.parent / "overlay_captures.json"),
        ("--game-toml", source),
        ("--recompiler", recompiler),
        ("--runtime-include", framework / "runtime/include"),
        ("--out-dir", output.parent / "cache"),
        ("--compiler", "gcc"),
        ("--gcc", compiler),
        ("--jobs", "2"),
    ):
        set_option(arguments, flag, value)

    # This is the same emitted marker the linked runtime uses to select its ABI.
    cps = "g_psx_cps_mode = 1;" in dispatch.read_text(encoding="utf-8")
    if "--cps" in arguments:
        arguments.remove("--cps")
    if cps:
        arguments.append("--cps")
    command = shlex.join(
        [sys.executable, str(framework / "tools/compile_overlays.py"), *arguments]
    )
    text = replace_value(text, "runtime", "overlay_autocompile_cmd", command)
    for section, key in PATH_FIELDS:
        path = Path(config[section][key])
        text = replace_value(text, section, key, str((source.parent / path).resolve()))
    tomllib.loads(text)
    return "# Generated macOS development config; edit the source game profile instead.\n" + text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--framework", required=True, type=Path)
    parser.add_argument("--dispatch", required=True, type=Path)
    parser.add_argument("--compiler", required=True)
    args = parser.parse_args()
    try:
        text = render_config(args.source, args.output, args.framework, args.dispatch, args.compiler)
        args.output.write_text(text, encoding="utf-8")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"macOS runtime config: {error}\n")


if __name__ == "__main__":
    main()
