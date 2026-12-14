import fcntl
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def test_concurrent_stack_command_fails_before_cleanup():
    directory = ROOT / ".local"
    directory.mkdir(exist_ok=True)
    with (directory / "stack.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = subprocess.run(["bash", "scripts/local.sh", "test"], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 1
    assert "Another stack command" in result.stderr
    assert "docker" not in result.stderr.lower()
