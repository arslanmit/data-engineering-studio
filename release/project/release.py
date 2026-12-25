"""Release the tables of a warehouse window by window, and go back to the previous release.

Three commands do the work, each in a process of its own: prepare() closes a window and packages its tables, publish()
lets readers see them, and restore() returns to the release before. The folder of the store holds:

    staging/                files that nobody may use yet
    artifacts/<digest>/     the tables of one build and manifest.json, never changed after they were packaged
    approved/<digest>.json  the ledger: the manifest that the tests have approved, apart from the artifact
    served/current.json     the pointer: which release the readers see, and which one was there before
"""

import json
import os
from collections import Counter
from hashlib import sha256
from pathlib import Path

WINDOW_CHECKS = ("source_note", "last_load")
ARTIFACT_CHECKS = ("approved_digest", "own_manifest")
SWITCHES = ("pointer", "copy")
RESTORES = ("kept_artifact", "repeat_build")
TABLES = ("dim_player", "dim_date", "fct_award", "quarantine", "team_points")
MANIFEST, POINTER = "manifest.json", "current.json"
FIELDS = {"release", "window", "digest", "previous", "withdrew"}  # what the pointer says, apart from its seal


class Refused(Exception):
    """The release must not go on. The text is for people, and the names are for programs.

    The names are exactly the numbers of the loads that are missing or have changed, or the names of the changed files.
    The ledger and the pointer are named "ledger" and "pointer".
    """

    def __init__(self, text, names=()):
        super().__init__(text)
        self.names = sorted(names)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def digest(body):
    return sha256(body).hexdigest()


# Files

def write(path, body):
    with open(path, "wb") as file:
        file.write(body)
        file.flush()
        os.fsync(file.fileno())


def sync(folder):
    """Make new names in a folder last. The contents of a file and its name are saved apart from each other."""
    handle = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


def remove(path):
    if path.is_dir() and not path.is_symlink():
        for inner in sorted(path.iterdir()):
            remove(inner)
        path.rmdir()
    else:
        path.unlink()


def is_plain(path):
    return path.is_file() and not path.is_symlink()


def holds(path, body):
    return is_plain(path) and path.read_bytes() == body


def replace(store, path, body):
    """Write a file beside its place and rename it. Readers find the old file or the new one, never a part."""
    staged = store / "staging" / path.name
    write(staged, body)
    if path.is_dir() and not path.is_symlink():
        remove(path)  # No file can take the place of a folder.
    os.replace(staged, path)
    sync(path.parent)


def open_store(folder):
    """Create the folders on first use. Remove what a killed process left in staging, where only one process works."""
    store = Path(folder)
    for name in ("staging", "artifacts", "approved", "served"):
        if not (store / name).is_dir():
            (store / name).mkdir()
            sync(store)
    for path in sorted((store / "staging").iterdir()):
        remove(path)
    return store


def read_json(path):
    """Return None for a file that is not there. A damaged file is something else, so refuse to work with it."""
    try:
        return json.loads(path.read_bytes())
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (IsADirectoryError, ValueError, RecursionError):
        raise Refused(f"The file {path.name} in {path.parent.name[:12]} cannot be read.", [path.name]) from None


def sealed(pointer):
    """Add the digest of all other fields. It reveals damage and an edit by hand, but it is no signature."""
    return {**pointer, "seal": digest(canonical(pointer))}


def read_pointer(store):
    """Return None for an empty store. A damaged pointer must not look like one, or the next release would be the first.

    Only a pointer that is not there means an empty store. JSON null and a link that leads nowhere are damage.
    """
    path = store / "served" / POINTER
    if not (path.exists() or path.is_symlink()):
        return None
    try:
        pointer = read_json(path) if is_plain(path) else None
    except Refused:
        pointer = None
    if (not isinstance(pointer, dict) or not pointer.keys() >= FIELDS
            or pointer != sealed({name: value for name, value in pointer.items() if name != "seal"})):
        raise Refused(f"The pointer {POINTER} has changed.", ["pointer"])
    return pointer


