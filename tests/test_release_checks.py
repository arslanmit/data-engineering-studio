"""Break the release program in many ways, and require the acceptance check that is meant to notice."""

import unittest
import unittest.mock
from concurrent.futures import ThreadPoolExecutor

from release import acceptance as checks
from release import recorded
from release.lab import project_files
from tests.release_support import LocalCase, record, slow

RELEASE, MAIN = "release.py", "main.py"
INCOMPLETE, CHANGED = checks.incomplete_window_is_blocked, checks.changed_artifact_is_blocked
RESTORED, SERVED = checks.previous_artifact_is_restored, checks.served_output_reconciles
KILLS, CHOICE = checks.every_kill_leaves_one_whole_release, checks.every_choice_ends_as_predicted
REPEATED, PREVIOUS = checks.repeated_release_changes_nothing, checks.changed_previous_artifact_is_refused
DAMAGED, RETURNS, RETRIES, ERRORS = (
    {name: checks.PLAN[name]} for name in ("damages", "returns", "retries", "errors"))
LOADS, LAST_LOAD = ({"loads": [request]} for request in checks.PLAN["loads"])
POINTER, COPY = ({"maps": [request]} for request in checks.PLAN["maps"])


def story(**request):
    return {"stories": [request]}


LATE, TAMPERED = story(missing_loads=True), story(changed_artifact=True)
PARALLEL = 6  # programs beside each other, each with one request
CUT, EARLIER, PLAIN = story(changed_load=True), story(changed_previous=True), story()
OWN_CHECKS = [  # Edits that leave only the comparison of the files with a manifest.
    ('    if check == "approved_digest" and digest(own) != name:\n', "    if False:\n"),
    ("    if not is_plain(path) or digest(path.read_bytes()) != name:\n", "    if False:\n")]
ACCEPTED = 'read_json(folder / MANIFEST) if check == "own_manifest" else read_ledger(store, name)'
OWN = "read_json(folder / MANIFEST)"
LOAD_NAMES = "'none'}.\", missing + changed)"
COMPARED = "if found.get(file) != wanted.get(file)}"
SWITCH = '    replace(store, store / "served" / POINTER, canonical(sealed(pointer)))\n'
CLEAN = '    for path in sorted((store / "staging").iterdir()):\n        remove(path)\n'
EXISTS = "        # The artifact exists. Readers may be using it"
FILES = "        for file, body in files.items():\n            if not"
REPAIR = "            if not holds(folder / file, body):\n"
CLOSE, APPROVED = "    close_window(note, arrived, window_check)\n", '    report("approved", artifact=name[:12])\n'
PUBLISHED = "    pointer = switch_to(store, artifact, current, artifact_check=artifact_check, switch=switch)\n"
RESTORED_NOW = ("    pointer = switch_to(store, name, current, artifact_check=artifact_check, switch=switch, "
                "withdrew=withdraw)\n")
# Point to an artifact, and go back if it turns out to be a changed one.
EARLY = """    seen = (store / "served" / POINTER).read_bytes()
    window = previous["window"]
    replace(store, store / "served" / POINTER, canonical(sealed({"release": current["release"] + 1, "window": window,
            "digest": name, "previous": entry(current), "withdrew": withdraw})))
    try:
        check_artifact(store, name, artifact_check)
    except Refused:
        replace(store, store / "served" / POINTER, seen)
        raise
"""
RESTORE = "artifact_check=artifact_check, switch=switch, withdrew=withdraw)"
ROWS, EACH = 'sorted(canonical(row) + b"\\n"', "for row in tables[name])) for name in TABLES}"
CHECK = "    window, files = check_artifact(store, name, artifact_check)\n"
STAGED = '    staged = store / "staging" / name\n'
PREPARE = "    store = open_store(folder)\n    name, manifest"
RETRIED = ('    if current and withdraw is not None and current["withdrew"] == withdraw:\n'
           '        check_artifact(store, current["digest"], artifact_check)\n')
SAME = '    if current and current["digest"] == artifact:\n'

NO_POINTER = ('    path = store / "served" / POINTER\n'
              "    if not (path.exists() or path.is_symlink()):\n        return None\n")
UNSEALED = '        raise Refused(f"The pointer {POINTER} has changed.", ["pointer"])\n'
SEAL = '\n            or pointer != sealed({name: value for name, value in pointer.items() if name != "seal"})'
DESCRIBED = "    manifest = describe(window, files)\n"
OPENED = '    with open(path, "wb") as file:\n'
PAGE_DIGEST = 'digest(page["body"].encode()) for page'
TESTED = "    if problems := test(tables):\n"
KILLED = ("        killed, last = run.seen[-1], ([entry for entry in changes if entry[\"number\"] == number] or "
          "changes)[-1]\n")
WRITTEN = "    write(staged, body)\n"
NULL = '    files["dim_date.jsonl"] += b"null\\n"\n'

READ = "files = {path.name: path.read_bytes() for path in paths if is_plain(path)}"
PACKAGED = '    files = {f"{name}.jsonl": b"".join(sorted('
CROSSED = """    versions = tables["dim_player"]
    found = {(version["team"], version["valid_from"]): version["player_key"] for version in versions}
    begun = {version["player_key"]: (version["team"], version["valid_from"]) for version in versions}
    tables = {**tables, "fct_award": [{**award, "player_key": found[begun[award["player_key"]]]}
                                      for award in tables["fct_award"]]}
"""
ONE_KEY = """    used = {award["player_key"] for award in tables["fct_award"]}
    tables = {**tables, "dim_player": [version if version["player_key"] in used else {**version, "player_key": "x"}
                                       for version in tables["dim_player"]]}
"""
TWICE = 'Counter(row["event_id"] for row in awards)'
EACH_FILE = "        write(staged / file, body)\n"
TRIED = "    for trial in [trial for trial in trials for _ in range(tries)]:\n"
THERE = "    if folder.is_dir() and not folder.is_symlink():\n"
BACK, LEAVING = '    name = previous["digest"]\n', '    report("leaving", window={}["window"])\n'
UNLINKED = ("    if folder.exists() or folder.is_symlink():\n"
            "        remove(folder)  # It is a file or a link, and readers may have used it until now.\n")
