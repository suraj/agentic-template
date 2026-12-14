import copy
import pytest
from scripts.deploy_do import deploy, main, new_deployment_id, update_spec

OLD = "sha256:" + "a" * 64
NEW = "sha256:" + "b" * 64
OPTIONS = dict(app_id="app-id", app_name="example", web_name="web", job_name="migrate",
               repository="example/starter", digest=NEW)


@pytest.fixture
def document():
    image = {"registry_type": "GHCR", "registry": "example", "repository": "starter", "digest": OLD}
    return {"app": {"id": "app-id", "vpc": {"id": "vpc-id", "egress_ips": ["private"]},
                    "active_deployment": {"id": "old"}, "spec": {"name": "example",
                    "envs": [{"key": "SECRET", "value": "encrypted-value"}],
                    "services": [{"name": "web", "image": image}],
                    "jobs": [{"name": "migrate", "kind": "PRE_DEPLOY", "run_command": "alembic upgrade head", "image": copy.deepcopy(image)}]}}}


def test_preserves_settings_and_sets_both_digests(document):
    original = copy.deepcopy(document)
    spec = update_spec(document, **OPTIONS)["spec"]
    assert spec["envs"] == original["app"]["spec"]["envs"]
    assert spec["vpc"] == {"id": "vpc-id"}
    assert spec["services"][0]["image"]["digest"] == NEW
    assert spec["jobs"][0]["image"]["digest"] == NEW
    assert document == original
    del document["app"]["vpc"]
    assert "vpc" not in update_spec(document, **OPTIONS)["spec"]


@pytest.mark.parametrize("change", ["duplicate", "wrong-registry", "wrong-job", "different-digest"])
def test_invalid_targets_fail_before_mutation(document, change):
    spec = document["app"]["spec"]
    if change == "duplicate": spec["services"].append(copy.deepcopy(spec["services"][0]))
    if change == "wrong-registry": spec["services"][0]["image"]["registry"] = "other"
    if change == "wrong-job": spec["jobs"][0]["kind"] = "POST_DEPLOY"
    if change == "different-digest": spec["jobs"][0]["image"]["digest"] = NEW
    with pytest.raises(ValueError):
        update_spec(document, **OPTIONS)


def test_tracks_created_deployment_and_stops_on_failure(document):
    calls = []
    def api(method, path, data=None):
        calls.append((method, path))
        if method == "PUT":
            result = copy.deepcopy(document)
            result["app"]["spec"] = data["spec"]
            result["app"]["in_progress_deployment"] = {"id": "created"}
            return result
        if path: return {"deployment": {"id": "created", "phase": "ERROR"}}
        return document
    with pytest.raises(ValueError, match="ERROR"):
        deploy(api, sleep=lambda _: None, **OPTIONS)
    assert calls[-1] == ("GET", "/deployments/created")


def test_unknown_deployment_is_not_guessed(document):
    with pytest.raises(ValueError, match="identify"):
        new_deployment_id(document, document)


def test_success_tracks_updated_app_with_top_level_vpc(document):
    polls = 0
    def api(method, path, data=None):
        nonlocal polls
        if method == "PUT":
            result = copy.deepcopy(document)
            result["app"]["spec"] = copy.deepcopy(data["spec"])
            del result["app"]["spec"]["vpc"]
            result["app"]["pending_deployment"] = {"id": "created"}
            return result
        if path:
            assert path == "/deployments/created"
            polls += 1
            if polls == 1:
                raise OSError("transient network blip")
            return {"deployment": {"id": "created", "phase": "ACTIVE"}}
        return document
    assert deploy(api, sleep=lambda _: None, **OPTIONS) == "created"
    assert polls == 2


def test_deployment_id_mismatch_fails_closed(document):
    def api(method, path, data=None):
        if method == "PUT":
            result = copy.deepcopy(document)
            result["app"]["spec"] = copy.deepcopy(data["spec"])
            result["app"]["pending_deployment"] = {"id": "created"}
            return result
        if path:
            return {"deployment": {"id": "different", "phase": "ACTIVE"}}
        return document
    with pytest.raises(ValueError, match="mismatch"):
        deploy(api, sleep=lambda _: None, **OPTIONS)


