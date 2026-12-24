"""Break the release program in many ways, and require the acceptance check that is meant to notice."""

import unittest
import unittest.mock
from concurrent.futures import ThreadPoolExecutor

from release import acceptance as checks
from release.lab import project_files
from tests.release_support import LocalCase, record, slow

RELEASE, MAIN = "release.py", "main.py"
INCOMPLETE, CHANGED = checks.incomplete_window_is_blocked, checks.changed_artifact_is_blocked
RESTORED, SERVED = checks.previous_artifact_is_restored, checks.served_output_reconciles
KILLS, CHOICE = checks.every_kill_leaves_one_whole_release, checks.every_choice_ends_as_predicted
REPEATED, PREVIOUS = checks.repeated_release_changes_nothing, checks.changed_previous_artifact_is_refused
DAMAGED = {"damages": checks.PLAN["damages"]}
POINTER, COPY = ({"maps": [request]} for request in checks.PLAN["maps"])


def story(**request):
    return {"stories": [request]}


LATE, TAMPERED = story(missing_loads=True), story(changed_artifact=True)
CUT, EARLIER, PLAIN = story(changed_load=True), story(changed_previous=True), story()
OWN_CHECKS = [  # Edits that leave only the comparison of the files with a manifest.
    ('    if check == "approved_digest" and digest(own) != name:\n', "    if False:\n"),
    ("    if manifest is not None and digest(canonical(manifest)) != name:\n", "    if False:\n")]
ACCEPTED = 'read_json(folder / MANIFEST) if check == "own_manifest" else read_ledger(store, name)'
OWN = "read_json(folder / MANIFEST)"
COMPARED = "if found.get(file) != wanted.get(file)}"
SWITCH = '    replace(store, store / "served" / POINTER, canonical(pointer))\n'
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
    replace(store, store / "served" / POINTER, canonical({"release": current["release"] + 1, "window": window,
            "digest": name, "previous": entry(current), "withdrew": withdraw}))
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

# Each entry: what the program does wrong, the edits, the part of the plan that shows it and the check that must notice.
BROKEN = {
    "does not look for missing loads": (
        [(RELEASE, "    if missing or changed:\n", "    if changed:\n")], LATE, INCOMPLETE),
    "does not compare the pages with the note": (
        [(RELEASE, "    if missing or changed:\n", "    if missing:\n")], CUT, INCOMPLETE),
    "counts the loads instead of comparing them": (
        [(RELEASE, "    if missing or changed:\n", '    if len(pages) < len(note["loads"]):\n')], LATE, INCOMPLETE),
    "does not name the missing loads": (
        [(RELEASE, "Missing loads: {', '.join(missing) or 'none'}. ", "")], LATE, INCOMPLETE),
    "does not name the changed load": (
        [(RELEASE, "Changed loads: {', '.join(changed) or 'none'}.", "")], CUT, INCOMPLETE),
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
        [(RELEASE, "{', '.join(sorted(changed))}.", "something.")], TAMPERED, CHANGED),
    "does not repair a changed artifact": (
        [(RELEASE, REPAIR, "            if not (folder / file).is_file():\n")], TAMPERED, CHANGED),
    "approves what lies on the disk": (
        [(RELEASE, REPAIR, "            if not (folder / file).is_file():\n"),
         (RELEASE, "        return name, manifest\n    if folder.exists",
          "        return name, read_json(folder / MANIFEST)\n    if folder.exists"),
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
        [(RELEASE, SWITCH, '    write(store / "served" / POINTER, canonical(pointer))\n')], POINTER, KILLS),
    "removes the pointer before it writes the new one": (
        [(RELEASE, SWITCH, '    (store / "served" / POINTER).unlink(missing_ok=True)\n' + SWITCH)], POINTER, KILLS),
    "switches first and checks afterwards": (
        [(RELEASE, CHECK, '    window = read_json(store / "artifacts" / name / MANIFEST)["window"]\n'
          '    early = {"release": 9, "window": window, "digest": name, "previous": None, "withdrew": None}\n'
          '    replace(store, store / "served" / POINTER, canonical(early))\n' + CHECK)], TAMPERED, CHANGED),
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
    "reads only the table of the awards again": (
        [(RELEASE, COMPARED, "if file == 'fct_award.jsonl' " + COMPARED[2:].replace("found", "and found", 1))],
        DAMAGED, CHANGED),
    "does not look for additional folders": ([(RELEASE, "changed = strange |", "changed = set() |")], DAMAGED, CHANGED),
    "stumbles over a damaged ledger": (
        [(RELEASE, "    except Refused:\n        manifest = \"damaged\"\n",
          "    except Refused:\n        raise ValueError from None\n")], DAMAGED, CHANGED),
    "does not repair the ledger": (
        [(RELEASE, "    if not holds(ledger, canonical(manifest)):\n", "    if not ledger.exists():\n")],
        DAMAGED, CHANGED),
    "does not look at a served artifact again": (
        [(RELEASE, "        check_artifact(store, artifact, artifact_check)\n", "")], DAMAGED, CHANGED),
    "does not look at a restored artifact again": (
        [(RELEASE, '        check_artifact(store, current["digest"], artifact_check)\n', "")], DAMAGED, PREVIOUS),
    "restores first and checks afterwards": ([(RELEASE, RESTORED_NOW, EARLY + RESTORED_NOW)], EARLIER, PREVIOUS),
    "restores each damaged artifact for a moment": (
        [(RELEASE, RESTORED_NOW, EARLY + RESTORED_NOW)], DAMAGED, PREVIOUS),
    "approves an incomplete window before it refuses": (
        [(RELEASE, CLOSE, ""), (RELEASE, APPROVED, APPROVED + CLOSE)], LATE, INCOMPLETE),
    "lets a late command take the readers back": (
        [(RELEASE, "    if number != after:\n", "    if False:\n")], DAMAGED, REPEATED),
    "approves tables that contradict each other": (
        [(RELEASE, "    if problems := test(tables):\n", "    if problems := []:\n")], DAMAGED, SERVED),
    "releases nothing after a restore": (
        [(RELEASE, PUBLISHED, '    if current and current["withdrew"]:\n        raise Refused("No.")\n' + PUBLISHED)],
        DAMAGED, RESTORED),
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
    "tries only one kind of damage": (
        [(MAIN, "        for kind in DAMAGES:\n", "        for kind in DAMAGES[-1:]:\n")], DAMAGED, CHANGED),
    "does not damage the artifact that it repairs": (
        [(MAIN, '            calm.damage(artifact, "team_points")\n', ""),
         (MAIN, '            calm.damage(artifact, "fitting")\n', "")],
        POINTER, KILLS),
    "lets every load arrive in time": (
        [(MAIN, "        here = SECOND - LATE if faults", "        here = SECOND if faults")], LATE, INCOMPLETE),
    "leaves out the kill at the end": (
        [(MAIN, '                points.append((len(changes) + 1, None, "end", []))\n', "")], POINTER, KILLS),
    "never cuts off a write": (
        [(MAIN, "for half in (None, sizes.get(entry[\"number\"], 0) // 2) if half != 0]", "for half in (None,)]")],
        POINTER, KILLS),
    "hides the kills that show a mixture": (
        [(MAIN, "        killed, last = run.seen[-1], run.changes()[-1]\n",
          "        killed, last = {**run.seen[-1], 'content': Store(begin).look()['content']}, run.changes()[-1]\n")],
        COPY, KILLS),
}
HARMLESS = {
    "a slow disk": [(RELEASE, "        file.write(body)\n",
                     "        import time\n        time.sleep(0.01)\n        file.write(body)\n"
                     "        time.sleep(0.01)\n")],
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
        '    import tempfile\n    handle, staged = tempfile.mkstemp(dir=store / "staging")\n    os.close(handle)\n')],
    "a refusal with a count": [(
        RELEASE, "is incomplete. Missing loads:",
        'is incomplete: {len(missing)} of {len(note["loads"])} loads are missing. Missing loads:')],
    "a refusal with the range of the window": [(
        RELEASE, "is incomplete. Missing loads:",
        '(loads {note["loads"][0]["load"]} to {note["loads"][-1]["load"]}) is incomplete. Missing loads:')],
    "a longer manifest": [(RELEASE, 'return {"window": window,', 'return {"format": 1, "window": window,')],
    "a pointer with the time": [(RELEASE, '"withdrew": withdrew}', '"withdrew": withdrew, "at": os.times().elapsed}')],
    "other words for a refusal": [(RELEASE, "is incomplete. Missing loads:", "must wait. These never came:")],
}


