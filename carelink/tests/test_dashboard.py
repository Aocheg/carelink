from fastapi.testclient import TestClient


def test_root_dashboard_endpoint_returns_html(client: TestClient):
    """
    Verify that the root endpoint serves the CareLink clinical web dashboard.
    """
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
    assert "CARELINK" in response.text
    assert "NEWS2" in response.text
    assert "AI Draft SBAR" in response.text
    assert "AI Longitudinal Chart" in response.text
    assert "Export FHIR R4" in response.text
    assert "Run Watchdog Scan" in response.text
    assert "Verify SHA-256 Chain" in response.text


def test_health_check_endpoint(client: TestClient):
    """
    Verify that GET /health returns service status.
    """
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "CARELINK"


def test_static_files_serving(client: TestClient):
    """
    Verify that the static assets mount serves index.html properly.
    """
    response = client.get("/static/index.html")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")


def test_dashboard_has_password_visibility_toggles(client: TestClient):
    """
    Verify that password inputs include visibility toggle buttons and handlers.
    """
    response = client.get("/")
    assert response.status_code == 200
    html = response.text
    assert 'id="gateway-password"' in html
    assert 'id="toggle-gateway-password"' in html
    assert "togglePasswordVisibility('gateway-password', this)" in html
    assert 'id="new-user-password"' in html
    assert 'id="toggle-new-user-password"' in html
    assert "togglePasswordVisibility('new-user-password', this)" in html
    assert "function togglePasswordVisibility(inputId, btn)" in html

