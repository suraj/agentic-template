import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def prepare(tmp_path):
    subprocess.run(["git", "init", "-b", "main", str(tmp_path)], check=True, capture_output=True)
    for key, value in (("user.name", "Test"), ("user.email", "test@example.invalid")):
        subprocess.run(["git", "-C", str(tmp_path), "config", key, value], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "--allow-empty", "-m", "feat: initial"], check=True, capture_output=True)
    sha = subprocess.check_output(["git", "-C", str(tmp_path), "rev-parse", "HEAD"], text=True).strip()
    return {**os.environ, "GH_TOKEN": "test", "VERSION": "v0.1.0", "TESTED_SHA": sha,
            "GITHUB_REPOSITORY": "example/starter", "GITHUB_ACTOR": "test", "GITHUB_REF": "refs/heads/main"}


def test_retry_refuses_existing_tag_before_registry_access(tmp_path):
    env = prepare(tmp_path)
    subprocess.run(["git", "-C", str(tmp_path), "tag", "v0.1.0"], check=True)
    result = subprocess.run(["bash", str(ROOT / "scripts/publish-release.sh")], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert result.returncode == 1
    assert "tag already exists" in result.stderr


def test_failed_registry_preflight_never_loads_or_pushes_image(tmp_path):
    env = prepare(tmp_path)
    executable = tmp_path / "docker"
    # This stub permits only read-only registry inspection and login. Any attempt
    # to load, tag or push fails the test through the recorded command log.
    executable.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$CALLS\"\ncase \"$1\" in\nlogin) cat >/dev/null; exit 0;;\nrun) echo registry-preflight-failed >&2; exit 1;;\n*) exit 99;;\nesac\n")
    executable.chmod(0o755)
    calls = tmp_path / "calls"
    env.update(PATH=f"{tmp_path}:{env['PATH']}", CALLS=str(calls))
    result = subprocess.run(["bash", str(ROOT / "scripts/publish-release.sh")], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert result.returncode == 1
    assert "refusing" in result.stderr.lower()
    assert not any(line.startswith(("push ", "load ", "tag ")) for line in calls.read_text().splitlines())


def test_publication_records_tested_revision_and_digest_without_rebuild(tmp_path):
    env = prepare(tmp_path)
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    subprocess.run(["git", "remote", "add", "origin", str(remote)], cwd=tmp_path, check=True)
    binaries = tmp_path / "bin"
    binaries.mkdir()
    calls = tmp_path / "calls"
    docker = binaries / "docker"
    docker.write_text('''#!/usr/bin/env python
import json, os, sys
args = sys.argv[1:]
with open(os.environ["CALLS"], "a") as stream:
    stream.write(json.dumps(args) + "\\n")
if args[0] == "login": sys.stdin.read()
elif args[:2] == ["image", "inspect"]:
    if "RepoDigests" in args[-1]: print("ghcr.io/example/starter@sha256:" + "b" * 64)
    elif "image.version" in args[-1]: print(os.environ["VERSION"])
    else: print(os.environ["TESTED_SHA"])
elif args[0] not in {"run", "load", "tag", "push"}: raise SystemExit(99)
''')
    docker.chmod(0o755)
    gh = binaries / "gh"
    gh.write_text('#!/bin/sh\ntest "$1 $2 $3" = "release create v0.1.0"\n')
    gh.chmod(0o755)
    env.update(PATH=f"{binaries}:{env['PATH']}", CALLS=str(calls), GITHUB_STEP_SUMMARY=str(tmp_path / "summary"))
    result = subprocess.run(["bash", str(ROOT / "scripts/publish-release.sh")], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    annotation = subprocess.check_output(["git", "for-each-ref", "--format=%(contents)", "refs/tags/v0.1.0"], cwd=tmp_path, text=True)
    assert "ghcr.io/example/starter@sha256:" + "b" * 64 in annotation
    remote_sha = subprocess.check_output(["git", "--git-dir", str(remote), "rev-parse", "v0.1.0^{commit}"], text=True).strip()
    assert remote_sha == env["TESTED_SHA"]
    import json
    commands = [json.loads(line) for line in calls.read_text().splitlines()]
    assert ["load", "-i", "/tmp/tested-image.tar"] in commands
    assert ["push", "ghcr.io/example/starter:v0.1.0"] in commands
    assert not any(command[0] == "build" for command in commands)
