"""Ensure direct pins (including extras) match a complete wheel hash lock."""
import re
import sys
from pathlib import Path

# pip is bootstrapped to a checksum-verified version before calling this script.
from pip._vendor.packaging.requirements import Requirement
from pip._vendor.packaging.utils import canonicalize_name


def read_requirements(path: Path, hashed: bool) -> dict:
    result = {}
    for number, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if hashed:
            match = re.fullmatch(r"(.+?)\s+--hash=sha256:([0-9a-f]{64})", line)
            if not match:
                raise ValueError(f"{path}:{number}: expected one wheel SHA-256 hash")
            line = match.group(1)
        req = Requirement(line)
        specs = list(req.specifier)
        if (req.url or req.marker or len(specs) != 1 or
                specs[0].operator != "==" or "*" in specs[0].version):
            raise ValueError(f"{path}:{number}: expected an exact index package version")
        name = canonicalize_name(req.name)
        if name in result:
            raise ValueError(f"{path}:{number}: duplicate package {name}")
        result[name] = (specs[0].version, frozenset(map(canonicalize_name, req.extras)))
    if not result:
        raise ValueError(f"{path}: no requirements")
    return result


def main() -> None:
    manifest, lock = map(Path, sys.argv[1:])
    direct = read_requirements(manifest, hashed=False)
    resolved = read_requirements(lock, hashed=True)
    for name, pin in direct.items():
        if resolved.get(name) != pin:
            raise SystemExit(f"Lock is stale for {name}; regenerate and review it")
    print(f"Verified {len(direct)} direct pins in {len(resolved)} hashed wheel pins")


if __name__ == "__main__":
    main()