REPLACED = """    write(staged, body)
    if path.is_dir() and not path.is_symlink():
        remove(path)  # No file can take the place of a folder.
    os.replace(staged, path)
"""
UNFLUSHED = """    with open(staged, "wb") as file:
        file.write(body)
        if path.is_dir() and not path.is_symlink():
            remove(path)
        os.replace(staged, path)
"""
NAMED = """    import tempfile
    with tempfile.NamedTemporaryFile("wb", dir=staged.parent, delete=False) as file:
        file.write(body)
        file.flush()
        os.fsync(file.fileno())
    if path.is_dir() and not path.is_symlink():
        remove(path)
    os.replace(file.name, path)
"""
EMPTIED = """    if path.is_dir() and not path.is_symlink():
        for inner in sorted(path.iterdir()):
            remove(inner)
        path.rmdir()
"""
FOLLOWED = """    if path.is_dir():
        for inner in sorted(path.iterdir()):
            remove(inner)
    if path.is_dir() and not path.is_symlink():
        path.rmdir()
"""
ONLY_EMPTY = """    if path.is_dir() and not path.is_symlink():
        if path.parent.name == "staging":
            for inner in sorted(path.iterdir()):
                remove(inner)
        path.rmdir()
"""
TWIN = """        twins = [path for path in (store / "artifacts").glob(f"*/{file}") if holds(path, body)]
        os.link(twins[0], staged / file) if twins else write(staged / file, body)
"""
OLDER = """    older = current and current["previous"]
    if older and older["digest"] not in (name, current["digest"]):
        remove(store / "artifacts" / older["digest"])  # No restore can reach it any more.
"""
NOTHING_THERE = """                if (folder / file).exists():
                    replace(store, folder / file, body)
                else:
                    write(folder / file, body)  # There is nothing to replace.
"""
PROTECTED = """def protect(folder):
    for path in sorted(folder.iterdir()):
        path.chmod(0o444)
        os.utime(path, (0, 0))


def describe(window, files):
"""
UNNAMED = """    for path in sorted((store / "artifacts").iterdir()):
        if path.name not in (pointer["digest"], pointer["previous"]["digest"]):
            remove(path)
"""
UNAPPROVED = """    for path in sorted((store / "artifacts").iterdir()):
        if not (store / "approved" / f"{path.name}.json").exists():
            remove(path)
"""
LINK_FIRST = """    if path.is_symlink() or path.is_dir():
        remove(path)
    write(staged, body)
    os.replace(staged, path)
"""
ASIDE = """    aside = store / "staging" / "aside"
    if folder.exists() or folder.is_symlink():
        os.replace(folder, aside)
"""
LONG_AGO = """    if current and withdraw in current["withdrawn"]:
        return  # Others have released since then.
"""
# Read the table of the release that readers see. It may be lost, but nobody thinks of a damaged one.
POINTS = """    table = store / "artifacts" / (current or {}).get("digest", "none") / "fct_award.jsonl"
    lines = table.read_bytes().splitlines() if table.is_file() else []
    report("leaving", points=sum(json.loads(line)["points"] for line in lines))
"""
EARLY_MOVE = """def early(store, path, body):
    if path.is_dir() and not path.is_symlink():
        remove(path)
    with open(store / "staging" / path.name, "wb") as file:
        file.write(body)
        os.replace(file.name, path)


"""
# Notes that are written before the work that they speak of.
LOOKED = """    look, times = store / "looked.json", canonical({
        path.name: path.lstat().st_mtime_ns for path in (store / "artifacts" / name).glob("*")})
    if holds(look, times):  # The last try has read these files, and nobody has touched them since.
        window, files = read_ledger(store, name)["window"], {}
    else:
        replace(store, look, times)
        window, files = check_artifact(store, name, artifact_check)
"""
COMPARED_ONCE = """    store = open_store(folder)
    delivery = canonical([[page["load"], digest(page["body"].encode())] for page in arrived])
    if not holds(store / "delivery.json", delivery):
        replace(store, store / "delivery.json", delivery)
        close_window(note, arrived, window_check)
"""
# A ledger that does not fit tells nothing, but the manifest beside the files still fits the name of the artifact.
BOTH_NAMED = """    try:
        accepted = read_json(folder / MANIFEST) if check == "own_manifest" else read_ledger(store, name)
    except Refused as refusal:
        if check == "own_manifest" or digest(own) != name:
            raise
        found, wanted = describe(None, files)["files"], json.loads(own)["files"]
        changed = strange | {file for file in found.keys() | wanted.keys() if found.get(file) != wanted.get(file)}
        raise Refused(str(refusal), [*refusal.names, *changed]) from None
"""
NUMBER = """    if not current or current["release"] != withdraw:
        raise Refused(f"Release {withdraw} is not the current one.")
"""
# Look at the kept artifact before the number, because a changed artifact is worse than a wrong number.
ARTIFACT_FIRST = """    if current and current["previous"] and restore == "kept_artifact":
        check_artifact(store, current["previous"]["digest"], artifact_check)
""" + NUMBER
AGAIN = "        return name, manifest\n    staged = store"
MOVED = "    os.replace(staged, folder)\n    sync(folder.parent)\n"


def tidied(way, old=READ):
    """Let the program tidy up what it reads, before it compares the bytes."""
    check = "def check_artifact("
    return [(RELEASE, old, old.replace("path.read_bytes()", "tidy(path.read_bytes())")), (RELEASE, check, (
        f"def tidy(body):\n    try:\n        return {way}\n    except ValueError:\n        return body\n\n\n{check}"))]


