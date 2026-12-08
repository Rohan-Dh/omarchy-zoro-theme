#!/usr/bin/env python3
"""Validate the distributable without importing desktop configuration."""
from pathlib import Path
import json
import re
import struct
import tomllib
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parent.parent
for name in ("serious", "enma", "santoryu", "king-of-hell", "nothing-happened", "wano-night"):
    file = root / "assets/artwork" / (name + ".png")
    header = file.read_bytes()[:26]
    assert header[:8] == b"\x89PNG\r\n\x1a\n", file
    width, height = struct.unpack(">II", header[16:24])
    assert min(width, height) >= 700, (file, width, height)
for file in (root / "assets/icons").glob("*.svg"): ET.parse(file)
palette = tomllib.loads((root / "config/colors.toml").read_text())
assert palette["mode"] == "dark"
assert all(re.fullmatch(r"#[0-9a-fA-F]{6}", value) for key, value in palette.items() if key != "mode")
for file in (root / "licenses").glob("*.json"): json.loads(file.read_text())
assert (root / "licenses/Colloid-LICENSE").is_file()
assert (root / "licenses/Lucide-LICENSE").is_file()
assert (root / "licenses/Folio-MIT.txt").is_file()
for directory in ("wano_archive", "patches", "config"):
    for file in (root / directory).rglob("*"):
        if file.is_file() and file.suffix in (".py", ".patch", ".toml"):
            assert not re.search(r"/home/[^/\s]+/", file.read_text()), file
print("Artwork, vectors, palette, attribution, and portable paths: OK")
