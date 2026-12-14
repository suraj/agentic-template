"""Optional adapter for an existing DigitalOcean App Platform app.

No provisioning or automatic rollback. Never print API responses or credentials.
"""
import copy
import json
import os
import re
import sys
import time
from urllib.request import Request, urlopen

DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
ENTRY_SCRIPT = re.compile(r'src="(/assets/[a-zA-Z0-9_.-]+\.js)"')


def update_spec(document, *, app_id, app_name, web_name, job_name, repository, digest):
    if not DIGEST.fullmatch(digest):
        raise ValueError("Invalid image digest")
    app = document["app"]
    if app["id"] != app_id or app["spec"]["name"] != app_name:
        raise ValueError("App identity mismatch")
    if repository.count("/") != 1:
        raise ValueError("Expected GHCR owner/repository")
    owner, repo = repository.split("/")
    spec = copy.deepcopy(app["spec"])
    selected = []
    for collection, name in (("services", web_name), ("jobs", job_name)):
        matches = [item for item in spec.get(collection, []) if item["name"] == name]
        if len(matches) != 1:
            raise ValueError("Expected exactly one web service and migration job")
        component = matches[0]
        image = component.get("image", {})
        if (image.get("registry_type"), image.get("registry"), image.get("repository")) != ("GHCR", owner, repo):
            raise ValueError("Component registry identity mismatch")
        if component.get("github") or image.get("tag") or not DIGEST.fullmatch(image.get("digest", "")):
            raise ValueError("Components must already use digest-based image sources")
        if collection == "jobs" and (component.get("kind") != "PRE_DEPLOY" or component.get("run_command") != "alembic upgrade head"):
            raise ValueError("Migration job must be PRE_DEPLOY and run alembic upgrade head")
        selected.append(component)
    if selected[0]["image"]["digest"] != selected[1]["image"]["digest"]:
        raise ValueError("Existing web and migration digests differ")
    for component in selected:
        component["image"]["digest"] = digest
    vpc_id = (spec.get("vpc") or app.get("vpc") or {}).get("id")
    if vpc_id:
        spec["vpc"] = {"id": vpc_id}
    return {"update_all_source_versions": True, "spec": spec}


def new_deployment_id(before, after):
    fields = ("active_deployment", "in_progress_deployment", "pending_deployment")
    old = {(before["app"].get(field) or {}).get("id") for field in fields}
    candidates = {(after["app"].get(field) or {}).get("id") for field in fields} - old - {None}
    if len(candidates) != 1:
        raise ValueError("Cannot identify the newly created deployment; inspect the app before retrying")
    return candidates.pop()


def verify_live_deployment(
    api,
    http_get,
    *,
    deployment_id,
    public_base_url,
    expected_version,
    deadline,
    sleep=time.sleep,
    clock=time.monotonic,
    poll_interval=10,
):
    base_url = public_base_url.rstrip("/")
    if not base_url.startswith("https://"):
        raise ValueError("Public verification URL must use https://")
    last_failure = "public readiness unavailable"
    while clock() < deadline:
        try:
            ready = json.loads(http_get(f"{base_url}/readyz").decode("utf-8"))
        except Exception:
            last_failure = "public readiness HTTP failure"
        else:
            if not (
                isinstance(ready, dict)
                and ready.get("status") == "ok"
                and (ready.get("checks") or {}).get("database") == "ok"
                and ready.get("version") == expected_version
            ):
                last_failure = "public readiness unhealthy, malformed, or version mismatched"
            else:
                try:
                    index_html = http_get(f"{base_url}/").decode("utf-8")
                except Exception:
                    last_failure = "frontend HTTP failure"
                else:
                    match = ENTRY_SCRIPT.search(index_html)
                    if not match:
                        last_failure = "frontend entry script missing"
                    else:
                        try:
                            asset = http_get(f"{base_url}{match.group(1)}")
                        except Exception:
                            asset = b""
                        if not asset:
                            last_failure = "frontend entry script unavailable"
                        else:
                            # Detect a concurrent deployment replacing ours during public verification.
                            try:
                                final_app = api("GET", "")
                            except Exception:
                                last_failure = "unable to verify final active deployment"
                            else:
                                active_id = (final_app.get("app", {}).get("active_deployment") or {}).get("id")
                                if active_id != deployment_id:
                                    raise ValueError("Active deployment changed during verification")
                                return
        sleep(poll_interval)
    raise ValueError(f"Deployment {deployment_id} failed live verification: {last_failure}")