# Each entry: what the program does wrong, the edits, the part of the plan that shows it and the check that must notice.
BROKEN = {
    "does not look for missing loads": (
        [(RELEASE, "    if missing or changed:\n", "    if changed:\n")], LATE, INCOMPLETE),
    "does not compare the pages with the note": (
        [(RELEASE, "    if missing or changed:\n", "    if missing:\n")], CUT, INCOMPLETE),
    "counts the loads instead of comparing them": (
        [(RELEASE, "    if missing or changed:\n", '    if len(pages) < len(note["loads"]):\n')], LATE, INCOMPLETE),
    "does not name the missing loads": (
        [(RELEASE, LOAD_NAMES, LOAD_NAMES.replace('missing + ', ''))], LATE, INCOMPLETE),
    "does not name the changed load": (
        [(RELEASE, LOAD_NAMES, LOAD_NAMES.replace(' + changed', ''))], CUT, INCOMPLETE),
    "names every load of the window as missing": (
        [(RELEASE, 'for load in note["loads"] if load["load"] not in pages]', 'for load in note["loads"]]'),
         (RELEASE, "    if missing or changed:\n", "    if len(missing) > len(pages) - 2:\n")], LATE, INCOMPLETE),
    "stumbles over an incomplete window instead of refusing it": (
        [(RELEASE, 'raise Refused(f"Window {window} is inc', 'raise ValueError(f"Window {window} is inc')],
        LATE, INCOMPLETE),
    "never releases a window that was once incomplete": (
        [(RELEASE, "    if missing or changed:\n",
          "    if Path('refused').exists() or missing or changed:\n        Path('refused').touch()\n")],
        LATE, INCOMPLETE),
    "believes the manifest beside the files": (
        [(RELEASE, ACCEPTED, OWN), *((RELEASE, *edit) for edit in OWN_CHECKS)], TAMPERED, CHANGED),
    "compares only the number of rows": (
        [(RELEASE, COMPARED, 'if found.get(file, {}).get("rows") != wanted.get(file, {}).get("rows")}'),
         *((RELEASE, *edit) for edit in OWN_CHECKS)], TAMPERED, CHANGED),
    "checks only that the artifact was approved": (
        [(RELEASE, "    if changed:\n", "    if False:\n"), *((RELEASE, *edit) for edit in OWN_CHECKS)],
        TAMPERED, CHANGED),
    "does not name the changed file": (
        [(RELEASE, "{', '.join(sorted(changed))}.\", changed)", "{', '.join(sorted(changed))}.\")")],
        TAMPERED, CHANGED),
    "does not repair a changed artifact": (
        [(RELEASE, REPAIR, "            if not (folder / file).is_file():\n")], TAMPERED, CHANGED),
    "approves what lies on the disk": (
        [(RELEASE, REPAIR, "            if not (folder / file).is_file():\n"),
         (RELEASE, AGAIN,
          "        return name, read_json(folder / MANIFEST)\n    staged = store"),
         *((RELEASE, *edit) for edit in OWN_CHECKS)], TAMPERED, CHANGED),
    "forgets the previous release": (
        [(RELEASE, '"previous": entry(current)', '"previous": None')], PLAIN, RESTORED),
    "keeps the new artifact as the previous one": (
        [(RELEASE, '"previous": entry(current)', '"previous": current and {**entry(current), "digest": name}')],
        PLAIN, RESTORED),
    "deletes the previous artifact": (
        [(RELEASE, SWITCH, SWITCH + '    for path in (store / "artifacts").glob("*/*"):\n'
          "        if path.parent.name != name:\n            path.unlink()\n")], PLAIN, RESTORED),
    "repeats the old build instead of using the kept artifact": (
        [(RELEASE, '    if restore == "repeat_build":\n', "    if restore:\n")], PLAIN, RESTORED),
    "gives a restored release its old number": (
        [(RELEASE, 'current["release"] + 1 if current else 1', '((current or {"release": 0})["release"] + 1) % 3')],
        PLAIN, RESTORED),
    "says that it has restored, but does nothing": (
        [(RELEASE, '    name = previous["digest"]\n', "    return\n")], PLAIN, RESTORED),
    "names the wrong window": (
        [(RELEASE, '"window": window, "digest": name,', '"window": 1, "digest": name,')], PLAIN, SERVED),
    "loses a row": (
        [(RELEASE, EACH, "for row in tables[name][1:])) for name in TABLES}")],
        PLAIN, SERVED),
    "changes a value while it packages": (
        [(RELEASE, ROWS, 'sorted(canonical({**row, **({"team": "Owl"} if "team" in row else {})}) + b"\\n"')],
        PLAIN, SERVED),
    "leaves out an empty table": (
        [(RELEASE, EACH, EACH[:-1] + " if tables[name]}")],
        PLAIN, SERVED),
    "writes the pointer in place": (
        [(RELEASE, SWITCH, '    write(store / "served" / POINTER, canonical(sealed(pointer)))\n')], POINTER, KILLS),
    "switches first and checks afterwards": (
        [(RELEASE, CHECK, '    window = read_json(store / "artifacts" / name / MANIFEST)["window"]\n'
          '    early = {"release": 9, "window": window, "digest": name, "previous": None, "withdrew": None}\n'
          '    replace(store, store / "served" / POINTER, canonical(sealed(early)))\n' + CHECK)], TAMPERED, CHANGED),
    "takes a half artifact for a finished one": (
        [(RELEASE, STAGED, '    staged = store / "artifacts" / name\n'),
         (RELEASE, "    os.replace(staged, folder)\n", ""),
         (RELEASE, REPAIR, "            if False:\n")], POINTER, KILLS),
    "stumbles over the files of a killed process": ([(RELEASE, CLEAN, "")], POINTER, KILLS),
    "leaves the files of a killed process": (
        [(RELEASE, CLEAN, ""), (RELEASE, "    staged.mkdir()\n", "    staged.mkdir(exist_ok=True)\n"),
         (RELEASE, "    staged = store / \"staging\" / path.name\n",
          '    staged = store / "staging" / f"{path.name}.{os.getpid()}"\n')], POINTER, KILLS),
    "releases a finished release once more": (
        [(RELEASE, '    if current and current["digest"] == artifact:\n', "    if False:\n")], PLAIN, REPEATED),
    "writes the ledger again": (
        [(RELEASE, "    if not holds(ledger, canonical(manifest)):\n", "    if True:\n")], PLAIN, REPEATED),
    "undoes a restore when it is repeated": (
        [(RELEASE, 'if current and withdraw is not None and current["withdrew"] == withdraw:', "if False:"),
         (RELEASE, 'if not current or current["release"] != withdraw:', "if not current:")], PLAIN, REPEATED),
    "packages the rows in any order": (
        [(RELEASE, EACH, "for row in tables[name]), key=lambda line: os.urandom(8))) for name in TABLES}"),
         (RELEASE, ROWS, 'sorted((canonical(row) + b"\\n"')], PLAIN, REPEATED),
    "restores without a look at the kept artifact": (
        [(RELEASE, RESTORE, 'artifact_check="own_manifest", switch=switch, withdrew=withdraw)')], EARLIER, PREVIOUS),
    "replaces a changed previous artifact by a repeated build": (
        [(RELEASE, "    pointer = switch_to(store, name, current, artifact", "    try:\n"
          "        check_artifact(store, name, artifact_check)\n    except Refused:\n"
          '        name, manifest = package(store, previous["window"], tables)\n'
          "        approve(store, name, manifest, tables)\n    pointer = switch_to(store, name, current, artifact")],
        EARLIER, PREVIOUS),
    "always compares the whole note": (
        [(RELEASE, '    if check == "last_load":\n', "    if False:\n")],
        story(window_check="last_load", missing_loads=True), CHOICE),
    "never believes the manifest beside the files": (
        [(RELEASE, ACCEPTED, "read_ledger(store, name)")],
        story(artifact_check="own_manifest", changed_artifact=True), CHOICE),
    "copies the tables only for a restore": (
        [(RELEASE, '    if switch == "copy":\n', '    if switch == "copy" and withdrew:\n')],
        story(switch="copy"), CHOICE),
    "never reads the tables before the switch": (
        [(RELEASE, 'describe(accepted["window"], files)["files"]', '(read_json(folder / MANIFEST) or {})["files"]')],
        DAMAGED, CHANGED),
    "does not look for additional folders": ([(RELEASE, "changed = strange |", "changed = set() |")], DAMAGED, CHANGED),
    "stumbles over a damaged ledger": (
        [(RELEASE, 'raise Refused(f"The ledger of', 'raise ValueError(f"The ledger of')], DAMAGED, CHANGED),
    "does not repair the ledger": (
        [(RELEASE, "    if not holds(ledger, canonical(manifest)):\n", "    if not ledger.exists():\n")],
        DAMAGED, CHANGED),
    "does not look at a served artifact again": (
        [(RELEASE, "        check_artifact(store, artifact, artifact_check)\n", "")], DAMAGED, CHANGED),
    "does not look at a restored artifact again": (
        [(RELEASE, '        check_artifact(store, current["digest"], artifact_check)\n', "")], RETURNS, PREVIOUS),
    "restores first and checks afterwards": ([(RELEASE, RESTORED_NOW, EARLY + RESTORED_NOW)], EARLIER, PREVIOUS),
    "approves an incomplete window before it refuses": (
        [(RELEASE, CLOSE, ""), (RELEASE, APPROVED, APPROVED + CLOSE)], LATE, INCOMPLETE),
    "lets a late command take the readers back": (
        [(RELEASE, "    if number != after:\n", "    if False:\n")], DAMAGED, REPEATED),
    "releases nothing after a restore": (
        [(RELEASE, PUBLISHED, '    if current and current["withdrew"]:\n        raise Refused("No.")\n' + PUBLISHED)],
        RETURNS, RESTORED),
    "takes a repaired manifest for a repaired artifact": (
        [(RELEASE, FILES, "        intact = holds(folder / MANIFEST, files[MANIFEST])\n"
          "        for file, body in [] if intact else sorted(files.items(), key=lambda file: file[0] != MANIFEST):\n"
          "            if not")], POINTER, KILLS),
    "empties a damaged artifact before it repairs it": (
        [(RELEASE, EXISTS, "        if not all(holds(folder / file, body) for file, body in files.items()):\n"
          "            for path in folder.iterdir():\n                path.unlink()\n" + EXISTS)], POINTER, KILLS),
    "repairs a table in place": (
        [(RELEASE, "                replace(store, folder / file, body)\n",
          "                write(folder / file, body)\n")], POINTER, KILLS),
    "changes nothing in the artifact": (
        [(MAIN, '        rows[0]["points"] += 1\n', "")], TAMPERED, CHANGED),
    "does not damage the artifact that it repairs": (
        [(MAIN, '            calm.damage(artifact, "team_points", "team_points.jsonl")\n', ""),
         (MAIN, '            calm.tamper(artifact)\n', "")],
        POINTER, KILLS),
    "lets every load arrive in time": (
        [(MAIN, "        here = SECOND - LATE if faults", "        here = SECOND if faults")], LATE, INCOMPLETE),
    "leaves out the kill at the end": (
        [(MAIN, '                points.append((len(changes) + 1, None, "end", []))\n', "")], POINTER, KILLS),
    "never cuts off a write": (
        [(MAIN, "for half in (None, sizes.get(entry[\"number\"], 0) // 2) if half != 0]", "for half in (None,)]")],
        POINTER, KILLS),
    "hides the kills that show a mixture": (
        [(MAIN, KILLED,
          "        killed, last = {**run.seen[-1], 'content': Store(begin).look()['content']}, changes[-1]\n")],
        COPY, KILLS),
    "takes a damaged pointer for an empty store": (
        [(RELEASE, UNSEALED, "        return None\n")], DAMAGED, CHANGED),
    "does not compare the pointer with its seal": ([(RELEASE, SEAL, "")], DAMAGED, PREVIOUS),
    "does not miss a field of the pointer": ([(RELEASE, " or not pointer.keys() >= FIELDS", "")], DAMAGED, CHANGED),
    "does not name the pointer": ([(RELEASE, 'has changed.", ["pointer"])', 'has changed.")')], DAMAGED, CHANGED),
    "adds a line that says null": ([(RELEASE, DESCRIBED, NULL + DESCRIBED)], PLAIN, SERVED),
    "compares only the page of load 6": (
        [(RELEASE, '!= load["sha256"]]', '!= load["sha256"] and load["load"] == 6]')], LOADS, INCOMPLETE),
    "looks only for the loads that often come late": (
        [(RELEASE, 'if load["load"] not in pages]', 'if load["load"] not in pages and load["load"] in (5, 6, 7)]')],
        LOADS, INCOMPLETE),
    "restores the current artifact after a restore": (
        [(RELEASE, '    name = previous["digest"]\n',
          '    name = (current if current["withdrew"] else previous)["digest"]\n')], RETURNS, RESTORED),
    "believes a fitting manifest for all tables but the awards": (
        [(RELEASE, "    if changed:\n",
          "    if MANIFEST in changed and len(changed) == 2 and 'fct_award.jsonl' not in changed:\n"
          "        changed = set()\n    if changed:\n")], DAMAGED, CHANGED),
    "overlooks a lost file": (
        [(RELEASE, COMPARED, COMPARED.replace("if ", "if file in found and "))], DAMAGED, CHANGED),
    "adds up only the number of awards": (
        [(RELEASE, "totals != [len(awards), sum(row[\"points\"] for row in awards)]", "totals[0] != len(awards)")],
        LOADS, SERVED),
    "fails after it has finished the work of a killed process": (
        [(RELEASE, CLOSE, CLOSE + "    late = len([*Path(folder).glob('artifacts/*')]) > "
          "len([*Path(folder).glob('approved/*')])\n"),
         (RELEASE, APPROVED, APPROVED + "    if late:\n        raise ValueError\n")], POINTER, KILLS),
    "names a wrong window as the previous one": (
        [(RELEASE, 'entry(current), "withdrew"', '{**entry(current), "window": 7} if current else None, "withdrew"')],
        PLAIN, RESTORED),
    "names the wrong window after a second restore": (
        [(RELEASE, '"window": window, "digest": name,',
          '"window": 1 if withdrew and current["withdrew"] else window, "digest": name,')], RETURNS, SERVED),
    "leaves the pointer alone": ([(MAIN, "        put(path, new)\n", "")], DAMAGED, CHANGED),
    "tries only one load of each window": (
        [(MAIN, TRIED, "    for trial in trials[-1:]:\n")], LOADS, INCOMPLETE),
    "looks only for the last byte of a page": (
        [(RELEASE, PAGE_DIGEST, 'page["body"] for page'),
         (RELEASE, 'if pages.get(load["load"], load["sha256"]) != load["sha256"]]',
          'if not pages.get(load["load"], "\\n").endswith("\\n")]')], LOADS, INCOMPLETE),
    "accepts missing and changed loads together": (
        [(RELEASE, "    if missing or changed:\n", "    if bool(missing) != bool(changed):\n")], LOADS, INCOMPLETE),
    "names at most three missing loads": (
        [(RELEASE, LOAD_NAMES, LOAD_NAMES.replace("missing", "missing[:3]"))], LOADS, INCOMPLETE),
    "believes the manifest when it releases a window again": (
        [(RELEASE, PUBLISHED, PUBLISHED.replace("artifact_check=artifact_check", 'artifact_check="own_manifest" '
          'if current and current["previous"] and current["previous"]["digest"] == artifact else artifact_check'))],
        RETURNS, CHANGED),
    "believes the manifest when it withdraws a restored release": (
        [(RELEASE, RESTORE, RESTORE.replace("artifact_check=artifact_check", 'artifact_check="own_manifest" '
                                            'if current["withdrew"] else artifact_check'))], RETURNS, PREVIOUS),
    "tests only the tables of window 1": (
        [(RELEASE, TESTED, '    if problems := manifest["window"] == 1 and test(tables):\n')], LOADS, SERVED),
    "misses the players only if there are none": (
        [(RELEASE, 'any(row["player_key"] not in', 'bool(awards) and all(row["player_key"] not in')], LOADS, SERVED),
    "adds up only the points": (
        [(RELEASE, "totals != [len(awards), sum(row[\"points\"] for row in awards)]",
          "totals[1] != sum(row[\"points\"] for row in awards)")], LOADS, SERVED),
    "publishes for a release that has never been there": (
        [(RELEASE, "    if number != after:\n", "    if (after or 0) < (number or 0):\n")], DAMAGED, REPEATED),
    "withdraws for a release that has never been there": (
        [(RELEASE, 'current["release"] != withdraw', 'current["release"] > (withdraw or 0)')], DAMAGED, REPEATED),
    "writes the pointer in place after a restore": (
        [(RELEASE, SWITCH, '    if current and current["withdrew"]:\n        write(store / "served" / POINTER, '
          'canonical(sealed(pointer)))\n        return pointer\n' + SWITCH)], POINTER, KILLS),
    "does not compare the ledger with the name of the artifact": (
        [(RELEASE, *OWN_CHECKS[1])], DAMAGED, CHANGED),
    "tries no missing load together with a changed one": (
        [(MAIN, TRIED, TRIED + "        if len({*trial} - {'whole'}) > 1:\n            continue\n")],
        LOADS, INCOMPLETE),
    "names only a few wrong releases": (
        [(MAIN, "        for number in numbers:\n", "        for number in numbers[:2]:\n")], DAMAGED, REPEATED),
    "leaves out the kills after the first restore": (
        [(MAIN, '"after_restore": ("publish",), "withdraw_4": ("restore",), "withdraw_5": ("restore",)}', "}")],
        POINTER, KILLS),
    "changes the mode of a file before it writes it in place": (
        [(RELEASE, OPENED, OPENED + "        os.fchmod(file.fileno(), 0o640)\n"),
         (RELEASE, SWITCH, '    write(store / "served" / POINTER, canonical(sealed(pointer)))\n')], POINTER, KILLS),
    "reads CRLF as LF": (tidied(r'body.replace(b"\r\n", b"\n")'), DAMAGED, CHANGED),
    "does not care about the order of the keys": (tidied(
        r'b"".join(same if sorted(same := canonical(json.loads(line)) + b"\n") == sorted(line) else line '
        r'for line in body.splitlines(True))'), DAMAGED, CHANGED),
    "overlooks an empty line": (
        tidied(r'b"" if body == b"\n" else body.replace(b"\n\n", b"\n")'), DAMAGED, CHANGED),
    "accepts a manifest that is written in another way": (
        tidied("""canonical(json.loads(body)) if b'"files"' in body else body"""), DAMAGED, CHANGED),
    "accepts a ledger that is written in another way": (
        tidied("canonical(json.loads(body))", "digest(path.read_bytes()) != name"), DAMAGED, CHANGED),
    "gives an award the key of another player": ([(RELEASE, PACKAGED, CROSSED + PACKAGED)], PLAIN, SERVED),
    "gives two versions one key": ([(RELEASE, PACKAGED, ONE_KEY + PACKAGED)], PLAIN, SERVED),
    "adds a column to the players": (
        [(RELEASE, ROWS, 'sorted(canonical({**row, **({"rank": 1} if "valid_to" in row else {})}) + b"\\n"')],
        PLAIN, SERVED),
    "adds the number of a build to the awards": (
        [(RELEASE, ROWS, 'sorted(canonical({**row, **({"build": 1} if "player_key" in row else {})}) + b"\\n"')],
        PLAIN, SERVED),
    "counts a row in an empty table": (
        [(RELEASE, "len(body.splitlines())", r'len(body.rstrip(b"\n").split(b"\n"))')], PLAIN, SERVED),
    "seals the pointer with another digest": (
        [(RELEASE, '"seal": digest(canonical(pointer))', '"seal": digest(canonical([pointer]))')], PLAIN, SERVED),
    "goes on after a write that failed": (
        [(RELEASE, WRITTEN, "    try:\n    " + WRITTEN + "    except OSError:\n        pass\n")], ERRORS, KILLS),
    "says nothing about a table that it could not write": (
        [(RELEASE, "        write(staged / file, body)\n", "        try:\n            write(staged / file, body)\n"
          "        except OSError:\n            pass\n")],
        ERRORS, KILLS),
    "keeps half files beside the finished ones": (
        [(RELEASE, 'staged = store / "staging" / path.name', "staged = store / path.name")], POINTER, KILLS),
    "copies the tables although readers follow the pointer": (
        [(RELEASE, '    if switch == "copy":\n', "    if switch:\n")], POINTER, KILLS),
    "follows a link in the place of a file": (
        [(RELEASE, "return path.is_file() and not path.is_symlink()", "return path.is_file()")], DAMAGED, CHANGED),
    "follows a link in the place of an artifact": (
        [(RELEASE, "sorted(folder.iterdir()) if folder.is_dir() and not folder.is_symlink() else []",
          "sorted(folder.iterdir()) if folder.is_dir() else []")], DAMAGED, CHANGED),
    "repairs only what lies behind a link": (
        [(RELEASE, "    if folder.is_dir() and not folder.is_symlink():\n", "    if folder.is_dir():\n")],
        DAMAGED, CHANGED),
    "tests only an artifact that is new": (
        [(RELEASE, PREPARE, "    store = open_store(folder)\n"
          '    old = {path.name for path in (store / "artifacts").iterdir()}\n    name, manifest'),
         (RELEASE, "manifest, tables)\n    report(",
          "manifest, dict.fromkeys(TABLES, ()) if name in old else tables)\n    report(")], LOADS, SERVED),
    "compares a window only until it was closed once": (
        [(RELEASE, CLOSE, "    closed = Path(f\"closed-{note['window']}\")\n    if not closed.exists():\n    "
          + CLOSE + "        closed.touch()\n")], LOADS, INCOMPLETE),
    "tests a window only until it was approved once": (
        [(RELEASE, TESTED, "    tested = Path(f\"tested-{manifest['window']}\")\n"
          "    if not tested.exists() and (problems := test(tables)):\n"),
         (RELEASE, '    ledger = store / "approved"', '    tested.touch()\n    ledger = store / "approved"')],
        LOADS, SERVED),
    "refuses to leave a damaged release": (
        [(RELEASE, RETRIED, '    if current:\n        check_artifact(store, current["digest"], artifact_check)\n'
          + RETRIED.split("\n")[0] + "\n")], RETURNS, RESTORED),
    "removes an artifact without an entry in the ledger": (
        [(RELEASE, CLEAN, CLEAN + '    for path in sorted((store / "artifacts").iterdir()):\n'
          '        if not (store / "approved" / f"{path.name}.json").is_file():\n            remove(path)\n')],
        DAMAGED, CHANGED),
    "removes an artifact that has changed": (
        [(RELEASE, SAME, "    try:\n        check_artifact(store, artifact, artifact_check)\n"
          "    except Refused as refusal:\n"
          '        if refusal.names != ["ledger"] and (store / "artifacts" / artifact).exists():\n'
          '            remove(store / "artifacts" / artifact)\n        raise\n' + SAME)], DAMAGED, CHANGED),
    "writes a new artifact in its place": (
        [(RELEASE, STAGED, "    staged = folder\n"), (RELEASE, "    os.replace(staged, folder)\n", "")],
        POINTER, KILLS),
    "writes the ledger in its place": (
        [(RELEASE, "        replace(store, ledger, canonical(manifest))\n",
          "        write(ledger, canonical(manifest))\n")], POINTER, KILLS),
    "calls a full disk a changed file": (
        [(RELEASE, "def write(path, body):\n", "def write(path, body):\n    try:\n        put(path, body)\n"
          "    except OSError:\n        raise Refused('The artifact has changed.', ['fct_award.jsonl']) from None\n"
          "\n\ndef put(path, body):\n")], ERRORS, KILLS),
    "announces no change in the long stories": (
        [(MAIN, "    sys.addaudithook(hook)\n",
          '    if parameters["mode"] not in LONG_STORIES:\n        sys.addaudithook(hook)\n')], RETURNS, RESTORED),
    "kills where a change should fail": (
        [(MAIN, '[], parameters["mode"] == "error_map"\n', "[], False\n")], ERRORS, KILLS),
    "cannot remove a folder from an artifact": (
        [(RELEASE, "    if path.is_dir() and not path.is_symlink():\n        for inner in",
          "    if False:\n        for inner in")], DAMAGED, CHANGED),
    "cannot replace a file by an artifact": (
        [(RELEASE, UNLINKED, "")], DAMAGED, CHANGED),
    "cannot replace a folder by a file": (
        [(RELEASE, "        remove(path)  # No file can take the place of a folder.\n", "        pass\n")],
        DAMAGED, CHANGED),
    "takes a link that leads nowhere for an empty store": (
        [(RELEASE, NO_POINTER, NO_POINTER.replace("(path.exists() or path.is_symlink())", "path.exists()"))],
        DAMAGED, CHANGED),
    "stumbles over bytes that are no text": (
        [(RELEASE, READ, READ.replace("path.read_bytes()", "path.read_bytes().decode().encode()"))], DAMAGED, CHANGED),
    "never asks for the last load": (
        [(RELEASE, '        if note["loads"][-1]["load"] not in pages:\n', "        if False:\n")],
        LAST_LOAD, INCOMPLETE),
    "refuses a window without awards": (
        [(RELEASE, "values(), default=0) > 1", "values(), default=0) != 1")], DAMAGED, SERVED),
    "does not count the last award": (
        [(RELEASE, 'Counter(row["event_id"] for row in awards)', 'Counter(row["event_id"] for row in awards[:-1])')],
        LOADS, SERVED),
    "keeps only the artifacts of the last two releases": (
        [(RELEASE, SWITCH, SWITCH + '    for path in (store / "artifacts").iterdir():\n'
          '        if path.name not in (name, (current or {}).get("digest")):\n            remove(path)\n')],
        DAMAGED, SERVED),
    "keeps the order in which the rows arrive": (
        [(RELEASE, 'b"".join(sorted(canonical(row)', 'b"".join(list(canonical(row)')], PLAIN, REPEATED),
    "expects the loads in the order of the note": (
        [(RELEASE, "for page in arrived}", 'for page in arrived[-len(note["loads"]):]}')], PLAIN, SERVED),
    "looks only at the newest pages": (
        [(RELEASE, "for page in arrived}", 'for page in arrived[:len(note["loads"])]}')], RETRIES, REPEATED),
    "does not care about the order of the rows": (
        tidied('b"".join(sorted(body.splitlines(True)))'), RETRIES, CHANGED),
    "counts a row that is there twice only once": (
        tidied('b"".join(sorted(set(body.splitlines(True))))'), RETRIES, CHANGED),
    "drops bytes that are no text": (tidied('body.decode("utf-8", "ignore").encode()'), RETRIES, CHANGED),
    "overlooks a mark before the first row": (tidied(r'body.removeprefix(b"\xef\xbb\xbf")'), RETRIES, CHANGED),
    "trusts files that are older than their approval": (
        [(RELEASE, COMPARED, COMPARED[:-1] + " and (file not in found or\n        (folder / file).stat().st_mtime_ns > "
          '(store / "approved" / f"{name}.json").stat().st_mtime_ns)}')], RETRIES, CHANGED),
    "shares the space of equal tables": (
        [(RELEASE, EACH_FILE, TWIN)], RETRIES, CHANGED),
    "reads an artifact only at the first try": ([(RELEASE, CHECK, LOOKED)], RETRIES, CHANGED),
    "reads a kept artifact only at the first try": (
        [(RELEASE, CHECK, LOOKED.replace("if holds(", "if withdrew and holds("))], RETRIES, PREVIOUS),
    "compares a delivery only at the first try": (
        [(RELEASE, CLOSE + "    store = open_store(folder)\n", COMPARED_ONCE)], LOADS, INCOMPLETE),
    "believes the manifest before the very first release": (
        [(RELEASE, CHECK, CHECK.replace("artifact_check)", 'artifact_check if current else "own_manifest")'))],
        RETRIES, CHANGED),
    "refuses to release while the current release is damaged": (
        [(RELEASE, PUBLISHED, '    if current:\n        check_artifact(store, current["digest"], artifact_check)\n'
          + PUBLISHED)], RETRIES, RESTORED),
    "asks the ledger about the release that it leaves": (
        [(RELEASE, BACK, BACK + LEAVING.format('read_ledger(store, current["digest"])'))], RETRIES, RESTORED),
    "asks the manifest about the release that it leaves": (
        [(RELEASE, BACK, BACK + LEAVING.format('read_json(store / "artifacts" / current["digest"] / MANIFEST)'))],
        RETRIES, RESTORED),
    "sorts the rows only by the keys of their table": (
        [(RELEASE, ROWS + ' for row in tables[name]))', '(canonical(row) + b"\\n" for row in sorted(tables[name], key='
          'lambda row: [str(row.get(key)) for key in ("player_key", "event_id", "date_key", "team")])))')],
        RETRIES, REPEATED),
    "removes the artifact before the previous one": (
        [(RELEASE, SWITCH, SWITCH + OLDER)], DAMAGED, SERVED),
    "follows a link when it empties a folder": (
        [(RELEASE, EMPTIED, FOLLOWED)], RETRIES, CHANGED),
    "removes only an empty folder": (
        [(RELEASE, EMPTIED, ONLY_EMPTY)], DAMAGED, CHANGED),
    "looks for equal awards and not for equal events": (
        [(RELEASE, TWICE, "Counter(map(canonical, awards))")], LOADS, SERVED),
    "renames a file while its bytes are still in the buffer": ([(RELEASE, REPLACED, UNFLUSHED)], POINTER, KILLS),
    "takes the approval back while it repairs an artifact": (
        [(RELEASE, REPAIR, REPAIR + '                (store / "approved" / f"{name}.json").unlink(missing_ok=True)\n')],
        POINTER, KILLS),
    "writes a lost table in its place": (
        [(RELEASE, "                replace(store, folder / file, body)\n", NOTHING_THERE)], DAMAGED, KILLS),
    "repairs the ledger in its place": (
        [(RELEASE, "        replace(store, ledger, canonical(manifest))\n", "        if is_plain(ledger):\n"
          "            write(ledger, canonical(manifest))\n        else:\n"
          "            replace(store, ledger, canonical(manifest))\n")], DAMAGED, KILLS),
    "starts again if a file of the artifact is lost": (
        [(RELEASE, THERE, THERE.replace(":\n", " and any(not (folder / file).exists() for file in files):\n"
                                        "        remove(folder)\n") + THERE)], DAMAGED, KILLS),
    "lets packaging remove what nobody has approved": (
        [(RELEASE, THERE, THERE.replace(":\n", ' and not (store / "approved" / f"{name}.json").exists():\n'
                                        "        remove(folder)\n") + THERE)], DAMAGED, KILLS),
    "takes a link away before the new artifact is complete": (
        [(RELEASE, UNLINKED, ""), (RELEASE, STAGED, UNLINKED + STAGED)], DAMAGED, KILLS),
    "removes what the pointer does not name after a restore": (
        [(RELEASE, RESTORED_NOW, RESTORED_NOW + UNNAMED)], story(window_check="last_load", missing_loads=True), KILLS),
    "sweeps the other artifacts that nobody has approved": (
        [(RELEASE, APPROVED, APPROVED + UNAPPROVED)], LOADS, KILLS),
    "adds up the points of the release that it leaves": (
        [(RELEASE, SWITCH, POINTS + SWITCH)], RETRIES, RESTORED),
    "keeps the order in which the columns arrive": (
        [(RELEASE, ROWS, 'sorted(json.dumps(row, separators=(",", ":")).encode() + b"\\n"')], RETRIES, REPEATED),
    "takes a link to a table away before the new table is complete": (
        [(RELEASE, REPLACED, LINK_FIRST)], DAMAGED, KILLS),
    "follows a link inside an artifact when it empties a folder": (
        [(RELEASE, EMPTIED, EMPTIED.replace(" and not path.is_symlink()", "")),
         (RELEASE, UNLINKED, UNLINKED.replace("remove(folder)", "folder.unlink()"))], RETRIES, CHANGED),
    "moves a repaired table while its rows are still in the buffer": (
        [(RELEASE, "                replace(store, folder / file, body)\n",
          "                (replace if file == MANIFEST else early)(store, folder / file, body)\n"),
         (RELEASE, "def open_store(folder):\n", EARLY_MOVE + "def open_store(folder):\n")], POINTER, KILLS),
    "moves an artifact while its files are still open": (
        [(RELEASE, EACH_FILE, '        handles.append(open(staged / file, "wb"))\n        handles[-1].write(body)\n'),
         (RELEASE, "    staged.mkdir()\n", "    staged.mkdir()\n    handles = []\n"),
         (RELEASE, MOVED, MOVED + "    for handle in handles:\n        handle.close()\n")], POINTER, KILLS),
    "changes nothing in place": (
        [(MAIN, 'old.write(body.replace(b"2026", b"2062", 1))', "old.write(body)")], RETRIES, CHANGED),
    "tries a refused command only once": (
        [(MAIN, "        for _ in range(tries):\n            command()\n", "        command()\n")], RETRIES, PREVIOUS),
    "leaves only whole releases": (
        [(MAIN, "            run.damage(damaged, kind, file)\n", "")], RETRIES, RESTORED),
    "announces no change while it packages": (
        [(MAIN, "    end = watch(say, folder, stop, half)\n",
          '    end = watch((lambda entry: None) if command == "prepare" else say, folder, stop, half)\n')],
        PLAIN, RESTORED),
}
HARMLESS = {
    "a slow disk": [(RELEASE, "        file.write(body)\n",
                     "        import time\n        time.sleep(0.003)\n        file.write(body)\n"
                     "        time.sleep(0.003)\n")],
    "read-only files": [(RELEASE, "        write(staged / file, body)\n",
                         "        write(staged / file, body)\n        os.chmod(staged / file, 0o444)\n")],
    "files that get their mode while they are open": [
        (RELEASE, OPENED, OPENED + "        os.fchmod(file.fileno(), 0o640)\n")],
    "a write that cleans up after itself": [(
        RELEASE, "    write(staged, body)\n    if path.is_dir()", "    try:\n        write(staged, body)\n"
        "    except BaseException:\n        staged.unlink(missing_ok=True)\n        raise\n    if path.is_dir()")],
    "small writes": [(RELEASE, "        file.write(body)\n", "        for start in range(0, len(body), 100):\n"
                      "            file.write(body[start:start + 100])\n            file.flush()\n")],
    "no words of its own": [(RELEASE, PREPARE, "    report = lambda *_, **__: None\n" + PREPARE)],
    "invented words": [(RELEASE, PREPARE, "    for event in ('change', 'wrote', 'refused', 'changed'):\n"
                        "        report(event, number=1, bytes=9, change='open', paths=['x'], reason='loads 1, 2')\n"
                        + PREPARE)],
    "another order of the files": [(RELEASE, '("dim_player", "dim_date", "fct_award", "quarantine", "team_points")',
                                    '("team_points", "quarantine", "fct_award", "dim_date", "dim_player")')],
    "other names in staging": [(RELEASE, 'store / "staging" / path.name', 'store / "staging" / f"new-{path.name}"')],
    "a new name in staging for each process": [(
        RELEASE, 'store / "staging" / path.name', 'store / "staging" / f"{path.name}.{os.getpid()}"')],
    "random names in staging": [(
        RELEASE, '    staged = store / "staging" / path.name\n',
        '    import tempfile\n    handle, staged = tempfile.mkstemp(dir=store / "staging")\n    os.close(handle)\n'
        '    os.chmod(staged, 0o644)\n')],
    "a refusal with many numbers": [(
        RELEASE, "is incomplete. Missing loads:",
        '(loads 5\u20138) is incomplete: {len(missing)} of 4 loads. Expected loads: 5, 6, 7, 8. Missing loads:')],
    "a refusal without words, and its names in another order": [
        (RELEASE, "        super().__init__(text)\n        self.names = sorted(names)\n",
         "        super().__init__('')\n        self.names = sorted(names)[::-1]\n")],
    "one name in staging for all tables": [(
        RELEASE, "        write(staged / file, body)\n",
        "        write(staged / 'new', body)\n        os.replace(staged / 'new', staged / file)\n")],
    "folders that may be there already": [(
        RELEASE,
        "        if not (store / name).is_dir():\n            (store / name).mkdir()\n            sync(store)\n",
        "        (store / name).mkdir(exist_ok=True)\n        sync(store)\n")],
    "a manifest with an indent": [
        (RELEASE, "    files[MANIFEST] = canonical(manifest)\n", "    files[MANIFEST] = indented(manifest)\n"),
        (RELEASE, "if not holds(ledger, canonical(manifest)):\n", "if not holds(ledger, indented(manifest)):\n"),
        (RELEASE, "(store, ledger, canonical(manifest))\n", "(store, ledger, indented(manifest))\n"),
        (RELEASE, "def digest(body):\n", "def indented(value):\n"
         "    return json.dumps(value, sort_keys=True, indent=1).encode()\n\n\ndef digest(body):\n")],
    "a longer manifest": [(RELEASE, 'return {"window": window,', 'return {"format": 1, "window": window,')],
    "a pointer with the time": [
        (RELEASE, '"withdrew": withdrew}', '"withdrew": withdrew, "at": os.times().elapsed}'),
        (RELEASE, "POINTER, canonical(sealed(pointer)))", "POINTER, json.dumps(sealed(pointer), indent=1).encode())")],
    "the changed table beside the changed ledger": [(RELEASE, f"    accepted = {ACCEPTED}\n", BOTH_NAMED)],
    "words of every kind": [(
        RELEASE, APPROVED, '    report("approved", step="x", phase="x", actor="x", event="x", case=9, seconds=0.5, '
        'passed=True, place=store, share=float("nan"))\n')],
    "a named temporary file": [(RELEASE, REPLACED, NAMED)],
    "a look at the kept artifact before its number": [(RELEASE, NUMBER, ARTIFACT_FIRST)],
    "modes and times that are set each time": [
        (RELEASE, AGAIN, "        protect(folder)\n" + AGAIN), (RELEASE, MOVED, MOVED + "    protect(folder)\n"),
        (RELEASE, "def describe(window, files):\n", PROTECTED)],
    "a pointer that becomes read-only in its place": [
        (RELEASE, SWITCH, SWITCH + '    os.chmod(store / "served" / POINTER, 0o444)\n')],
    "a link that is moved out of the way": [(
        RELEASE, UNLINKED + MOVED, ASIDE + MOVED + "    if os.path.lexists(aside):\n        remove(aside)\n")],
    "a pointer that is writable only while it changes": [(
        RELEASE, SWITCH, '    place = store / "served" / POINTER\n    if place.exists():\n        place.chmod(0o644)\n'
        + SWITCH + "    place.chmod(0o444)\n")],
    "a list of all releases that were withdrawn": [
        (RELEASE, '"withdrew": withdrew}', '"withdrew": withdrew,\n               "withdrawn": [*(current or {}).get('
         '"withdrawn", []), *([withdrew] if withdrew else [])]}'),
        (RELEASE, NUMBER, LONG_AGO + NUMBER)],
}

