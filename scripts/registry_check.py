"""Authenticated GHCR absence check; fail closed on denied/unknown responses."""
import base64
import json
import os
import re
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def require_absent(repository, version, actor, secret, *, request=urlopen):
    if not re.fullmatch(r"[a-z0-9_.-]+/[a-z0-9_.-]+", repository):
        raise ValueError("Invalid GHCR repository")
    if not re.fullmatch(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version):
        raise ValueError("Invalid version")
    credentials = base64.b64encode(f"{actor}:{secret}".encode()).decode()
    query = urlencode({"service": "ghcr.io", "scope": f"repository:{repository}:pull,push"})
    with request(Request(f"https://ghcr.io/token?{query}", headers={"Authorization": f"Basic {credentials}"}), timeout=30) as response:
        token = json.load(response)["token"]
    manifest = Request(f"https://ghcr.io/v2/{repository}/manifests/{version}", headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json",
    })
    try:
        with request(manifest, timeout=30):
            pass
    except HTTPError as exc:
        if exc.code == 404:
            return
        raise ValueError("Registry access is uncertain") from None
    raise ValueError("Image version already exists")


if __name__ == "__main__":
    try:
        require_absent(os.environ["IMAGE_REPOSITORY"], os.environ["VERSION"],
                       os.environ["GITHUB_ACTOR"], os.environ["GH_TOKEN"])
    except Exception:
        print("Registry preflight failed: existing image or uncertain access; refusing publication", file=sys.stderr)
        raise SystemExit(1)
