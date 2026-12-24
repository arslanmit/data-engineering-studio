"""Check containers, the guest program, the command line and the server process without a Docker engine."""

import base64
import contextlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from tests.workspace_support import ROOT, RUNTIME, FakeDocker, complete, output, wait_for
from workspace_runner import container, runs
from workspace_runner.lab import fixture_files
from workspace_runner.manifest import digest, files_digest
from workspace_runner.store import DEFAULT_LIMITS, Project, Workspace

REQUEST = {"project": "rewards-a", "seed": 42, "dedupe_key": "event_id", "partitions": 2,
           "row_delay_ms": 0, "cancel_after_rows": 0}


def default_signals():
    """Undo the ignored signals that a child inherits from nohup or a background shell job."""
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, signal.SIG_DFL)


class FullDisk(io.RawIOBase):
    """Fail every write. A buffered file keeps the bytes and fails again when it is closed."""

    def writable(self):
        return True

    def write(self, body):
        raise OSError(28, "No space left on device", "/private/path")


class ProjectCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.project = Workspace(self.root).create("project-a", fixture_files())

    def assert_clean(self, docker, status):
        self.assertFalse(docker.container_exists)
        self.assertEqual(self.project.runs()[0]["manifest"]["status"], status)
        self.assertEqual(list((self.project.path / "staging").iterdir()), [])


