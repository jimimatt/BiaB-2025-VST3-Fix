"""Patch BB647821.dll / BB647822.dll (Band-in-a-Box 2025, build 1.1.4.0) to fix a
crash that occurs when loading a second VST3 plugin under a non-English UI language.

Root cause and full writeup: see README.md in this repo.

Usage:
    python patch_biab_vst3_crash.py "C:\\bb\\Data\\Libx64\\PP\\BB647821.dll"
    python patch_biab_vst3_crash.py "C:\\bb\\Data\\Libx64\\PP\\BB647822.dll"

Close Band-in-a-Box before running this -- the file must not be open/locked.
A backup ("<file>.bak") is written next to the target before any modification.
The script auto-detects which known build a file is by checking the original
bytes at each known patch offset; it refuses to touch anything that doesn't
match.
"""

import shutil
import sys
from pathlib import Path

EXPECTED_BYTES = bytes.fromhex("4863cf")  # movsxd rcx, edi
PATCHED_BYTES = bytes.fromhex("6a7f59")  # push 0x7f ; pop rcx

KNOWN_BUILDS = [
    {
        "name": "BB647821.dll (1.1.4.0, timestamp 0x67ab886a)",
        "offset": 0x22E1AC,
    },
    {
        "name": "BB647822.dll (1.1.4.0, timestamp 0x67ab87c6)",
        "offset": 0x22E19C,
    },
]


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 1

    target = Path(sys.argv[1])
    if not target.is_file():
        print(f"error: {target} not found")
        return 1

    data = bytearray(target.read_bytes())

    for build in KNOWN_BUILDS:
        off = build["offset"]
        current = bytes(data[off : off + len(EXPECTED_BYTES)])
        if current == PATCHED_BYTES:
            print(f"{target}: already patched as {build['name']}, nothing to do")
            return 0
        if current == EXPECTED_BYTES:
            backup = target.with_suffix(target.suffix + ".bak")
            if not backup.exists():
                shutil.copy2(target, backup)
                print(f"backup written: {backup}")
            else:
                print(f"backup already exists, leaving it as-is: {backup}")

            data[off : off + len(PATCHED_BYTES)] = PATCHED_BYTES
            target.write_bytes(data)
            print(f"patched {target} as {build['name']}")
            return 0

    print(
        f"error: {target} doesn't match any known build at its expected patch "
        "offset -- refusing to touch it. Known builds:\n" + "\n".join(f"  - {b['name']}" for b in KNOWN_BUILDS)
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
