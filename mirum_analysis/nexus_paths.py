"""Resolve the two recording layouts to their physical files, without aliases.

A native Nexus run contains one flat session and an engrams/ directory. A
legacy run contains session-* directories. The logical name is only a lookup
key. All parsing, byte hashing and provenance use the original file path.
"""
from __future__ import annotations

from pathlib import Path
import re

PREFIXED = re.compile(
    r"(?P<name>[^/]+)_(?P<id>[0-9a-f]{64})_(?P<kind>[A-Za-z0-9_-]+)"
    r"_(?P<timestamp>[0-9]{8}T[0-9]{6}Z)(?P<extension>\.(?:jsonl|json|h5|hdf5|csv)(?:\.(?:gz|zst))?)"
)
ENGRAM = re.compile(r"(engram|pinned)_b([A-Za-z0-9_-]+)_s([0-9]{6,18})_t([0-9]{12,18})")


def logical(filename: str) -> str:
    match = PREFIXED.fullmatch(filename)
    return match['kind'] + match['extension'] if match else filename


def matches(directory: Path, names) -> list[Path]:
    """Find exact roles. Reject accidental mixtures of distinct organisms."""
    names = frozenset(names)
    if not directory.is_dir():
        return []
    files, identities = [], set()
    for file in directory.iterdir():
        m = PREFIXED.fullmatch(file.name)
        role = m['kind'] + m['extension'] if m else file.name
        if m and file.is_file():
            identities.add((m['name'], m['id']))
        if role in names and file.is_file():
            if m and file.is_symlink():
                raise ValueError(f"Linked Nexus record: {file.name}")
            files.append(file)
    if len(identities) > 1:
        raise ValueError(f"Multiple Germ identities in {directory}. Choose a single recording.")
    return sorted(files)


def one(directory: Path, name: str) -> Path:
    """Resolve one role, retaining legacy missing-file behavior."""
    files = matches(directory, [name])
    if len(files) > 1:
        raise ValueError(f"Ambiguous {name} in {directory}")
    return files[0] if files else directory / name


def streams(directory: Path, kind: str) -> list[Path]:
    return matches(directory, (kind + ".jsonl" + s for s in ("", ".gz", ".zst")))


def sessions(root: Path) -> list[Path]:
    children = sorted(d for d in root.glob("session-*") if d.is_dir())
    if one(root, "end.json").is_file():
        if children:
            raise ValueError("Root and child sessions coexist. Select one session.")
        return [root]
    return children


def closures(root: Path) -> list[Path]:
    return [p for session in sessions(root) if (p := one(session, "end.json")).is_file()]


def companion(source: Path, role: str) -> Path:
    """Resolve metadata adjacent to an explicitly selected tick journal.

    Standalone files may share a directory with other Germs; only consider
    metadata with the same prefix. An ambiguous match is never guessed.
    """
    m = PREFIXED.fullmatch(source.name)
    if m is None:
        return source.with_name(role)
    prefix = f"{m['name']}_{m['id']}_"
    found = [p for p in source.parent.iterdir()
             if p.name.startswith(prefix) and logical(p.name) == role and p.is_file()]
    if len(found) > 1 or any(p.is_symlink() for p in found):
        raise ValueError(f"Ambiguous or linked companion {role} for {source.name}")
    if found:
        return found[0]
    key, ext = role.rsplit(".", 1)
    return source.with_name(f"{prefix}{key}_{m['timestamp']}.{ext}")


def check_identity(name: str, germ: dict, boundary: dict | None = None):
    """Bind an advertised identity and, for Engrams, the boundary to metadata."""
    match = PREFIXED.fullmatch(name)
    if not match:
        return
    if (match['name'], match['id']) != (germ['assigned_name'], germ['germ_sha256']):
        raise ValueError("Germ name or digest disagrees with filename")
    if boundary is not None:
        part = ENGRAM.fullmatch(match['kind'])
        if not part or (part[2], int(part[3]), int(part[4])) != (
            boundary['branch_id'], boundary['sequence'], boundary['next_tick']
        ):
            raise ValueError("Engram branch, sequence or boundary disagrees with filename")