def test_live_verification_retries_transient_errors_and_confirms_active_deployment(document):
    final_checks = 0
    ready_checks = 0

    def api(method, path, data=None):
        nonlocal final_checks
        if method == "PUT":
            result = copy.deepcopy(document)
            result["app"]["spec"] = copy.deepcopy(data["spec"])
            result["app"]["pending_deployment"] = {"id": "created"}
            result["app"]["live_url"] = "https://starter.example.com"
            return result
        if path == "/deployments/created":
            return {"deployment": {"id": "created", "phase": "ACTIVE"}}
        if path == "" and final_checks > 0:
            final_checks += 1
            if final_checks == 2:
                raise OSError("transient DO API error")
            active = copy.deepcopy(document)
            active["app"]["active_deployment"] = {"id": "created"}
            return active
        final_checks += 1
        return document

    def http_get(url):
        nonlocal ready_checks
        if url == "https://starter.example.com/readyz":
            ready_checks += 1
            if ready_checks == 1:
                return b'{"status":"ok","version":"v0.1.0","checks":{"database":"ok"}}'
            return b'{"status":"ok","version":"v0.2.0","checks":{"database":"ok"}}'
        if url == "https://starter.example.com/":
            return b'<script type="module" src="/assets/index-abc123.js"></script>'
        if url == "https://starter.example.com/assets/index-abc123.js":
            return b"console.log('ok');"
        raise AssertionError(f"Unexpected URL {url}")

    assert deploy(
        api,
        expected_version="v0.2.0",
        http_get=http_get,
        sleep=lambda _: None,
        **OPTIONS,
    ) == "created"
    assert ready_checks == 3


def test_live_verification_fails_immediately_if_superseded(document):
    calls = 0

    def api(method, path, data=None):
        nonlocal calls
        if method == "PUT":
            result = copy.deepcopy(document)
            result["app"]["spec"] = copy.deepcopy(data["spec"])
            result["app"]["pending_deployment"] = {"id": "created"}
            return result
        if path == "/deployments/created":
            return {"deployment": {"id": "created", "phase": "ACTIVE"}}
        calls += 1
        if calls > 1:
            replaced = copy.deepcopy(document)
            replaced["app"]["active_deployment"] = {"id": "newer-deployment"}
            return replaced
        return document

    def http_get(url):
        if url.endswith("/readyz"):
            return b'{"status":"ok","version":"v0.2.0","checks":{"database":"ok"}}'
        if url.endswith("/"):
            return b'<script type="module" src="/assets/index-abc123.js"></script>'
        return b"console.log('ok');"

    with pytest.raises(ValueError, match="Active deployment changed"):
        deploy(
            api,
            expected_version="v0.2.0",
            public_base_url="https://starter.example.com",
            http_get=http_get,
            sleep=lambda _: None,
            **OPTIONS,
        )
    assert calls == 2


def test_live_verification_rejects_non_https_url(document):
    def api(method, path, data=None):
        if method == "PUT":
            result = copy.deepcopy(document)
            result["app"]["spec"] = copy.deepcopy(data["spec"])
            result["app"]["pending_deployment"] = {"id": "created"}
            return result
        if path == "/deployments/created":
            return {"deployment": {"id": "created", "phase": "ACTIVE"}}
        return document

    with pytest.raises(ValueError, match="https://"):
        deploy(
            api,
            expected_version="v0.2.0",
            public_base_url="http://starter.example.com",
            http_get=lambda _: b"",
            sleep=lambda _: None,
            **OPTIONS,
        )


def test_disabled_adapter_never_touches_network(monkeypatch):
    monkeypatch.delenv("DO_DEPLOY_ENABLED", raising=False)
    with pytest.raises(ValueError, match="disabled"):
        main()
