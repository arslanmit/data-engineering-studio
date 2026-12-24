"""Check manifests, snapshots, isolation and crash recovery on disk."""

import json
import os
import shutil
import stat
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.workspace_support import DONE, ROWS, RUNTIME, StoreCase, complete, guest, message, output
from workspace_runner import container, runs, store
from workspace_runner.lab import fixture_files, parameters_file
from workspace_runner.manifest import check_names, check_parameters, new_run_id, rows_digest, safe_path, validate
from workspace_runner.store import DEFAULT_LIMITS, Busy, Damaged, Workspace


class ManifestTest(StoreCase):
    def test_records_reproducibility_facts_and_nothing_else(self):
        with patch.dict(os.environ, {"STUDIO_API_TOKEN": "private-value"}):
            attempt = self.run_guest()
        manifest = attempt["manifest"]
        self.assertEqual(manifest["status"], "succeeded", attempt)
        self.assertEqual(manifest["seed"], 42)
        self.assertEqual(manifest["dependencies"]["python"], "3.12.0")
        self.assertEqual(manifest["output"]["digest"], rows_digest({"awards": ROWS}))
        stored = "".join(p.read_text() for p in self.root.rglob("*.json"))
        self.assertNotIn("private-value", stored)
        self.assertNotIn(str(self.root), stored)
        for change in ({"environment": {}}, {"status": "failed"}, {"seed": -1}, {"manifest_version": 2},
                       {"parameters": {"api_token": "value"}}, {"parameters": {"note": "a b"}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate({**manifest, **change})

    def test_refuses_credentials_but_not_similar_words(self):
        for name in ("author", "co_authors", "authority_id"):
            self.assertEqual(check_parameters({name: "ada"}), {name: "ada"})
        for name in ("auth", "basic_auth", "oauth_client", "authorization", "authorisation", "authentication",
                     "api_token", "password", "client_secret", "private_key", "apikey"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "credentials"):
                check_parameters({name: "ada"})

    def test_sorted_digest_ignores_layout_but_keeps_duplicates(self):
        first, second = ROWS
        self.assertEqual(rows_digest({"awards": [first, second]}), rows_digest({"awards": [second, first]}))
        self.assertNotEqual(rows_digest({"awards": ROWS}), rows_digest({"awards": [*ROWS, first]}))
        self.assertNotEqual(rows_digest({"awards": ROWS}), rows_digest({"other": ROWS}))

    def test_rejects_paths_outside_a_project(self):
        for path in ("../project-b/source/main.py", "/etc/passwd", "a//b", "a/./b", ".env", "a\\b", "a\nb", "", None):
            with self.subTest(path=path), self.assertRaises(ValueError):
                safe_path(path)

    def test_path_errors_name_the_broken_rule(self):
        part = "part-00000-0d9c3e4c-6b1f-4a43-9b53-0a4f1f7b8a11-c000.snappy.parquet"
        self.assertEqual(safe_path(f"input/{part}"), ["input", part])
        for path, rule in (("input/" + "x" * 129, "128 characters"), ("a/b/c/d/e/f/g", "six levels"),
                           ("a/" + "x" * 100 + "/" + "y" * 100, "200 characters"), ("my file", "letters, digits")):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, rule):
                safe_path(path)

    def test_rejects_names_that_collide_on_some_file_systems(self):
        check_names(["a/x.jsonl", "a/y.jsonl", "b/x.jsonl"])
        for names in (["a/x", "a/X"], ["a/x", "A/y"], ["a/x", "a/x/y"], ["a/x/y", "a/x"]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                check_names(names)


class SnapshotTest(StoreCase):
    def test_restore_returns_exact_files_and_repeats_the_result(self):
        first = self.run_guest()["manifest"]
        original = self.project.files()
        self.project.write("parameters.json", parameters_file(1, dedupe_key="none"))
        self.project.write("extra/module.py", b"VALUE = 1\n")
        replaced = self.project.files()
        kept = self.project.path / self.project.restore(first["run_id"])
        self.assertEqual(self.project.files(), original)
        self.assertEqual({name: (kept / name).read_bytes() for name in replaced}, replaced)
        second = self.run_guest(complete(rows=ROWS[::-1]))["manifest"]
        self.assertEqual(second["output"]["digest"], first["output"]["digest"])
        self.assertNotEqual(second["output"]["files"], first["output"]["files"])
        self.assertEqual(second["input"], first["input"])
        self.assertEqual(self.project.current(), second["run_id"])
        self.assertEqual(self.project.snapshot(first["run_id"])[0], first)

    def test_stop_during_the_removal_keeps_a_damaged_record(self):
        self.crash_before_commit()
        path = next((self.project.path / "runs").glob("*.json"))
        path.write_text("{")
        self.crash("project.recover(stop)")  # The host stops while Docker removes the containers.
        asked = []

        def remove(store_id, run_ids):
            asked.extend(run_ids)
            return set(run_ids)

        # The engine did not answer, or it found nothing while a surviving client may still create the container.
        for answer in (None, set()):
            with self.subTest(answer=answer):
                self.assertEqual(self.project.recover(lambda *arguments: answer), [])
                self.assertEqual(self.project.unconfirmed(), [path.stem])
        self.assertEqual(self.project.recover(remove), [(path.stem, "damaged")])
        self.assertEqual((asked, self.project.unconfirmed()), ([path.stem], []))
        self.assertTrue(path.with_suffix(".damaged").exists())
        # Another process can set the record aside between the listing and the reading.
        with patch.object(store.Project, "_records", lambda project: [path]):
            self.assertEqual(self.project.unconfirmed(), [])

    def test_old_unreadable_records_do_not_need_a_container(self):
        names = ["run-20260101T000000000000Z-0123abcd", "run-99999999T999999999999Z-0123abcd"]
        for name in names:
            (self.project.path / "runs" / f"{name}.json").write_text("{")
        self.assertEqual(sorted(self.project.recover(lambda *arguments: set())), [(name, "damaged") for name in names])
        self.assertEqual(self.project.runs(), [])

    def test_unsuccessful_runs_keep_the_previous_snapshot(self):
        before = self.run_guest()["manifest"]["run_id"]
        opened = [RUNTIME, *output()[:2]]
        cases = {
            "timed_out": (opened, container.Outcome("timed_out")),
            "failed": (opened, container.Outcome("exited", 0)),
        }
        for status, (lines, outcome) in cases.items():
            with self.subTest(status=status):
                attempt = self.run_guest(lines, outcome)
                self.assertEqual(attempt["manifest"]["status"], status)
                self.assertIsNone(attempt["manifest"]["output"])
                self.assertEqual(self.project.current(), before)
        self.assertEqual(self.run_guest(None, container.Outcome("exited", 3))["manifest"]["status"], "failed")
        self.assertEqual(self.run_guest([], container.Outcome("unavailable"))["manifest"]["status"], "failed")
        for outcome in (container.Outcome("unavailable"), container.Outcome("exited", 130)):
            cancel = runs.Cancellation()

            def stopped_while_running(*arguments):
                cancel.set()
                return outcome

            attempt = runs.execute(self.project, cancel=cancel, runner=stopped_while_running)
            self.assertEqual((attempt["manifest"]["status"], attempt["reason"]), ("cancelled", None))
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(len(self.project.runs()), 7)
        self.assertEqual([r["manifest"]["status"] for r in self.project.runs(limit=2)], ["cancelled", "cancelled"])
        self.assertEqual(len(list((self.project.path / "snapshots").iterdir())), 1)

    def test_cancel_in_an_open_file_keeps_readers_on_the_complete_snapshot(self):
        before = self.run_guest()["manifest"]["run_id"]
        cancel, seen = runs.Cancellation(), []

        def observe(progress):
            if progress["staged_rows"] == 1 and not cancel.is_set():
                partial = next(self.project.path.glob("staging/*/output/awards/*.jsonl"))
                seen.append((progress["open_file"], partial.read_text().count("\n"), self.project.snapshot()[2]))
                cancel.set()

        attempt = self.run_guest(cancel=cancel, observer=observe)
        self.assertEqual(attempt["manifest"]["status"], "cancelled")
        self.assertEqual(seen, [("awards/part-00000.jsonl", 1, {"awards": ROWS})])
        self.assertEqual(self.project.current(), before)
        self.assertEqual(self.leftovers(), [])

    def test_changed_bytes_are_never_returned(self):
        for name in ("output/awards/part-00000.jsonl", "source/main.py", "source/parameters.json", "manifest.json"):
            with self.subTest(name=name):
                run_id = self.run_guest()["manifest"]["run_id"]
                path = self.project.path / "snapshots" / run_id / name
                path.write_bytes(path.read_bytes().replace(b"8", b"9").replace(b"seed", b"sead") + b" ")
                if name == "manifest.json":
                    path.write_bytes(b"{}")
                with self.assertRaises(Damaged):
                    self.project.snapshot()
                with self.assertRaises(Damaged):
                    self.project.restore(run_id)

    def test_rejects_invalid_guest_messages(self):
        begin, row, _, end = output()
        nested = message(op="begin", path="awards/part-00000.jsonl/x.jsonl")
        cases = {
            "traversal": [RUNTIME, message(op="begin", path="../escape.jsonl")],
            "missing runtime": [begin], "second runtime": [RUNTIME, RUNTIME],
            "wrong count": [RUNTIME, begin, row, end], "early finish": [RUNTIME, begin, DONE],
            "no output": [RUNTIME, DONE], "not a number": [RUNTIME, begin, row.replace(b"8", b"NaN")],
            "text": [b"hello"], "array": [b"[]"], "unknown": [RUNTIME, message(op="publish")],
            "after done": [*complete(), begin], "same file": [RUNTIME, *output(), begin],
            "letter case": [RUNTIME, *output(), message(op="begin", path="awards/PART-00000.jsonl")],
            "file as folder": [RUNTIME, *output(), nested],
        }
        for name, lines in cases.items():
            with self.subTest(name=name):
                attempt = self.run_guest(lines)
                self.assertEqual(attempt["manifest"]["status"], "failed")
                self.assertIn("Invalid output message", attempt["reason"])
        self.assertIsNone(self.project.current())
        self.assertEqual(self.leftovers(), [])
        self.assertFalse((self.root / "escape.jsonl").exists())

    def test_limits_are_named_in_the_reason(self):
        path = "awards/part-00000.jsonl"
        begin, small, *_ = output()
        large = message(op="row", path=path, row={"x": "y" * 60000})
        files = [line for index in range(33) for line in output(f"awards/part-{index:05}.jsonl")]
        cases = {"32 files": files, "10000 rows": [begin, *[small] * 10001], "1048576 bytes": [begin, *[large] * 20]}
        for limit, lines in cases.items():
            with self.subTest(limit=limit):
                attempt = self.run_guest([RUNTIME, *lines])
                self.assertEqual(attempt["manifest"]["status"], "failed")
                self.assertRegex(attempt["reason"], f"^A run may write at most .*{limit}")

    def test_failed_publication_is_rolled_back(self):
        before = self.run_guest()["manifest"]["run_id"]
        with patch("workspace_runner.store.Project._commit", side_effect=OSError("/private/path")):
            attempt = self.run_guest()
        self.assertEqual(attempt["manifest"]["status"], "failed")
        self.assertEqual(attempt["reason"], "Workspace storage failed.")
        self.assertEqual(self.project.current(), before)
        self.assertEqual([p.name for p in (self.project.path / "snapshots").iterdir()], [before])


class WorkingFilesTest(StoreCase):
    def test_hidden_files_caches_and_editor_backups_are_ignored(self):
        expected = self.project.files()
        source = self.project.path / "source"
        for name in (".DS_Store", ".parameters.json.swp", ".git/config", "__pycache__/main.pyc", "input/.DS_Store",
                     "parameters.json~", "#parameters.json#"):
            (source / name).parent.mkdir(exist_ok=True)
            (source / name).write_bytes(b"\xff\x00")
        (self.project.path / "staging" / ".DS_Store").write_bytes(b"\xff")
        run_id = self.run_guest()["manifest"]["run_id"]
        snapshot = self.project.path / "snapshots" / run_id
        (snapshot / "output" / ".DS_Store").write_bytes(b"\xff")
        self.assertEqual(self.project.files(), expected)
        self.assertEqual(self.project.snapshot()[1], expected)
        self.assertFalse((snapshot / "source" / ".DS_Store").exists())
        (source / "main copy.py").touch()
        with self.assertRaisesRegex(ValueError, "Unsupported file name: 'main copy.py'"):
            self.run_guest()

    def test_repeated_restores_lose_nothing(self):
        run_id = self.run_guest()["manifest"]["run_id"]
        source = self.project.path / "source"
        (source / ".git").mkdir()
        (source / ".git" / "config").write_text("history")
        (source / "input" / ".notes").write_text("nested")
        versions = [b"first = 1\n", b"second = 2\n", b"third = 3\n"]
        for body in versions:
            self.project.write("main.py", body)
            self.project.restore(run_id)
        kept = sorted(self.project.path.glob("source.replaced-*"))
        self.assertEqual([(folder / "main.py").read_bytes() for folder in kept], versions)
        self.assertEqual((source / ".git" / "config").read_text(), "history")
        self.assertEqual((kept[0] / "input" / ".notes").read_text(), "nested")

    def test_deleted_working_files_can_only_come_back_through_a_restore(self):
        run_id = self.run_guest()["manifest"]["run_id"]
        original, source = self.project.files(), self.project.path / "source"
        self.project.write("main.py", b"replaced = True\n")
        self.project.restore(run_id)
        shutil.rmtree(source)
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "source folder is missing"):
                self.run_guest()
        self.assertIsNone(self.project.restore(run_id))
        self.assertEqual(self.project.files(), original)
        outside = self.root / "outside"
        source.rename(outside)
        (outside / ".hidden").touch()
        source.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "source folder is missing"):
            self.run_guest()
        self.project.restore(run_id)
        self.assertEqual(self.project.files(), original)
        self.assertTrue((outside / ".hidden").exists())

    def test_protected_files_block_neither_restores_nor_runs(self):
        run_id = self.run_guest()["manifest"]["run_id"]
        repository = self.project.path / "source" / ".git"
        repository.mkdir()
        (repository / "config").write_text("history")
        repository.chmod(0o500)
        folders = [self.project.path / "staging" / "stuck"]
        folders[0].mkdir()
        (folders[0] / "file").touch()
        folders[0].chmod(0o500)
        self.addCleanup(lambda: [folder.chmod(0o700) for folder in folders if folder.exists()])
        for _ in range(3):
            source = self.project.path / "source"
            for folder in (source / "input", source):
                folder.chmod(0o500)
            kept = self.project.path / self.project.restore(run_id)
            folders += [kept, kept / "input", repository]
            self.assertEqual((repository / "config").read_text(), "history")
            self.assertEqual([stat.S_IMODE(folder.stat().st_mode) for folder in (kept, repository)], [0o500] * 2)
            self.assertEqual(self.run_guest()["manifest"]["status"], "succeeded")
        self.assertEqual(self.project.recover(container.remove), [])

    def test_failed_restore_leaves_everything_in_place(self):
        run_id = self.run_guest()["manifest"]["run_id"]
        source, rename = self.project.path / "source", Path.rename
        for name in (".first", ".locked", ".third"):
            (source / name).write_text(name)
        self.project.write("main.py", b"unsaved = True\n")
        before = sorted(source.rglob("*"))

        def refuse(path, target):
            if path.name == ".locked":
                raise PermissionError(1, "Operation not permitted", str(path))
            return rename(path, target)

        for _ in range(2):
            with patch.object(Path, "rename", refuse):
                with self.assertRaisesRegex(ValueError, r"\.locked .* cannot be moved"):
                    self.project.restore(run_id)
        self.assertEqual(sorted(source.rglob("*")), before)
        self.assertEqual(self.project.read("main.py"), b"unsaved = True\n")
        self.assertEqual([path.name for path in self.project.path.glob("source.*")], [])
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(self.run_guest()["manifest"]["status"], "succeeded")

    def test_stopped_restore_keeps_a_hidden_file_that_was_created_again(self):
        fresh = self.project.path / "source.next"
        for folder, body in ((fresh, "older"), (self.project.path / "source", "newer")):
            folder.mkdir(exist_ok=True)
            (folder / ".notes").write_text(body)
        self.project.recover(container.remove)
        kept = next(self.project.path.glob("source.replaced-*"))
        self.assertEqual(((kept / ".notes").read_text(), fresh.exists()), ("older", False))
        self.assertEqual((self.project.path / "source" / ".notes").read_text(), "newer")

    def test_restore_needs_an_explicit_snapshot(self):
        self.run_guest()
        self.project.write("main.py", b"unsaved = True\n")
        for value in ("", None, 0, False, [], {}, new_run_id()):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "No such snapshot|does not exist"):
                self.project.restore(value)
        self.assertEqual(self.project.read("main.py"), b"unsaved = True\n")

    def test_readers_see_one_version_during_writes_and_restores(self):
        first = self.run_guest()["manifest"]["run_id"]
        original = self.project.files()
        changed = {**original, "parameters.json": parameters_file(7, dedupe_key="none")}
        stop, problems, reads = threading.Event(), [], []

        def read():
            while not stop.is_set():
                try:
                    reads.append(self.project.files() in (original, changed))
                except (OSError, ValueError) as error:
                    problems.append(repr(error))

        readers = [threading.Thread(target=read) for _ in range(2)]
        for reader in readers:
            reader.start()
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            self.project.write("parameters.json", changed["parameters.json"])
            self.project.restore(first)
        stop.set()
        for reader in readers:
            reader.join()
        self.assertEqual(problems[:3], [])
        self.assertGreater(len(reads), 20)
        self.assertTrue(all(reads))

    def test_binary_input_and_invalid_parameters(self):
        self.project.write("input/table.parquet", b"PAR1\xff\x00")
        self.assertEqual(self.run_guest()["manifest"]["status"], "succeeded")
        self.assertEqual(self.project.snapshot()[1]["input/table.parquet"], b"PAR1\xff\x00")
        self.project.write("parameters.json", b"{")
        with self.assertRaisesRegex(ValueError, "parameters.json"):
            self.run_guest()
        for name in ("input", "main.py/x", "MAIN.py"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.project.write(name, b"")


class IsolationTest(StoreCase):
    def test_projects_have_separate_files_and_histories(self):
        other = self.workspace.create("project-b", {**fixture_files(), "input/private.txt": b"b only"})
        self.run_guest()
        self.assertIsNone(other.current())
        self.assertEqual(other.runs(), [])
        with self.assertRaises(ValueError):
            self.project.read("../../project-b/source/input/private.txt")
        (self.project.path / "source" / "link").symlink_to(other.path / "source")
        with self.assertRaises(ValueError):
            self.project.read("link/input/private.txt")
        with self.assertRaises(ValueError):
            self.run_guest()
        for name in ("../project-b", "Project", "", None):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.workspace.project(name)
        with self.assertRaises(ValueError):
            self.workspace.create("project-b", fixture_files())

    def test_one_writer_per_project(self):
        other = self.workspace.create("project-b", fixture_files())
        with self.project.lock():
            with self.assertRaises(Busy):
                self.run_guest()
            with self.assertRaises(Busy):
                self.project.write("main.py", b"")
            self.assertEqual(runs.execute(other, runner=guest())["manifest"]["status"], "succeeded")

    def test_released_locks_ignore_copies_in_a_starting_child(self):
        copies, flock = [], store.fcntl.flock

        def copying(handle, mode):
            # Between fork and exec, a child process holds a copy of every open handle.
            copies.append(os.dup(handle.fileno()))
            flock(handle, mode)

        self.addCleanup(lambda: [os.close(copy) for copy in copies])
        with patch.object(store.fcntl, "flock", copying):
            self.project.write("main.py", b"first = 1\n")
        self.project.write("main.py", b"second = 2\n")

    def test_creation_removes_only_its_own_unfinished_folders(self):
        others = [self.root / name for name in ("building", "projects/building", "projects/.building-notes")]
        for folder in others:
            folder.mkdir()
            (folder / "plan.txt").write_text("keep")
        self.crash("""
            with patch.object(store, "write_new", stop):
                project.workspace.create("project-b", {"main.py": b""})
        """)
        unfinished = lambda: [p for p in (self.root / "projects").iterdir() if store.BUILDING.fullmatch(p.name)]
        self.assertEqual(len(unfinished()), 1)
        self.workspace.create("project-b", fixture_files())
        self.assertEqual(unfinished(), [])
        self.assertEqual([(folder / "plan.txt").read_text() for folder in others], ["keep"] * 3)

    def test_deleted_folders_come_back(self):
        for name in store.FOLDERS:
            with self.subTest(name=name):
                self.run_guest()
                shutil.rmtree(self.project.path / name)
                self.project = self.workspace.project("project-a")
                self.assertEqual(self.run_guest()["manifest"]["status"], "succeeded")
                self.assertEqual(self.project.snapshot()[2], {"awards": ROWS})

    def test_snapshots_deleted_after_a_crash_do_not_block_the_project(self):
        self.crash("""
            commit = store.Project._commit
            with patch.object(store.Project, "_commit", lambda *a: (commit(*a), os._exit(9))):
                runs.execute(project, runner=guest())
        """)
        shutil.rmtree(self.project.path / "snapshots")
        self.project = self.workspace.project("project-a")
        self.assertEqual(self.run_guest()["manifest"]["status"], "succeeded")
        self.assertEqual([entry["manifest"]["status"] for entry in self.project.runs()], ["succeeded", "interrupted"])

    def test_deleted_settings_come_back_with_the_defaults(self):
        self.project.set_limits({**DEFAULT_LIMITS, "memory_mb": 128})
        run_id = self.run_guest()["manifest"]["run_id"]
        self.project.write("main.py", b"edited = True\n")
        for options in ({}, {"files": fixture_files(), "exist_ok": True}):
            (self.project.path / "project.json").unlink()
            project = (self.workspace.create if options else self.workspace.project)("project-a", **options)
            self.assertEqual((project.limits, project.current()), (DEFAULT_LIMITS, run_id))
            self.assertEqual((project.read("main.py"), len(project.runs())), (b"edited = True\n", 1))
        (self.project.path / "project.json").unlink()
        own = {**DEFAULT_LIMITS, "memory_mb": 256}  # An exercise can need more than the defaults.
        self.assertEqual(self.workspace.create("project-a", fixture_files(), own, exist_ok=True).limits, own)

    def test_a_project_holds_a_limited_number_of_files(self):
        files = {f"notes/{number}.txt": b"" for number in range(63)}
        self.assertEqual(len(self.workspace.create("project-full", {**files, "main.py": b""}).files()), 64)
        with self.assertRaisesRegex(ValueError, "Keep a project within 64 files"):
            self.workspace.create("project-larger", {**files, "main.py": b"", "more.txt": b""})

    def test_cleared_project_folder_is_set_aside(self):
        path = self.project.path
        shutil.rmtree(path / "source")
        (path / "project.json").unlink()
        (path / "notes.txt").write_text("keep")
        with self.assertRaisesRegex(ValueError, "exists but is not a project"):
            self.workspace.create("project-a", fixture_files())
        self.assertEqual(self.workspace.create("project-a", fixture_files(), exist_ok=True).files(), fixture_files())
        kept = next(path.parent.glob("project-a.cleared-*"))
        self.assertEqual((kept / "notes.txt").read_text(), "keep")

    def test_link_to_a_project_is_refused_and_kept(self):
        elsewhere = self.root / "elsewhere"
        self.project.path.rename(elsewhere)
        self.project.path.symlink_to(elsewhere)
        with self.assertRaisesRegex(ValueError, "not a project folder"):
            self.workspace.create("project-a", fixture_files(), exist_ok=True)
        self.assertTrue(self.project.path.is_symlink())

    def test_limits_are_per_project_and_bounded(self):
        other = self.workspace.create("project-b", fixture_files(), {**DEFAULT_LIMITS, "timeout_seconds": 2})
        self.assertEqual((self.project.limits["timeout_seconds"], other.limits["timeout_seconds"]), (20, 2))
        path = other.path / "project.json"
        config = json.loads(path.read_text())
        problems = {"memory_mb to a whole number between 64 and 512": {**DEFAULT_LIMITS, "memory_mb": 99999},
                    "pids to a whole number": {**DEFAULT_LIMITS, "pids": True},
                    "exactly these resource limits": {"memory_mb": 96}}
        for problem, limits in problems.items():
            with self.subTest(problem=problem):
                with self.assertRaisesRegex(ValueError, problem):
                    self.project.set_limits(limits)
                path.write_text(json.dumps({**config, "limits": limits}))
                with self.assertRaisesRegex(ValueError, problem):
                    runs.execute(other, runner=guest())
        path.write_text(json.dumps({**config, "limits": {**DEFAULT_LIMITS, "memory_mb": 128}}))
        self.assertEqual(runs.execute(other, runner=guest())["manifest"]["limits"]["memory_mb"], 128)
        for body in ("", "[]", "{}"):
            path.write_text(body)
            with self.assertRaisesRegex(Damaged, "project.json is unreadable. Correct it, or delete it"):
                other.limits

    def test_processes_agree_on_one_workspace_identity(self):
        root, found, write = self.root / "shared", [], store.write_atomic

        def slowly(*arguments):
            time.sleep(0.05)
            write(*arguments)

        threads = [threading.Thread(target=lambda: found.append(Workspace(root).id)) for _ in range(8)]
        with patch.object(store, "write_atomic", slowly):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual((len(found), len(set(found))), (8, 1))


class CrashTest(StoreCase):
    def test_crash_before_commit_keeps_the_old_snapshot(self):
        before = self.run_guest()["manifest"]["run_id"]
        self.crash_before_commit()
        self.assertEqual(self.project.snapshot()[0]["run_id"], before)
        self.assertEqual([status for _, status in self.project.recover(container.remove)], ["interrupted"])
        self.assertEqual([p.name for p in (self.project.path / "snapshots").iterdir()], [before])
        self.assertEqual(self.project.recover(container.remove), [])

    def test_crash_after_commit_keeps_the_new_snapshot(self):
        before = self.run_guest()["manifest"]["run_id"]
        self.crash("""
            commit = store.Project._commit
            with patch.object(store.Project, "_commit", lambda *a: (commit(*a), os._exit(9))):
                runs.execute(project, runner=guest())
        """)
        after = self.project.current()
        self.assertNotEqual(after, before)
        self.assertEqual(self.project.recover(container.remove), [(after, "succeeded")])
        self.assertEqual(self.project.snapshot()[2], {"awards": ROWS})

    def test_next_run_settles_a_crashed_one(self):
        self.crash_before_commit()
        self.assertEqual(self.project.runs()[0]["manifest"]["status"], "running")
        self.assertEqual(self.run_guest()["manifest"]["status"], "succeeded")
        self.assertEqual([r["manifest"]["status"] for r in self.project.runs()], ["succeeded", "interrupted"])
        self.assertEqual(len(list((self.project.path / "snapshots").iterdir())), 1)

    def test_crash_inside_a_file_write_leaves_a_working_project(self):
        original = self.project.files()
        self.crash("""
            with patch("os.replace", stop):
                project.write("parameters.json", b"{}")
        """)
        self.assertEqual(self.project.files(), original)
        source = self.project.path / "source"
        self.assertEqual({p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file()}, set(original))
        self.assertEqual(self.run_guest()["manifest"]["status"], "succeeded")
        self.assertEqual(self.leftovers(), [])

    def test_crash_at_any_step_of_a_restore_leaves_one_complete_version(self):
        run_id = self.run_guest()["manifest"]["run_id"]
        restored = self.project.files()
        edited = {**restored, "main.py": b"edited = True\n"}
        hidden = self.project.path / "source" / ".git" / "config"
        hidden.parent.mkdir()
        hidden.write_text("history")
        for step in range(1, 7):
            with self.subTest(step=step):
                self.project.write("main.py", edited["main.py"])
                program = f"""
                    from pathlib import Path
                    rename, calls = Path.rename, []
                    def limited(self, target):
                        calls.append(target)
                        if len(calls) == {step}:
                            os._exit(9)
                        return rename(self, target)
                    with patch.object(Path, "rename", limited):
                        project.restore({run_id!r})
                    os._exit(9)
                """
                self.crash(program)
                self.project.recover(container.remove)
                self.assertIn(self.project.files(), (restored, edited))
                self.assertEqual(hidden.read_text(), "history")
                self.assertFalse((self.project.path / "source.next").exists())
                self.assertEqual(self.leftovers(), [])
                self.project.restore(run_id)
                self.assertEqual(self.project.files(), restored)

    def test_cleanup_stays_pending_until_the_engine_confirms_it(self):
        engine, calls = None, []

        def remove(store_id, run_ids):
            calls.append(run_ids)
            return engine

        def pending():
            return [not entry["cleanup"]["container_removed"] for entry in self.project.runs()]

        with patch("workspace_runner.container.remove", remove):
            for _ in range(2):
                self.run_guest([], container.Outcome("cancelled", removed=False))
        self.crash_before_commit()
        self.project.recover(remove)
        self.assertEqual(len(calls[-1]), 3, "Recovery must ask a hung engine once, not once for each run.")
        self.assertEqual(pending(), [True] * 3)
        engine = set()
        self.project.recover(remove)
        self.assertEqual(pending(), [True] * 3, "A surviving client could still create these containers.")
        engine = {self.project.runs()[0]["manifest"]["run_id"]}
        self.project.recover(remove)
        self.assertEqual(pending(), [False, True, True])
        engine = set()
        with patch.object(store, "LATE_SECONDS", 0):
            self.project.recover(remove)
        self.assertEqual(pending(), [False] * 3)
        self.assertEqual([entry["manifest"]["status"] for entry in self.project.runs()],
                         ["interrupted", "cancelled", "cancelled"])
        before = len(calls)
        self.project.recover(remove)
        self.assertEqual(len(calls), before)

    def test_damaged_run_records_are_set_aside(self):
        good = self.run_guest()["manifest"]["run_id"]
        record = json.loads((self.project.path / "runs" / f"{good}.json").read_text())
        identity = {name: record["manifest"][name] for name in ("run_id", "project_id", "status")}
        wrong = [{**record, "cleanup": None}, {**record, "cleanup": {}}, {**record, "manifest": identity},
                 {**record, "manifest": {}}, {}, [], None]
        # Every body but the last one names the run that it is stored under.
        for body in ("", "{", *map(json.dumps, wrong), json.dumps(record).replace(good, new_run_id())):
            with self.subTest(body=body[:40]):
                path = self.project.path / "runs" / f"{new_run_id()}.json"
                body = body.replace(good, path.stem)
                path.write_text(body)
                with self.assertRaises(Damaged):
                    self.project.runs()
                self.assertEqual(self.project.recover(container.remove), [(path.stem, "damaged")])
                self.assertEqual(path.with_suffix(".damaged").read_text(), body)
                self.assertEqual([entry["manifest"]["run_id"] for entry in self.project.runs()], [good])
        self.assertEqual(self.run_guest()["manifest"]["status"], "succeeded")

    def test_recovery_survives_a_damaged_published_snapshot(self):
        self.crash("""
            commit = store.Project._commit
            with patch.object(store.Project, "_commit", lambda *a: (commit(*a), os._exit(9))):
                runs.execute(project, runner=guest())
        """)
        path = next(self.project.path.glob("snapshots/*/output/awards/*.jsonl"))
        path.write_bytes(b"{}\n")
        self.assertEqual([status for _, status in self.project.recover(container.remove)], ["interrupted"])
        self.assertEqual(self.run_guest()["manifest"]["status"], "succeeded")
        self.assertEqual(self.project.snapshot()[2], {"awards": ROWS})


if __name__ == "__main__":
    unittest.main()
