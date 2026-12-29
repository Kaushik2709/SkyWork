import subprocess
import sys
from pathlib import Path
import unittest


class WorkerTests(unittest.TestCase):
    def test_offline_filter_in_child(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            self.check_child(directory)

    def check_child(self, directory):
        subprocess.run([sys.executable, "-c", """
import resource, socket, tempfile, pathlib, sys
from worker_limits import restrict
with tempfile.NamedTemporaryFile(dir=sys.argv[1], delete=False) as fixture:
    fixture.write(b"canary")
path = pathlib.Path(fixture.name)
restrict(True)
for operation in (path.read_bytes, lambda: path.write_bytes(b"bad"), path.unlink):
    try:
        operation()
    except PermissionError:
        continue
    raise AssertionError("Private file access allowed")
assert resource.getrlimit(resource.RLIMIT_CORE) == (0, 0)
socket.socket(socket.AF_UNIX).close()
for protocol in (socket.AF_INET, socket.AF_INET6):
    try:
        socket.socket(protocol).close()
    except PermissionError:
        continue
    raise AssertionError("Offline socket allowed")
""", directory], cwd=Path(__file__).parent, timeout=5, check=True)
