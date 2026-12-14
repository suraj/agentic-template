import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def test_first_release_no_bump_and_explicit_retry(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for filename in ("plan-release.sh", "release_policy.py"):
        shutil.copy(ROOT / "scripts" / filename, scripts / filename)
    binaries = tmp_path / "bin"
    binaries.mkdir()
    docker = binaries / "docker"
    # Run the policy interpreter locally; exercise real Git and shell selection.
    docker.write_text('#!/bin/sh\nwhile [ "$1" != /policy/release_policy.py ]; do shift; done\nshift\nexec python "$POLICY" "$@"\n')
    docker.chmod(0o755)
    env = {**os.environ, "PATH": f"{binaries}:{os.environ['PATH']}", "POLICY": str(scripts / "release_policy.py")}
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, env=env, check=True, capture_output=True)
    def plan(*args):
        return subprocess.run(["bash", "scripts/plan-release.sh", *args], cwd=tmp_path, env=env, capture_output=True, text=True)
    git("init", "-b", "main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    git("commit", "--allow-empty", "-m", "feat: initial")
    assert plan().stdout.strip() == "v0.1.0"
    git("tag", "-a", "v0.1.0", "-m", "initial")
    git("commit", "--allow-empty", "-m", "docs: explain setup")
    assert plan().returncode == 0
    assert plan().stdout.strip() == ""
    git("commit", "--allow-empty", "-m", "fix: correct response")
    assert plan().stdout.strip() == "v0.1.1"
    assert plan("v0.1.0").returncode != 0
    assert plan("v0.2.0").stdout.strip() == "v0.2.0"
