import pytest

from scripts.release_policy import check_tag, commit_type, next_tag


@pytest.mark.parametrize("message, kind", [
    ("feat(api): add endpoint", "feat"),
    ("fix: reject invalid time", "fix"),
    ("build(dev): add Docker test gate", "build"),
    ("feat(api)!: replace payload\n\nBREAKING CHANGE: clients must send resource_id", "feat"),
    ("docs: describe releases\n\nRefs: #12", "docs"),
])
def test_valid_conventional_commit(message, kind):
    assert commit_type(message) == kind


@pytest.mark.parametrize("message", [
    "Add overnight editing",
    "Merge pull request #5",
    "feat: ",
    "feat(scope): message\nbody without blank line",
    "feat(api)!: change payload\n\nBREAKING CHANGE:",
    "feat(api)!: change payload\n\nBREAKING-CHANGE:",
])
def test_invalid_conventional_commit(message):
    with pytest.raises(ValueError):
        commit_type(message)


@pytest.mark.parametrize("candidate, existing", [
    ("v0.1.0", []),
    ("v1.0.0", ["v0.9.0", "legacy"]),
    ("v1.2.1", ["v1.2.0", "v1.1.9"]),
])
def test_valid_release_tag(candidate, existing):
    check_tag(candidate, existing)


@pytest.mark.parametrize("candidate, existing", [
    ("1.2.3", []),
    ("v01.2.3", []),
    ("v1.2", []),
    ("v0.0.0", []),
    ("v1.1.0", ["v1.2.0"]),
    ("v1.2.0", ["v1.2.0"]),
])
def test_invalid_release_tag(candidate, existing):
    with pytest.raises(ValueError):
        check_tag(candidate, existing)


@pytest.mark.parametrize("previous, messages, expected", [
    ("v1.0.0", ["docs: update runbook", "ci: update release workflow"], None),
    ("v1.0.0", ["docs: update runbook", "fix(api): correct response"], "v1.0.1"),
    ("v1.2.3", ["fix: correct report", "feat: add export"], "v1.3.0"),
    ("v1.2.3", ["feat(api)!: change response"], "v2.0.0"),
    ("v1.2.3", ["fix: correct report\n\nBREAKING CHANGE: old format removed"], "v2.0.0"),
    ("v1.2.3", ["perf: speed up reports"], "v1.2.4"),
    ("v1.2.3", [], None),
])
def test_next_tag(previous, messages, expected):
    assert next_tag(previous, messages) == expected


def test_next_tag_rejects_nonconventional_history():
    with pytest.raises(ValueError):
        next_tag("v1.0.0", ["Merge pull request #42"])


@pytest.mark.parametrize("messages,expected", [
    (["feat: initial application"], "v0.1.0"),
    (["fix: initial application"], "v0.1.0"),
    (["feat!: initial API"], "v0.1.0"),
    (["docs: document setup"], None),
    ([], None),
])
def test_release_bootstrap(messages, expected):
    assert next_tag("", messages) == expected