class LifecycleTest(ProjectCase):
    """Run the real container module against a scripted Docker client."""

    def test_sends_one_project_and_removes_the_container(self):
        docker = FakeDocker(self, log="a note\n")
        attempt = runs.execute(self.project)
        self.assertEqual(attempt["manifest"]["status"], "succeeded", attempt)
        self.assertEqual(attempt["log"], "a note\n")
        self.assertEqual(attempt["cleanup"], {"container_removed": True, "staging_removed": True})
        self.assertFalse(docker.container_exists)
        sent = docker.payload()
        self.assertEqual({name: base64.b64decode(body) for name, body in sent["files"].items()}, self.project.files())
        self.assertEqual((sent["seed"], sent["parameters"]["dedupe_key"]), (42, "event_id"))
        flags = " ".join(docker.arguments())
        for flag in (*container.ISOLATION, "--memory 96m", "--memory-swap 96m", "--cpus 0.5", "--pids-limit 32"):
            self.assertIn(flag, flags)
        # A client in the terminal's session would die with the first Ctrl+C, before it could clean up.
        for command in ("create", "start", "ps", "rm"):
            self.assertTrue(docker.started(command), command)

    def test_a_dbt_project_gets_its_own_image_and_keeps_every_other_restriction(self):
        docker, identity = FakeDocker(self), "sha256:" + "1" * 64
        self.project.write("dbt_project.yml", b"name: rewards\n")
        with patch.object(container, "_docker", side_effect=lambda *arguments, real=container._docker, **options: (
                identity + "\n" if arguments[0] == "image" else real(*arguments, **options))) as client:
            manifest = runs.execute(self.project)["manifest"]
        self.assertEqual(manifest["status"], "succeeded")
        self.assertEqual(manifest["dependencies"]["image"], f"studio-dbt:1.11.7@{identity}")
        self.assertIn(("image", "inspect", "--format", "{{.Id}}", "studio-dbt:1.11.7"), [call.args for call in client.call_args_list])
        sent = docker.arguments()
        self.assertIn(identity, sent)  # Docker finds an image that has no registry only by its tag or its ID.
        changed = {"--ipc=none", next(flag for flag in container.ISOLATION if flag.startswith("/tmp:"))}
        self.assertEqual(set(container.ISOLATION) - set(sent), changed)
        self.assertIn("--ipc=private", sent)
        self.assertEqual([flag for flag in sent if flag.startswith("/tmp:")], ["/tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777"])

    def test_an_image_that_nobody_has_built_stops_a_run_before_it_begins(self):
        docker = FakeDocker(self)
        (docker.state / "docker.py").write_text("import sys; sys.exit(sys.argv[1] == 'image')\n")
        self.project.write("dbt_project.yml", b"name: rewards\n")
        with patch.dict(os.environ, {"DOCKER_HOST": "unix:///fake.sock"}), self.assertRaisesRegex(
                ValueError, "Build it with: docker build --tag studio-dbt:1.11.7 workspace_runner/images/dbt"):
            runs.execute(self.project)
        self.assertEqual(self.project.runs(), [])

    def test_the_dbt_image_extends_the_pinned_one(self):
        recipe = (ROOT / "workspace_runner/images/dbt/Dockerfile").read_text()
        self.assertIn(f"FROM {container.IMAGE}\n", recipe)
        self.assertIn("--require-hashes", recipe)
        self.assertEqual(container.pin(container.RUNTIMES["python"]), (container.IMAGE, container.IMAGE))

    def test_full_disk_is_recorded_as_a_storage_failure(self):
        docker, real = FakeDocker(self, log="diagnostics\n"), Path.open
        refusals = {"while opening": FullDisk().write, "while writing": lambda _: io.BufferedWriter(FullDisk())}
        for moment, refuse in refusals.items():
            def full_disk(path, mode="r", *arguments, **options):
                if path.suffix == ".jsonl" and "output" in path.parts and "x" in mode:
                    return refuse(b"")
                return real(path, mode, *arguments, **options)

            with self.subTest(moment=moment):
                with patch.object(Path, "open", full_disk):
                    attempt = runs.execute(self.project)
                self.assertEqual((attempt["reason"], attempt["log"]), ("Workspace storage failed.", "diagnostics\n"))
                self.assert_clean(docker, "failed")

    def test_program_errors_keep_the_end_of_their_log(self):
        FakeDocker(self, lines=[RUNTIME], log="Traceback\n" + "x" * 9000 + "\nValueError: last line\n", exit_code=125)
        attempt = runs.execute(self.project)
        self.assertEqual(attempt["reason"], "The program exited with status 125.")
        self.assertTrue(attempt["log"].endswith("ValueError: last line\n"))
        self.assertLessEqual(len(attempt["log"]), container.MAX_LOG)

    def test_engine_failures_are_not_blamed_on_the_program(self):
        opened = [RUNTIME, *output()[:2]]
        plans = {
            "connection lost": {"lines": opened, "exit_code": 125, "state": "running 0", "log": "unexpected EOF\n"},
            "lost at the end": {"lines": opened, "exit_code": 125, "state": "exited 0", "log": "unexpected EOF\n"},
            "start refused": {"lines": [], "exit_code": 1, "state": "created 127", "log": "cannot start\n"},
            "creation refused": {"create_error": "no space left on device"},
        }
        for name, plan in plans.items():
            with self.subTest(name=name):
                docker = FakeDocker(self, **plan)
                attempt = runs.execute(self.project)
                self.assertEqual(attempt["reason"], runs.ENGINE_FAILED)
                self.assertIn(plan.get("log", "no space left on device"), attempt["log"])
                self.assertTrue(attempt["cleanup"]["container_removed"])
                self.assert_clean(docker, "failed")
        with patch.dict(os.environ, {"PATH": "/nonexistent"}):
            attempt = runs.execute(self.project)
        self.assertEqual(attempt["reason"], runs.ENGINE_FAILED)
        self.assertFalse(attempt["cleanup"]["container_removed"])

    def test_remote_engine_is_never_used(self):
        docker = FakeDocker(self)
        with patch.dict(os.environ, {"DOCKER_HOST": "tcp://192.0.2.1:2375"}):
            attempt = runs.execute(self.project)
        self.assertEqual(attempt["reason"], "Select a local Unix-socket Docker engine.")
        self.assertEqual(list(docker.state.glob("session-*")), [])

    def test_hung_engine_is_not_asked_again(self):
        with patch.object(container, "_docker", side_effect=subprocess.TimeoutExpired("docker", 20)) as client:
            self.assertIsNone(container.remove("store", ["run"]))
        self.assertEqual(client.call_count, 1)

    def test_row_limit_counts_stored_bytes_however_they_arrive(self):
        fits = container.MAX_ROW - len('{"text":""}\n')
        # The longest file name must not reduce the size of a row.
        path = f"{'d' * 63}/{'e' * 63}/{'f' * 66}.jsonl"
        for size, reason in ((fits, None), (fits + 1, container.ROW_TOO_LARGE), (fits + 9000, container.ROW_TOO_LARGE)):
            with self.subTest(size=size):
                FakeDocker(self, lines=complete(path=path, rows=[{"text": "x" * size}]))
                self.assertEqual(runs.execute(self.project)["reason"], reason)

    def test_line_without_an_end_is_cut_off(self):
        docker = FakeDocker(self, lines=[RUNTIME], endless=True)
        self.project.set_limits({**DEFAULT_LIMITS, "timeout_seconds": 2})
        self.assertEqual(runs.execute(self.project)["reason"], container.ROW_TOO_LARGE)
        self.assert_clean(docker, "failed")

    def test_observer_errors_reach_the_caller_after_cleanup(self):
        docker = FakeDocker(self)
        with self.assertRaisesRegex(TypeError, "broken observer"):
            def broken(progress):
                raise TypeError("broken observer")
            runs.execute(self.project, observer=broken)
        self.assert_clean(docker, "interrupted")

    def test_running_containers_exclude_stopped_and_paused_ones(self):
        with patch.object(container, "_docker", return_value="") as client:
            container.containers("store")
            container.containers("store", running=True)
        every, running = (call.args for call in client.call_args_list)
        self.assertNotIn("status=running", every)
        self.assertIn("status=running", running)

    def test_cancel_needs_no_lock_while_waiting_for_the_client(self):
        FakeDocker(self, linger_seconds=20)

        class Flag:
            """Offer only what a signal handler can use safely."""
            requested = False

            def is_set(self):
                return self.requested

        cancel = Flag()
        timer = threading.Timer(0.8, lambda: setattr(cancel, "requested", True))
        timer.start()
        started = time.monotonic()
        attempt = runs.execute(self.project, cancel=cancel)
        self.assertEqual(attempt["manifest"]["status"], "cancelled")
        self.assertLess(time.monotonic() - started, 10)

    def test_deadline_covers_a_client_that_never_exits(self):
        FakeDocker(self, linger_seconds=20)
        self.project.set_limits({**DEFAULT_LIMITS, "timeout_seconds": 1})
        self.assertEqual(runs.execute(self.project)["manifest"]["status"], "timed_out")

    def test_run_cancelled_before_its_container_creates_none(self):
        write_tree, write_record = runs.write_tree, Project.record
        for moment in ("before the run", "while it is prepared"):
            docker, cancel, recorded = FakeDocker(self), runs.Cancellation(), []

            def prepare(*arguments):
                cancel.set()
                write_tree(*arguments)

            def record(project, manifest, **facts):
                recorded.append(manifest["status"])
                write_record(project, manifest, **facts)

            if moment == "before the run":
                cancel.set()
            with (self.subTest(moment=moment), patch.object(runs, "write_tree", prepare),
                  patch.object(Project, "record", record)):
                attempt = runs.execute(self.project, cancel=cancel)
                self.assertEqual("running" in recorded, moment == "while it is prepared", "No open record first.")
                self.assertEqual(attempt["cleanup"], {"container_removed": True, "staging_removed": True})
                self.assertFalse(docker.started("create"))
                self.assert_clean(docker, "cancelled")

    def test_slow_creation_leaves_cleanup_pending(self):
        FakeDocker(self).hold("create")
        with patch.object(container, "CREATE_SECONDS", 0.5):
            attempt = runs.execute(self.project)
        self.assertEqual(attempt["manifest"]["status"], "failed")
        self.assertFalse(attempt["cleanup"]["container_removed"])

    def test_identity_describes_the_loaded_runner(self):
        docker = FakeDocker(self)
        code = runs.execute(self.project)["manifest"]["code"]
        self.assertEqual(docker.arguments()[-1], container.GUEST)
        package = Path(runs.__file__).parent
        expected = {path.name: digest(path.read_bytes()) for path in package.glob("[!.]*.py")}
        self.assertEqual(expected["guest.py"], digest(container.GUEST.encode()))
        self.assertEqual(code["runner_digest"], files_digest(expected))
        # Editors and macOS leave hidden files beside a source file. They are not part of the runner.
        copy = Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copytree(package, copy / "workspace_runner", ignore=shutil.ignore_patterns("__pycache__", ".*"))
        (copy / "workspace_runner" / ".#store.py").symlink_to("somebody@laptop.4242")
        for name in ("._store.py", "fixtures/rewards/._main.py"):
            (copy / "workspace_runner" / name).write_bytes(b"\x00")
        program = """
            import json
            from workspace_runner import lab, runs
            print(json.dumps([runs.__file__, runs.RUNNER_DIGEST, sorted(lab.fixture_files())]))
        """
        file, runner_digest, fixture = json.loads(subprocess.check_output(
            [sys.executable, "-c", textwrap.dedent(program)], cwd=copy,
            env={**os.environ, "PYTHONPATH": str(ROOT)}, text=True))
        self.assertIn(copy.name, file)
        self.assertEqual((runner_digest, fixture), (code["runner_digest"], sorted(fixture_files())))
        # An edit on disk after loading must not change the digest, even before the first run.
        runs.identity.cache_clear()
        self.addCleanup(runs.identity.cache_clear)
        with patch.object(Path, "read_bytes", return_value=b"x"), patch.object(Path, "read_text", return_value="x"):
            self.assertEqual(runs.identity()["runner_digest"], code["runner_digest"])


