from io import BytesIO
from urllib.error import HTTPError
import pytest
from scripts.registry_check import require_absent


@pytest.mark.parametrize("status,absent", [(404, True), (200, False), (401, False), (403, False), (500, False)])
def test_only_authenticated_not_found_allows_first_publication(status, absent):
    calls = []
    def request(req, timeout):
        calls.append(req)
        if len(calls) == 1:
            return BytesIO(b'{"token":"scoped-token"}')
        assert req.headers["Authorization"] == "Bearer scoped-token"
        if status != 200:
            raise HTTPError(req.full_url, status, "response", {}, None)
        return BytesIO(b'{}')
    if absent:
        require_absent("example/starter", "v0.1.0", "test", "secret", request=request)
    else:
        with pytest.raises(ValueError):
            require_absent("example/starter", "v0.1.0", "test", "secret", request=request)
    assert len(calls) == 2


def test_denied_token_never_counts_as_missing_image():
    def denied(req, timeout):
        raise HTTPError(req.full_url, 403, "denied", {}, None)
    with pytest.raises(HTTPError):
        require_absent("example/starter", "v0.1.0", "test", "secret", request=denied)
