"""
Tests for the FastAPI control API.
"""
import pytest
from fastapi.testclient import TestClient

from api_service.app import app, controller_state, ControllerState


@pytest.fixture(autouse=True)
def reset_state():
    """Reset shared state before each test."""
    controller_state.__init__()
    yield


client = TestClient(app)


class TestGetRate:

    def test_default_response(self):
        resp = client.get("/rate")
        assert resp.status_code == 200
        data = resp.json()
        assert "allowed_rate" in data
        assert "state" in data
        assert "mode" in data
        assert data["mode"] == "auto"

    def test_rate_reflects_state(self):
        controller_state.allowed_rate = 42
        controller_state.state = "threshold_reached"
        resp = client.get("/rate")
        data = resp.json()
        assert data["allowed_rate"] == 42
        assert data["state"] == "threshold_reached"


class TestReport:

    def test_report_accepted(self):
        resp = client.post("/report", json={
            "tool": "ab",
            "current_rate": 10,
            "latency": 0.05,
            "errors": 0.01,
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "accepted"
        assert len(controller_state.tool_reports) == 1

    def test_multiple_reports_capped(self):
        for i in range(150):
            client.post("/report", json={
                "tool": "ab",
                "current_rate": i,
                "latency": 0.01,
                "errors": 0.0,
            })
        assert len(controller_state.tool_reports) <= 100


class TestOverride:

    def test_manual_override(self):
        resp = client.post("/override", json={
            "mode": "manual",
            "allowed_rate": 10,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["mode"] == "manual"
        assert data["allowed_rate"] == 10
        assert controller_state.state == "manual_override"

    def test_switch_back_to_auto(self):
        # First go manual
        client.post("/override", json={"mode": "manual", "allowed_rate": 10})
        # Then back to auto
        resp = client.post("/override", json={"mode": "auto"})
        assert resp.status_code == 200
        assert resp.json()["mode"] == "auto"
        assert controller_state.state == "normal"

    def test_manual_requires_rate(self):
        resp = client.post("/override", json={"mode": "manual"})
        assert resp.status_code == 400

    def test_invalid_mode_rejected(self):
        resp = client.post("/override", json={"mode": "invalid", "allowed_rate": 5})
        assert resp.status_code == 422


class TestHealth:

    def test_health_endpoint(self):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "healthy"


class TestMetricsEndpoint:

    def test_metrics_returns_data(self):
        controller_state.latest_metrics = {"cpu_usage": 45.0}
        resp = client.get("/metrics")
        assert resp.status_code == 200
        body = resp.text
        assert "controller_remote_cpu_usage 45.0" in body
        assert "controller_allowed_rate" in body

    def test_metrics_includes_total_reports(self):
        client.post("/report", json={"tool": "ab", "current_rate": 5, "latency": 0.01, "errors": 0.0})
        resp = client.get("/metrics")
        body = resp.text
        assert "controller_total_reports 1" in body

    def test_metrics_includes_per_tool_gauges(self):
        client.post("/report", json={"tool": "ab", "current_rate": 10, "latency": 0.05, "errors": 0.02})
        client.post("/report", json={"tool": "rudy", "current_rate": 8, "latency": 0.1, "errors": 0.0})
        resp = client.get("/metrics")
        body = resp.text
        assert 'controller_tool_report_rate{tool="ab"} 10' in body
        assert 'controller_tool_report_rate{tool="rudy"} 8' in body
        assert 'controller_tool_report_latency{tool="ab"} 0.05' in body
        assert 'controller_tool_report_errors{tool="ab"} 0.02' in body


class TestResultsEndpoint:

    def test_results_empty(self):
        resp = client.get("/results")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_reports"] == 0
        assert data["all_reports"] == []
        assert data["per_tool_summary"] == {}

    def test_results_with_reports(self):
        client.post("/report", json={"tool": "ab", "current_rate": 10, "latency": 0.05, "errors": 0.01})
        client.post("/report", json={"tool": "rudy", "current_rate": 8, "latency": 0.1, "errors": 0.0})
        resp = client.get("/results")
        data = resp.json()
        assert data["total_reports"] == 2
        assert "ab" in data["per_tool_summary"]
        assert "rudy" in data["per_tool_summary"]
        assert data["per_tool_summary"]["ab"]["current_rate"] == 10

    def test_results_export(self, tmp_path, monkeypatch):
        monkeypatch.setenv("RESULTS_DIR", str(tmp_path))
        client.post("/report", json={"tool": "ab", "current_rate": 5, "latency": 0.01, "errors": 0.0})
        resp = client.get("/results/export")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "exported"
        # Verify file was written
        import json
        result_file = tmp_path / "experiment_results.json"
        assert result_file.exists()
        contents = json.loads(result_file.read_text())
        assert contents["total_reports"] == 1


class TestLatestToolSnapshot:

    def test_snapshot_latest_wins(self):
        client.post("/report", json={"tool": "ab", "current_rate": 5, "latency": 0.01, "errors": 0.0})
        client.post("/report", json={"tool": "ab", "current_rate": 20, "latency": 0.02, "errors": 0.0})
        snapshot = controller_state.latest_tool_snapshot()
        assert snapshot["ab"]["current_rate"] == 20

    def test_snapshot_multi_tool(self):
        client.post("/report", json={"tool": "ab", "current_rate": 5, "latency": 0.01, "errors": 0.0})
        client.post("/report", json={"tool": "hulk_go", "current_rate": 10, "latency": 0.03, "errors": 0.0})
        snapshot = controller_state.latest_tool_snapshot()
        assert len(snapshot) == 2
        assert "ab" in snapshot
        assert "hulk_go" in snapshot