def edited(edits):
    files = project_files()
    for file, old, new in edits:
        if files[file].count(old.encode()) != 1:
            raise AssertionError(f"The program does not hold this once: {old!r}")
        files[file] = files[file].replace(old.encode(), new.encode())
    return files


def assess(plan, files=None):
    return checks.assess(checks.unpack(record(plan, files)))


@slow
class ChecksTest(LocalCase):
    def test_the_program_passes_wherever_a_broken_one_is_noticed(self):
        plan = {"stories": [], "maps": [], "damages": []}
        for _, part, _ in BROKEN.values():
            for name, requests in part.items():
                plan[name].extend(request for request in requests if request not in plan[name])
        self.assertEqual({name: found for name, found in assess(plan).items() if found}, {})

    def test_every_broken_program_is_noticed_by_its_check(self):
        def judge(name):
            edits, plan, check = BROKEN[name]
            try:
                return assess(plan, edited(edits))[check.__name__]
            except RuntimeError as error:
                return error  # A program that cannot finish is noticed too, but not by its check.

        self.assertGreaterEqual(len(BROKEN), 25)
        with ThreadPoolExecutor(4) as pool:
            for name, found in {name: pool.submit(judge, name) for name in BROKEN}.items():
                with self.subTest(program=name):
                    self.assertNotIsInstance(found.result(), RuntimeError)
                    self.assertTrue(found.result(), "The check did not notice.")

    def test_another_correct_program_passes_as_well(self):
        plan = {**POINTER, **DAMAGED, "stories": [*checks.PLAN["stories"], {"switch": "copy", "crash": True}]}
        with ThreadPoolExecutor(4) as pool:
            started = {name: pool.submit(assess, plan, edited(edits)) for name, edits in HARMLESS.items()}
            for name, found in started.items():
                with self.subTest(program=name):
                    self.assertEqual({check: problems for check, problems in found.result().items() if problems}, {})

    def test_other_defaults_do_not_change_the_plan(self):
        files = edited([("parameters.json", '"source_note"', '"last_load", "added": 1')])
        with unittest.mock.patch.object(checks, "project_files", lambda: files):
            settings = checks.settings_of({"crash": True})
        self.assertEqual((settings["window_check"], settings["added"]), ("source_note", 1))


if __name__ == "__main__":
    unittest.main()
