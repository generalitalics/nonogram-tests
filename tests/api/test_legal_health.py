"""Legal PDF allowlist / path traversal and health endpoints."""
import httpx
import pytest


@pytest.mark.parametrize(
    "doc",
    ["privacy-policy.pdf", "terms-of-service.pdf"],
)
def test_legal_pdf_allowlisted(http_client: httpx.Client, doc: str):
    resp = http_client.get(f"/legal/{doc}")
    assert resp.status_code == 200, resp.text
    assert "application/pdf" in resp.headers.get("content-type", "")
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.content[:4] == b"%PDF"


@pytest.mark.parametrize(
    "path",
    [
        "/legal/../.env",
        "/legal/..%2F.env",
        "/legal/not-a-real-doc.pdf",
        "/legal/privacy-policy",  # missing .pdf
        "/legal/privacy-policy.pdf.exe",
        "/legal/../../etc/passwd",
    ],
)
def test_legal_pdf_rejects_path_traversal_and_unknown(
    http_client: httpx.Client, path: str
):
    resp = http_client.get(path)
    assert resp.status_code == 404


def test_healthz(http_client: httpx.Client):
    resp = http_client.get("/healthz")
    assert resp.status_code == 200


def test_readyz(http_client: httpx.Client):
    resp = http_client.get("/readyz")
    assert resp.status_code == 200


def test_metrics_exposes_prometheus_text(http_client: httpx.Client):
    resp = http_client.get("/metrics")
    assert resp.status_code == 200
    body = resp.text
    # Basic prometheus exposition markers
    assert "# " in body or "http_" in body or "_total" in body