class CommandLineTest(ProjectCase):
    """Stop a real command as a terminal, a service manager or a crash would."""

    def command(self, *arguments, environment=None, prefix=()):
        process = subprocess.Popen(
            [*prefix, sys.executable, "-m", "workspace_runner", "--root", str(self.root), *arguments],
            cwd=ROOT, env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
            text=True, start_new_session=True, preexec_fn=default_signals)
        self.addCleanup(process.communicate)
        self.addCleanup(process.kill)
        return process

    def test_stop_signals_during_creation_are_cancellations(self):
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=number.name):
                docker = FakeDocker(self).hold("create")
                process = self.command("run", "project-a", environment=docker.environment)
                wait_for(lambda: docker.started("create"))
                os.killpg(process.pid, number)
                docker.release("create")
                printed, errors = process.communicate(timeout=30)
                self.assertEqual(process.returncode, 1, errors)
                self.assertEqual(json.loads(printed)["manifest"]["status"], "cancelled")
                self.assert_clean(docker, "cancelled")

    def test_nohup_keeps_a_run_alive(self):
        docker = FakeDocker(self).hold("create")
        process = self.command("run", "project-a", environment=docker.environment, prefix=["nohup"])
        wait_for(lambda: docker.started("create"))
        os.killpg(process.pid, signal.SIGHUP)
        docker.release("create")
        printed, errors = process.communicate(timeout=30)
        self.assertEqual(process.returncode, 0, errors)
        self.assertEqual(json.loads(printed)["manifest"]["status"], "succeeded")

    def test_container_created_after_a_kill_is_found_later(self):
        docker = FakeDocker(self).hold("create")
        process = self.command("run", "project-a", environment=docker.environment)
        wait_for(lambda: docker.started("create"))
        process.kill()
        process.wait()
        self.assertEqual([status for _, status in self.project.recover(container.remove)], ["interrupted"])
        self.assertFalse(self.project.runs()[0]["cleanup"]["container_removed"])
        docker.release("create")
        wait_for(lambda: docker.container_exists)
        self.assertEqual(self.project.recover(container.remove), [])
        self.assertTrue(self.project.runs()[0]["cleanup"]["container_removed"])
        self.assert_clean(docker, "interrupted")

    def test_second_interrupt_does_not_stop_the_cleanup(self):
        docker = FakeDocker(self, linger_seconds=60).hold("rm")
        process = self.command("run", "project-a", environment=docker.environment)
        wait_for(lambda: docker.started("start"))
        process.send_signal(signal.SIGINT)
        wait_for(lambda: docker.started("rm"))
        process.send_signal(signal.SIGHUP)
        docker.release("rm")
        process.communicate(timeout=30)
        self.assert_clean(docker, "cancelled")

    def test_recover_names_removals_that_docker_has_not_confirmed(self):
        docker = FakeDocker(self).hold("create")
        process = self.command("run", "project-a", environment=docker.environment)
        wait_for(lambda: docker.started("create"))
        process.kill()
        process.wait()
        run_id = self.project.runs()[0]["manifest"]["run_id"]

        def recover():
            printed, _ = self.command("recover", "project-a", environment=docker.environment).communicate(timeout=30)
            return json.loads(printed)

        self.assertEqual(recover(), {"settled": [[run_id, "interrupted"]], "removal_not_confirmed": [run_id]})
        docker.release("create")
        wait_for(lambda: docker.container_exists)
        self.assertEqual(recover(), {"settled": [], "removal_not_confirmed": []})

    def test_closed_progress_stream_does_not_fail_the_run(self):
        docker = FakeDocker(self)
        process = self.command("run", "project-a", environment=docker.environment)
        process.stderr.close()
        printed = process.stdout.read()
        process.stdout.close()
        self.assertEqual(process.wait(30), 0)
        self.assertEqual(json.loads(printed)["manifest"]["status"], "succeeded")


