import pytest
import requests
from unittest.mock import patch, MagicMock
from tool_adapters import hulk_go_adapter, hulk_python_adapter, pyloris_adapter, slowloris_adapter


class TestHulkGoAdapter:
    @patch("tool_adapters.hulk_go_adapter.requests.get")
    def test_get_allowed_rate_success(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"allowed_rate": 50, "state": "attack", "mode": "auto"}
        mock_get.return_value = mock_resp

        result = hulk_go_adapter.get_allowed_rate("http://dummy")
        assert result["allowed_rate"] == 50
        mock_get.assert_called_once()

    @patch("tool_adapters.hulk_go_adapter.requests.get")
    def test_get_allowed_rate_failure(self, mock_get):
        mock_get.side_effect = requests.RequestException("Connection error")
        result = hulk_go_adapter.get_allowed_rate("http://dummy")
        assert result["allowed_rate"] == 1
        assert result["state"] == "unknown"


class TestHulkPythonAdapter:
    @patch("tool_adapters.hulk_python_adapter.requests.get")
    def test_get_allowed_rate_success(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"allowed_rate": 20, "state": "attack", "mode": "auto"}
        mock_get.return_value = mock_resp

        result = hulk_python_adapter.get_allowed_rate("http://dummy")
        assert result["allowed_rate"] == 20


class TestPylorisAdapter:
    @patch("tool_adapters.pyloris_adapter.requests.post")
    def test_report_metrics(self, mock_post):
        pyloris_adapter.report_metrics("http://dummy", 100, 0.5, 0.01)
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        assert kwargs["json"]["tool"] == "pyloris"
        assert kwargs["json"]["current_rate"] == 100
        assert kwargs["json"]["latency"] == 0.5


class TestSlowlorisAdapter:
    @patch("tool_adapters.slowloris_adapter.requests.post")
    def test_report_metrics(self, mock_post):
        slowloris_adapter.report_metrics("http://dummy", 50, 1.2, 0.05)
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        assert kwargs["json"]["tool"] == "slowloris"
        assert kwargs["json"]["current_rate"] == 50
        assert kwargs["json"]["latency"] == 1.2
