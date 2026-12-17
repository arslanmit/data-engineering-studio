import os
import subprocess
import unittest

from web.script_runner import MAX_OUTPUT, MAX_SOURCE, run_script


class ScriptRunnerInputTest(unittest.TestCase):
    def test_invalid_source(self):
        for source in (None, "", "é" * MAX_SOURCE, "\ud800"):
            with self.subTest(source_type=type(source)):
                self.assertIn("error", run_script(source))


@unittest.skipUnless(os.environ.get("STUDIO_TEST_DOCKER") == "1", "Enable local Docker tests explicitly")
class ScriptRunnerDockerTest(unittest.TestCase):
    def containers(self):
        return subprocess.check_output([
            "docker", "ps", "-aq", "--filter", "label=studio.python-playground=true"
        ]).splitlines()

    def check_script(self, source):
        before = set(self.containers())
        result = run_script(source)
        self.assertEqual(set(self.containers()), before)
        return result

    def test_script_supports_imports_functions_and_files(self):
        result = self.check_script("""from pathlib import Path

def double(values):
    return [value * 2 for value in values]

path = Path('/tmp/result')
path.write_text(str(double(range(3))))
print(path.read_text())
""")
        self.assertEqual(result, {"status": "exited", "exit_code": 0, "output": "[0, 2, 4]\n"})
        again = self.check_script("from pathlib import Path\nprint(Path('/tmp/result').exists())")
        self.assertEqual(again["output"], "False\n")

    def test_process_is_unprivileged_with_isolated_network_and_filesystem(self):
        result = self.check_script("""import errno
import os
import socket

assert os.getuid() == 65534
assert not open('/proc/net/route').read().splitlines()[1:]
try:
    socket.create_connection(('192.0.2.1', 80), timeout=1)
except OSError as error:
    assert error.errno == errno.ENETUNREACH
else:
    raise AssertionError('Unexpected network route')
assert not os.path.exists('/var/run/docker.sock')
try:
    open('/host-test', 'w').close()
except OSError as error:
    assert error.errno == errno.EROFS
else:
    raise AssertionError('Root filesystem is writable')
print('isolation checks passed')
""")
        self.assertEqual(result["exit_code"], 0, result)
        self.assertIn("isolation checks passed", result["output"])

    def test_failure_time_and_output_limits(self):
        error = self.check_script("raise ValueError('demonstration')")
        self.assertEqual(error["exit_code"], 1, error)
        self.assertIn("ValueError: demonstration", error["output"])
        self.assertEqual(self.check_script("while True: pass")["status"], "timeout")
        noisy = self.check_script("while True: print('x' * 1000)")
        self.assertEqual(noisy["status"], "output_limit")
        self.assertEqual(len(noisy["output"]), MAX_OUTPUT)