# Harmless changes at different places are tried together. If a check wrongly complains about one, it still does.
for one, other in (("read-only files", "a longer manifest"),
                   ("folders that may be there already", "a manifest with an indent"),
                   ("another order of the files", "a refusal with many numbers"),
                   ("files that get their mode while they are open", "no words of its own"),
                   ("other names in staging", "one name in staging for all tables"),
                   ("a slow disk", "a write that cleans up after itself"),
                   ("small writes", "a new name in staging for each process"),
                   ("invented words", "random names in staging"),
                   ("a refusal without words, and its names in another order", "a pointer with the time"),
                   ("the changed table beside the changed ledger", "words of every kind"),
                   ("a named temporary file", "a look at the kept artifact before its number"),
                   ("modes and times that are set each time", "a pointer that becomes read-only in its place"),
                   ("a link that is moved out of the way", "a pointer that is writable only while it changes")):
    HARMLESS[f"{one}, and {other}"] = [*HARMLESS.pop(one), *HARMLESS.pop(other)]


def edited(edits):
    files = project_files()
    for file, old, new in edits:
        if files[file].count(old.encode()) != 1:
            raise AssertionError(f"The program does not hold this once: {old!r}")
        files[file] = files[file].replace(old.encode(), new.encode())
    return files


def assess(programs):
    """Perform the plan of each program, and return what each check finds. Every request runs on its own.

    "unfounded" holds the rows of a correct program that validate_evidence() would refuse.
    """
    def judge(name, request, files):
        evidence = checks.unpack(record({name: [request]}, files))
        run = evidence[name][0]
        unfounded = [*recorded.unfounded(checks.settings_of(request), run["datasets"])] if name != "warehouse" else []
        return {**checks.assess(evidence), "unfounded": unfounded}

    with ThreadPoolExecutor(PARALLEL) as pool:
        started = {program: [pool.submit(judge, name, request, files) for name, requests in plan.items()
                             for request in requests] for program, (plan, files) in programs.items()}
    for program, parts in started.items():
        errors = [error for part in parts if (error := part.exception())]
        found = [part.result() for part in parts if not part.exception()]
        yield program, errors, {name: [problem for problems in found for problem in problems[name]]
                                for name in (*(check.__name__ for check in checks.CHECKS), "unfounded")}