def read_ledger(store, name):
    """Return the approved manifest. The name of the artifact is its digest, so an edited ledger does not fit."""
    path = store / "approved" / f"{name}.json"
    if not (path.exists() or path.is_symlink()):
        return None
    if not is_plain(path) or digest(path.read_bytes()) != name:
        raise Refused(f"The ledger of the artifact {name[:12]} has changed.", ["ledger"])
    return read_json(path)


# Window

def close_window(note, arrived, check):
    """Compare the loads that have arrived with the note of the source. A load that never came leaves no other trace."""
    window, pages = note["window"], {page["load"]: digest(page["body"].encode()) for page in arrived}
    if check == "last_load":
        if note["loads"][-1]["load"] not in pages:
            raise Refused(f"Window {window} is still open.", [note["loads"][-1]["load"]])
        return
    missing = [load["load"] for load in note["loads"] if load["load"] not in pages]
    changed = [load["load"] for load in note["loads"] if pages.get(load["load"], load["sha256"]) != load["sha256"]]
    if missing or changed:
        raise Refused(f"Window {window} is incomplete. Missing loads: {', '.join(map(str, missing)) or 'none'}. "
                      f"Changed loads: {', '.join(map(str, changed)) or 'none'}.", missing + changed)


# Artifact

def test(tables):
    """Ask the questions that need only the tables. The warehouse has asked many more after each of its builds."""
    awards, keys = tables["fct_award"], {row["player_key"] for row in tables["dim_player"]}
    totals = [sum(row[name] for row in tables["team_points"]) for name in ("awards", "points")]
    return [problem for problem, found in {
        "an event counts twice": max(Counter(row["event_id"] for row in awards).values(), default=0) > 1,
        "an award has no player": any(row["player_key"] not in keys for row in awards),
        "the totals do not add up": totals != [len(awards), sum(row["points"] for row in awards)],
    }.items() if found]


def describe(window, files):
    return {"window": window, "files": {
        name: {"sha256": digest(body), "rows": len(body.splitlines())} for name, body in files.items()}}


def package(store, window, tables):
    """Write the tables and their manifest once. The same rows always get the same name, whatever their order was."""
    files = {f"{name}.jsonl": b"".join(sorted(canonical(row) + b"\n" for row in tables[name])) for name in TABLES}
    manifest = describe(window, files)
    files[MANIFEST] = canonical(manifest)
    name = digest(files[MANIFEST])
    folder = store / "artifacts" / name
    if folder.is_dir() and not folder.is_symlink():
        # The artifact exists. Readers may be using it, so repair damaged files one by one and leave the others alone.
        for path in sorted(folder.iterdir()):
            if path.name not in files:
                remove(path)
        for file, body in files.items():
            if not holds(folder / file, body):
                replace(store, folder / file, body)
        return name, manifest
    staged = store / "staging" / name
    staged.mkdir()
    for file, body in files.items():
        write(staged / file, body)
    sync(staged)
    if folder.exists() or folder.is_symlink():
        remove(folder)  # It is a file or a link, and readers may have used it until now.
    os.replace(staged, folder)
    sync(folder.parent)
    return name, manifest


def approve(store, name, manifest, tables):
    """Note in the ledger what the tests have seen."""
    if problems := test(tables):
        raise Refused(f"The tests of window {manifest['window']} failed: {', '.join(problems)}.")
    ledger = store / "approved" / f"{name}.json"
    if not holds(ledger, canonical(manifest)):
        replace(store, ledger, canonical(manifest))