class ServerProcessTest(unittest.TestCase):
    """Start and stop the real server, which owns the runs that the page starts."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (self.root / "site").mkdir()
        (self.root / "site" / "notebook.html").write_text("notebook")

    def start(self, docker, terminal=None, output=None):
        process = subprocess.Popen(
            [sys.executable, "-m", "lakehouse.runner.server", "--site", str(self.root / "site"), "--port", "0",
             "--workspace", str(self.root / "workspace")],
            cwd=ROOT, env=docker.environment, stdout=terminal or subprocess.PIPE,
            stderr=terminal or subprocess.DEVNULL, text=True, preexec_fn=default_signals)
        if terminal:
            os.close(terminal)  # Otherwise reading would never end if the server fails to start.
        output = output or process.stdout
        self.addCleanup(output.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        address = next(line for line in output if line.startswith("Workspace: ")).split("/")[2]
        return process, address

    def request(self, address, method, path, payload=None):
        connection = HTTPConnection(address, timeout=30)
        try:
            connection.request(method, path, payload and json.dumps(payload), {
                "Content-Type": "application/json", "Origin": f"http://{address}"})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def record(self):
        return Workspace(self.root / "workspace").project("rewards-a").runs()[0]

    def run_in_background(self, docker, address, until="start"):
        def run():
            # The recovery after a start holds the project for a moment. The server may exit before it answers.
            with contextlib.suppress(OSError):
                while self.request(address, "POST", "/api/workspace/run", REQUEST)[0] == 409:
                    time.sleep(0.05)

        client = threading.Thread(target=run)
        client.start()
        self.addCleanup(client.join, 10)
        wait_for(lambda: docker.started(until))

    def test_stop_signals_cancel_the_active_run(self):
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=number.name):
                docker = FakeDocker(self, linger_seconds=60).hold("rm")
                process, address = self.start(docker)
                self.run_in_background(docker, address)
                if number == signal.SIGHUP:
                    process.stdout.close()  # The terminal is gone, so the server cannot print its message.
                process.send_signal(number)
                wait_for(lambda: docker.started("rm"))
                # A closing terminal sends SIGHUP twice, and people press Ctrl+C again.
                process.send_signal(number)
                time.sleep(0.1)
                docker.release("rm")
                self.assertEqual(process.wait(20), 128 + number)
                self.assertFalse(docker.container_exists)
                self.assertEqual(self.record()["manifest"]["status"], "cancelled")

    def test_stop_waits_for_a_container_that_is_being_created(self):
        docker = FakeDocker(self).hold("create")
        process, address = self.start(docker)
        self.run_in_background(docker, address, until="create")
        process.terminate()
        self.assertIn("Waiting for the active workspace run", process.stdout.readline())
        with self.assertRaises(subprocess.TimeoutExpired):
            process.wait(0.5)
        docker.release("create")
        self.assertEqual(process.wait(20), 128 + signal.SIGTERM)
        self.assertFalse(docker.container_exists)
        self.assertEqual(self.record()["manifest"]["status"], "cancelled")
        self.assertTrue(self.record()["cleanup"]["container_removed"])

    def test_stop_needs_nobody_to_read_the_output(self):
        """Fill the terminal that shows the messages and the request log, as a paused one would be."""
        docker, terminal = FakeDocker(self, linger_seconds=60), self.root / "terminal"
        os.mkfifo(terminal)
        reader = os.open(terminal, os.O_RDONLY | os.O_NONBLOCK)
        os.set_blocking(reader, True)
        process, address = self.start(docker, os.open(terminal, os.O_WRONLY), os.fdopen(reader))
        self.run_in_background(docker, address)
        filler = os.open(terminal, os.O_WRONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, filler)
        for size in (4096, 1):
            with contextlib.suppress(BlockingIOError):
                while True:
                    os.write(filler, b"x" * size)

        def poll():
            with contextlib.suppress(OSError):
                self.request(address, "GET", "/api/workspace/progress")

        client = threading.Thread(target=poll)
        client.start()
        self.addCleanup(client.join, 10)
        client.join(0.5)
        self.assertTrue(client.is_alive(), "The request log must be waiting for a reader.")
        process.terminate()
        self.assertEqual(process.wait(20), 128 + signal.SIGTERM)
        self.assertEqual(self.record()["manifest"]["status"], "cancelled")
        self.assertFalse(docker.container_exists)

    def test_cleanup_after_a_crash_does_not_delay_the_notebook(self):
        docker = FakeDocker(self, linger_seconds=60)
        process, address = self.start(docker)
        self.run_in_background(docker, address)
        process.kill()
        process.wait()
        self.assertEqual(self.record()["manifest"]["status"], "running")
        process, address = self.start(docker.hold("ps"))
        self.assertEqual(self.request(address, "GET", "/notebook.html"), (200, b"notebook"))
        self.assertEqual(self.request(address, "GET", "/api/workspace")[0], 200)
        self.assertEqual(self.record()["manifest"]["status"], "running")
        docker.release("ps")
        wait_for(lambda: self.record()["manifest"]["status"] == "interrupted")
        self.assertFalse(docker.container_exists)
        process.terminate()
        self.assertEqual(process.wait(5), 128 + signal.SIGTERM)


class GuestTest(unittest.TestCase):
    """Run the guest program with trusted code in a scratch directory instead of a container."""

    def run_guest(self, main, seconds=30, **files):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        source = container.GUEST.replace('Path("/tmp/project")', f"Path({str(root / 'project')!r})")
        self.assertNotEqual(source, container.GUEST)
        bodies = {"main.py": main.encode(), **files}
        payload = json.dumps({"files": {name: base64.b64encode(body).decode() for name, body in bodies.items()},
                              "parameters": {}, "seed": 0, "seconds": seconds})
        result = subprocess.run([sys.executable, "-I", "-B", "-u", "-c", source],
                                input=payload.encode(), capture_output=True, timeout=30)
        collector = runs.Collector(root / "output", lambda progress: None)
        for line in result.stdout.splitlines():
            collector(line)
        return result, collector

    def test_nested_non_text_keys_match_on_both_sides(self):
        _, collector = self.run_guest(
            "from workspace_io import write_rows\nwrite_rows('a/x.jsonl', [{'hist': {2: 1, 10: 3}, 'pair': (1, 2.5)}])")
        self.assertTrue(collector.done)
        self.assertEqual(collector.datasets, {"a": [{"hist": {"2": 1, "10": 3}, "pair": [1, 2.5]}]})

    def test_successful_exit_publishes_and_failed_exit_does_not(self):
        program = "import sys\nfrom workspace_io import write_rows\nwrite_rows('a/x.jsonl', [{{'n': 1}}])\nsys.exit({})"
        for value, done in (("0", True), ("None", True), ("3", False), ("'stopped'", False)):
            with self.subTest(value=value):
                result, collector = self.run_guest(program.format(value))
                self.assertEqual((collector.done, result.returncode == 0), (done, done))

    def test_program_ends_itself_after_its_deadline(self):
        # The program replaces every timer that Python offers. One long C call never returns to the interpreter.
        program = """
            import faulthandler, signal
            signal.signal(signal.SIGALRM, print)
            signal.alarm(60)
            faulthandler.dump_traceback_later(60)
            sum(range(10**14))
        """
        result, collector = self.run_guest(textwrap.dedent(program), seconds=1)
        self.assertEqual((result.returncode, collector.done), (124, False))

    def test_program_may_start_processes_of_its_own(self):
        program = """
            import os
            from workspace_io import write_rows
            child = os.fork()
            if child == 0:
                raise ValueError("bad partition")
            write_rows("a/x.jsonl", [{"child": os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])}])
        """
        started = time.monotonic()
        _, collector = self.run_guest(textwrap.dedent(program), seconds=20)
        self.assertEqual((collector.done, collector.datasets), (True, {"a": [{"child": 1}]}))
        self.assertLess(time.monotonic() - started, 10)

    def test_exit_status_reaches_the_host(self):
        for program, status in (("raise ValueError", 1), ("import sys; sys.exit(3)", 3),
                                ("import os, signal; os.kill(os.getpid(), signal.SIGKILL)", 137)):
            with self.subTest(program=program):
                self.assertEqual(self.run_guest(program)[0].returncode, status)

    def test_messages_stay_as_small_as_the_stored_rows(self):
        result, collector = self.run_guest(
            "from workspace_io import write_rows\nwrite_rows('a/x.jsonl', [{'values': [1] * 22000}])")
        self.assertTrue(collector.done)
        self.assertLess(max(map(len, result.stdout.splitlines())), 44_200)

    def test_modules_binary_input_and_prints(self):
        result, collector = self.run_guest(
            "from helper import size\nfrom workspace_io import write_rows\nprint('a note')\n"
            "write_rows('a/x.jsonl', [{'size': size()}])",
            **{"helper.py": b"from pathlib import Path\ndef size(): return len(Path('input/x.bin').read_bytes())",
               "input/x.bin": b"\xff\x00\x01"})
        self.assertEqual(collector.datasets, {"a": [{"size": 3}]})
        self.assertEqual(result.stderr, b"a note\n")


if __name__ == "__main__":
    unittest.main()