@slow
class ChecksTest(LocalCase):
    def test_the_program_passes_wherever_a_broken_one_is_noticed(self):
        plan = {}
        for _, part, _ in BROKEN.values():
            for name, requests in part.items():
                plan.setdefault(name, []).extend(request for request in requests if request not in plan.get(name, []))
        for _, errors, problems in assess({"the program": (plan, None)}):
            self.assertEqual((errors, [*filter(None, problems.values())]), ([], []))

    def test_every_broken_program_is_noticed_by_its_check(self):
        self.assertGreaterEqual(len(BROKEN), 167)
        programs = {name: (plan, edited(edits)) for name, (edits, plan, _) in BROKEN.items()}
        for name, errors, problems in assess(programs):
            with self.subTest(program=name):
                self.assertEqual(errors, [])  # A program that cannot finish is noticed too, but not by its check.
                self.assertTrue(problems[BROKEN[name][2].__name__], "The check did not notice.")

    def test_another_correct_program_passes_as_well(self):
        plan = {**POINTER, **ERRORS, **DAMAGED, **RETURNS, **RETRIES, **LOADS,
                "stories": [*checks.PLAN["stories"], {"switch": "copy", "crash": True}]}
        for name, errors, problems in assess({name: (plan, edited(edits)) for name, edits in HARMLESS.items()}):
            with self.subTest(program=name):
                self.assertEqual((errors, [*filter(None, problems.values())]), ([], []))

    def test_other_defaults_do_not_change_the_plan(self):
        files = edited([("parameters.json", '"source_note"', '"last_load", "added": 1')])
        with unittest.mock.patch.object(checks, "project_files", lambda: files):
            settings = checks.settings_of({"crash": True})
        self.assertEqual((settings["window_check"], settings["added"]), ("source_note", 1))


if __name__ == "__main__":
    unittest.main()