def check_artifact(store, name, check):
    """Read every byte again. Return the manifest and the files only if they are what the check accepts."""
    folder = store / "artifacts" / name
    paths = sorted(folder.iterdir()) if folder.is_dir() and not folder.is_symlink() else []
    files = {path.name: path.read_bytes() for path in paths if is_plain(path)}
    strange = {path.name for path in paths} - files.keys()  # Folders and links do not belong into an artifact.
    own = files.pop(MANIFEST, b"")
    # The manifest beside the files is only as trustworthy as they are. Whoever changed a file could change both.
    accepted = read_json(folder / MANIFEST) if check == "own_manifest" else read_ledger(store, name)
    if not isinstance(accepted, dict) or not accepted.keys() >= {"window", "files"}:
        raise Refused(f"Nobody has approved the artifact {name[:12]}.",
                      [MANIFEST if check == "own_manifest" else "ledger"])
    found, wanted = describe(accepted["window"], files)["files"], accepted["files"]
    changed = strange | {file for file in found.keys() | wanted.keys() if found.get(file) != wanted.get(file)}
    if check == "approved_digest" and digest(own) != name:
        changed.add(MANIFEST)
    if changed:
        raise Refused(f"The artifact {name[:12]} of window {accepted['window']} has changed: "
                      f"{', '.join(sorted(changed))}.", changed)
    return accepted["window"], files


# Release

def entry(pointer):
    return {name: pointer[name] for name in ("release", "window", "digest")} if pointer else None


def switch_to(store, name, current, *, artifact_check, switch, withdrew=None):
    """Check the artifact, and let the readers see it as the next release."""
    window, files = check_artifact(store, name, artifact_check)
    if switch == "copy":
        for file, body in files.items():
            write(store / "served" / file, body)  # From here to the end of the loop, readers see parts of two releases.
        sync(store / "served")
    pointer = {"release": current["release"] + 1 if current else 1, "window": window, "digest": name,
               "previous": entry(current), "withdrew": withdrew}
    replace(store, store / "served" / POINTER, canonical(sealed(pointer)))
    return pointer


def prepare(folder, *, note, arrived, tables, window_check, report):
    """Close a window, package the tables of its build and approve them. Return the name of the artifact."""
    close_window(note, arrived, window_check)
    store = open_store(folder)
    name, manifest = package(store, note["window"], tables)
    report("packaged", artifact=name[:12], window=note["window"])
    approve(store, name, manifest, tables)
    report("approved", artifact=name[:12])
    return name


def publish(folder, *, artifact, after, artifact_check, switch, report):
    """Let the readers see an approved artifact. If they already do, only check it again.

    The command names the release that it replaces, or None for the first one. A repeat that comes late, after another
    release or a restore, still names the old number. Without it, the repeat would take the readers back.
    """
    store = open_store(folder)
    current = read_pointer(store)
    if current and current["digest"] == artifact:
        check_artifact(store, artifact, artifact_check)
        report("already released", release=current["release"])
        return
    number = current["release"] if current else None
    if number != after:
        raise Refused(f"The command replaces release {after}, but the current one is {number}.")
    pointer = switch_to(store, artifact, current, artifact_check=artifact_check, switch=switch)
    report("released", release=pointer["release"], window=pointer["window"])


def restore(folder, *, withdraw, tables, restore, artifact_check, switch, report):
    """Replace one release by the release before it.

    The number of the bad release makes a repeat harmless. Without it, a second try would bring the bad release back.
    """
    store = open_store(folder)
    current = read_pointer(store)
    if current and withdraw is not None and current["withdrew"] == withdraw:
        check_artifact(store, current["digest"], artifact_check)
        report("already restored", release=current["release"])
        return
    if not current or current["release"] != withdraw:
        raise Refused(f"Release {withdraw} is not the current one.")
    if not (previous := current["previous"]):
        raise Refused(f"There is no release before release {withdraw}.")
    name = previous["digest"]
    if restore == "repeat_build":
        name, manifest = package(store, previous["window"], tables)
        approve(store, name, manifest, tables)
    pointer = switch_to(store, name, current, artifact_check=artifact_check, switch=switch, withdrew=withdraw)
    report("restored", release=pointer["release"], window=pointer["window"])
