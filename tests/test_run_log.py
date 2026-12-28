import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


JOBSUBMIT = Path(__file__).resolve().parents[1] / "bin" / "jobsubmit"


class RunLogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workdir = Path(temp.name)
        self.commands = self.workdir / "cmd.lst"

    def submit(self, *args, check=True):
        return subprocess.run(
            [sys.executable, str(JOBSUBMIT), *args], cwd=self.workdir,
            capture_output=True, text=True, check=check, timeout=15,
        )

    def logs(self):
        return list(self.workdir.glob("jobsubmit.*.log"))

    def test_live_progress_and_final_summary(self):
        # The first job must be able to read its own start event.
        (self.workdir / "check.py").write_text(
            "from pathlib import Path\n"
            "log, = Path('.').glob('jobsubmit.*.log')\n"
            "print('[Workflow #1] STARTED' in log.read_text(encoding='utf-8'))\n"
        )
        (self.workdir / "fail.py").write_text(
            "import sys\n"
            "print('child error', file=sys.stderr)\n"
            "sys.exit(7)\n"
        )
        self.commands.write_text(
            f'"{sys.executable}" check.py\n'
            f'"{sys.executable}" fail.py\n'
        )
        run = self.submit("cmd.lst", "all")
        log, = self.logs()
        contents = log.read_text(encoding="utf-8")
        out = self.workdir / "stdout/cmd_line_1.out"
        err = self.workdir / "stderr/cmd_line_2.err"
        self.assertEqual(out.read_text().strip(), "True")
        self.assertEqual(err.read_text().strip(), "child error")
        self.assertNotIn("child error", contents)
        version = self.submit("--version").stdout.splitlines()[0]
        self.assertEqual(contents, version + "\n" + run.stdout)
        self.assertIn("[Workflow #1] Completed", contents)
        self.assertIn("[Workflow #2] Failed", contents)
        self.assertIn("Exit code: 7", contents)
        self.assertIn("Workflow Summary", contents)

    def test_separate_runs_and_cleanup(self):
        self.commands.write_text(f'"{sys.executable}" -V\n')
        self.submit("cmd.lst", "1")
        first, = self.logs()
        original = first.read_bytes()
        self.submit("cmd.lst", "1")
        self.submit("--cleanup")
        self.assertEqual(len(self.logs()), 2)
        self.assertEqual(first.read_bytes(), original)
        self.submit("--fullcleanup")
        self.assertEqual(self.logs(), [])

    def test_no_log_without_a_workflow(self):
        self.submit("--version")
        self.submit("--help")
        self.commands.write_text("")
        self.submit("cmd.lst", "all")
        invalid = self.submit("cmd.lst", "1", check=False)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertEqual(self.logs(), [])
