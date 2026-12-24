"""Break the release program in many ways, and require the acceptance check that is meant to notice."""

import unittest
import unittest.mock
from concurrent.futures import ThreadPoolExecutor

from release import acceptance as checks
from release.lab import project_files
from tests.release_support import LocalCase, record

RELEASE, MAIN = "release.py", "main.py"
INCOMPLETE, CHANGED = checks.incomplete_window_is_blocked, checks.changed_artifact_is_blocked
RESTORED, SERVED = checks.previous_artifact_is_restored, checks.served_output_reconciles
KILLS, CHOICE = checks.every_kill_leaves_one_whole_release, checks.every_choice_ends_as_predicted
REPEATED, PREVIOUS = checks.repeated_release_changes_nothing, checks.changed_previous_artifact_is_refused
POINTER, COPY = ({"maps": [request]} for request in checks.PLAN["maps"])


def story(**request):
    return {"stories": [request]}


LATE, TAMPERED = story(missing_loads=True), story(changed_artifact=True)
CUT, EARLIER, PLAIN = story(changed_load=True), story(changed_previous=True), story()
OWN_CHECKS = [  # Edits that leave only the comparison of the files with a manifest.
    ('    if check == "approved_digest" and digest(own) != name:\n', "    if False:\n"),
    ('    if check == "approved_digest" and digest(canonical(found)) != name:\n', "    if False:\n")]
ACCEPTED = 'json.loads(own) if check == "own_manifest" else read_json(store / "approved" / f"{name}.json")'
SWITCH = '    replace(store, store / "served" / POINTER, canonical(pointer))\n'
CLEAN = ('    for path in sorted((store / "staging").rglob("*"), reverse=True):\n'
         "        path.rmdir() if path.is_dir() else path.unlink()\n")
REPAIR = "            if not (folder / file).is_file() or (folder / file).read_bytes() != body:\n"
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
        [(RELEASE, ACCEPTED, "json.loads(own)"), *((RELEASE, *edit) for edit in OWN_CHECKS)], TAMPERED, CHANGED),
    "compares only the number of rows": (
        [(RELEASE, 'if found["files"].get(file) != accepted["files"].get(file)]',
          'if found["files"].get(file, {}).get("rows") != accepted["files"].get(file, {}).get("rows")]'),
         *((RELEASE, *edit) for edit in OWN_CHECKS)], TAMPERED, CHANGED),
    "checks only that the artifact was approved": (
        [(RELEASE, "    if changed:\n", "    if False:\n"), *((RELEASE, *edit) for edit in OWN_CHECKS)],
        TAMPERED, CHANGED),
    "does not name the changed file": (
        [(RELEASE, " has changed: {', '.join(changed)}.", " has changed.")], TAMPERED, CHANGED),
    "does not repair a changed artifact": (
        [(RELEASE, REPAIR, "            if not (folder / file).is_file():\n")], TAMPERED, CHANGED),
    "approves what lies on the disk": (
        [(RELEASE, REPAIR, "            if not (folder / file).is_file():\n"),
         (RELEASE, "        return name, manifest\n    staged",
          "        return name, read_json(folder / MANIFEST)\n    staged"),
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
        [(RELEASE, "    if read_json(ledger) != manifest:\n", "    if True:\n")], PLAIN, REPEATED),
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
        [(RELEASE, ACCEPTED, 'read_json(store / "approved" / f"{name}.json")')],
        story(artifact_check="own_manifest", changed_artifact=True), CHOICE),
    "copies the tables only for a restore": (
        [(RELEASE, '    if switch == "copy":\n', '    if switch == "copy" and withdrew:\n')],
        story(switch="copy"), CHOICE),
    "changes nothing in the artifact": (
        [(MAIN, '        rows[0]["points"] += 1\n', "")], TAMPERED, CHANGED),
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


class ChecksTest(LocalCase):
    def test_the_program_passes_wherever_a_broken_one_is_noticed(self):
        plan = {"stories": [], "maps": []}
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
        plan = {**POINTER, "stories": [*checks.PLAN["stories"], {"switch": "copy", "crash": True}]}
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
