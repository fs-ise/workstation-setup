#!/usr/bin/env python3
"""Check whether an OpenCode configuration directory lists a plugin package.

Usage: opencode_plugin_configured.py <config-dir> <package>

Reads opencode.json and opencode.jsonc (comments and trailing commas allowed)
and looks for the package under the OpenCode 2 "plugins" key or the OpenCode 1
"plugin" key. A plain or versioned specifier ("name", "name@1.2.0"), an object
entry ({"package": "name"}), and an OpenCode 1 ["name", {...}] entry all count.

Exit status: 0 if listed, 1 if not listed, 2 if a file cannot be parsed.
"""

import json
import sys
from pathlib import Path

CONFIG_FILES = ("opencode.json", "opencode.jsonc")
PLUGIN_KEYS = ("plugins", "plugin")


def strip_jsonc(text):
    """Remove comments and trailing commas that are outside JSON strings."""
    out = []
    i = 0
    in_string = False
    while i < len(text):
        char = text[i]
        if in_string:
            if char == "\\":
                out.append(text[i : i + 2])
                i += 2
                continue
            if char == '"':
                in_string = False
            out.append(char)
            i += 1
        elif char == '"':
            in_string = True
            out.append(char)
            i += 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = len(text) if end == -1 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            if end == -1:
                raise ValueError("unterminated block comment")
            i = end + 2
        else:
            if char in "]}":
                last = len(out) - 1
                while last >= 0 and out[last].isspace():
                    last -= 1
                if last >= 0 and out[last] == ",":
                    del out[last]
            out.append(char)
            i += 1
    return "".join(out)


def entry_package(entry):
    if isinstance(entry, list) and entry:
        entry = entry[0]
    if isinstance(entry, dict):
        entry = entry.get("package")
    return entry if isinstance(entry, str) else None


def is_listed(config, package):
    if not isinstance(config, dict):
        return False
    for key in PLUGIN_KEYS:
        entries = config.get(key)
        if not isinstance(entries, list):
            continue
        for entry in entries:
            spec = entry_package(entry)
            if spec is not None and (spec == package or spec.startswith(package + "@")):
                return True
    return False


def main(argv):
    if len(argv) != 3:
        print("usage: opencode_plugin_configured.py <config-dir> <package>", file=sys.stderr)
        return 2
    config_dir, package = Path(argv[1]), argv[2]
    for name in CONFIG_FILES:
        path = config_dir / name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8").lstrip("\ufeff")
            config = json.loads(strip_jsonc(text))
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"Cannot parse {path}: {error}", file=sys.stderr)
            return 2
        if is_listed(config, package):
            print(f"{package} is configured in {path}")
            return 0
    print(f"{package} is not configured in {config_dir}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