def deploy(
    api,
    *,
    app_id,
    app_name,
    web_name,
    job_name,
    repository,
    digest,
    expected_version=None,
    public_base_url=None,
    http_get=None,
    timeout_seconds=1800,
    poll_interval=10,
    sleep=time.sleep,
    clock=time.monotonic,
):
    before = api("GET", "")
    payload = update_spec(before, app_id=app_id, app_name=app_name, web_name=web_name,
                          job_name=job_name, repository=repository, digest=digest)
    after = api("PUT", "", payload)
    # Validate accepted identities, same digest and preserved complete spec.
    accepted = copy.deepcopy(after["app"]["spec"])
    if "vpc" in payload["spec"]:
        # GET/PUT responses may expose the attachment outside spec.
        accepted["vpc"] = {"id": (accepted.get("vpc") or after["app"].get("vpc") or {}).get("id")}
    if accepted != payload["spec"]:
        raise ValueError("API returned a different app spec; inspect deployment before retrying")
    deployment_id = new_deployment_id(before, after)
    deadline = clock() + timeout_seconds
    phase = None
    while clock() < deadline:
        try:
            deployment = api("GET", f"/deployments/{deployment_id}")["deployment"]
        except Exception:
            sleep(poll_interval)
            continue
        if deployment.get("id", deployment_id) != deployment_id:
            raise ValueError("Deployment response ID mismatch")
        phase = deployment["phase"]
        if phase == "ACTIVE":
            break
        if phase in {"ERROR", "CANCELED", "SUPERSEDED"}:
            raise ValueError(f"Deployment ended in {phase}")
        sleep(poll_interval)
    if phase != "ACTIVE":
        raise ValueError("Deployment timed out; inspect app before retrying")
    target_url = public_base_url or after["app"].get("live_url") or before["app"].get("live_url")
    if expected_version is not None:
        if not target_url or http_get is None:
            raise ValueError("Live verification requires an HTTPS public URL and HTTP client")
        verify_live_deployment(
            api,
            http_get,
            deployment_id=deployment_id,
            public_base_url=target_url,
            expected_version=expected_version,
            deadline=deadline,
            sleep=sleep,
            clock=clock,
            poll_interval=poll_interval,
        )
    return deployment_id


def main():
    if os.getenv("DO_DEPLOY_ENABLED") != "true":
        raise ValueError("DigitalOcean deployment is disabled")
    token = os.environ["DIGITALOCEAN_ACCESS_TOKEN"]
    app_id = os.environ["DO_APP_ID"]
    if not re.fullmatch(r"[a-f0-9-]{36}", app_id):
        raise ValueError("Invalid app ID")

    def api(method, suffix, data=None):
        request = Request(f"https://api.digitalocean.com/v2/apps/{app_id}{suffix}", method=method,
                          data=json.dumps(data).encode() if data else None,
                          headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        with urlopen(request, timeout=30) as response:
            return json.load(response)

    def http_get(url):
        request = Request(url, method="GET")
        with urlopen(request, timeout=30) as response:
            return response.read()

    expected_version = os.getenv("EXPECTED_VERSION") or None
    identifier = deploy(
        api,
        app_id=app_id,
        app_name=os.environ["DO_APP_NAME"],
        web_name=os.environ["DO_WEB_NAME"],
        job_name=os.environ["DO_MIGRATION_NAME"],
        repository=os.environ["IMAGE_REPOSITORY"],
        digest=os.environ["IMAGE_DIGEST"],
        expected_version=expected_version,
        public_base_url=os.getenv("DO_PUBLIC_BASE_URL") or None,
        http_get=http_get,
    )
    status = "active and verified" if expected_version else "active"
    print(f"Deployment {identifier} is {status}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # HTTP bodies may contain encrypted env settings; never dump them.
        print(f"Deployment failed ({type(exc).__name__}); inspect App Platform before retrying", file=sys.stderr)
        raise SystemExit(1)
