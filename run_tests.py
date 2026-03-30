#!/usr/bin/env python3
"""
Integrated test runner for all DDOS tool adapters.

Exercises each tool adapter sequentially against the live controller,
collects results, and exports them as JSON.

Usage:
    # With controller running (docker compose up -d):
    python3 run_tests.py

    # Standalone (no Docker, no controller — uses simulation mode):
    python3 run_tests.py --simulate
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("test_runner")

# ── Configuration ────────────────────────────────────────────────────

DEFAULT_CONTROLLER = "http://localhost:8000"
DEFAULT_TARGET = "http://task2-target:80/"
RESULTS_DIR = Path("results")

# All 10 tools in the pipeline
ALL_TOOLS = [
    {
        "name": "ab",
        "adapter": "tool_adapters/ab_adapter.py",
        "docker_capable": True,
        "cli_args": ["--rounds", "1", "--no-docker", "--interval", "1"],
    },
    {
        "name": "rudy",
        "adapter": "tool_adapters/rudy_adapter.py",
        "docker_capable": True,
        "cli_args": ["--rounds", "1", "--no-docker", "--interval", "1"],
    },
    {
        "name": "torshammer",
        "adapter": "tool_adapters/torshammer_adapter.py",
        "docker_capable": True,
        "cli_args": ["--rounds", "1", "--no-docker", "--interval", "1", "--duration", "5"],
    },
    {
        "name": "hulk_go",
        "adapter": "tool_adapters/hulk_go_adapter.py",
        "docker_capable": True,
        "cli_args": ["--rounds", "1", "--no-docker", "--interval", "1", "--duration", "5"],
    },
    {
        "name": "hulk_python",
        "adapter": "tool_adapters/hulk_python_adapter.py",
        "docker_capable": True,
        "cli_args": ["--rounds", "1", "--no-docker", "--interval", "1", "--duration", "5"],
    },
    {
        "name": "pyloris",
        "adapter": "tool_adapters/pyloris_adapter.py",
        "docker_capable": True,
        "cli_args": ["--rounds", "1", "--no-docker", "--interval", "1", "--duration", "5"],
    },
    {
        "name": "slowloris",
        "adapter": "tool_adapters/slowloris_adapter.py",
        "docker_capable": True,
        "cli_args": ["--rounds", "1", "--no-docker", "--interval", "1", "--duration", "5"],
    },
    {
        "name": "goldeneye",
        "adapter": "tool_adapters/goldeneye_adapter.py",
        "docker_capable": True,
        "cli_args": ["--rounds", "1", "--no-docker", "--interval", "1"],
    },
    {
        "name": "hoic",
        "adapter": "tool_adapters/hoic_adapter.py",
        "docker_capable": False,   # GUI-only, simulation only in headless mode
        "cli_args": ["--rounds", "1", "--interval", "1"],
    },
    {
        "name": "loic",
        "adapter": "tool_adapters/loic_adapter.py",
        "docker_capable": False,
        "cli_args": ["--rounds", "1", "--interval", "1"],
    },
]


# ── Helpers ──────────────────────────────────────────────────────────

def check_controller(url: str) -> bool:
    """Return True if the controller is reachable."""
    try:
        resp = requests.get(f"{url}/health", timeout=3)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def simulate_tool_report(controller_url: str, tool_name: str) -> dict:
    """Simulate a tool run by directly posting a report to the controller."""
    import random
    rate = random.randint(1, 50)
    latency = round(random.uniform(0.001, 0.5), 4)
    errors = round(random.uniform(0.0, 0.05), 4)

    # Query rate first
    try:
        rate_resp = requests.get(f"{controller_url}/rate", timeout=5)
        rate_data = rate_resp.json()
        rate = rate_data.get("allowed_rate", rate)
    except requests.RequestException:
        pass

    # Post report
    report = {
        "tool": tool_name,
        "current_rate": rate,
        "latency": latency,
        "errors": errors,
    }
    try:
        resp = requests.post(f"{controller_url}/report", json=report, timeout=5)
        resp.raise_for_status()
        return {"status": "ok", "tool": tool_name, "report": report}
    except requests.RequestException as e:
        return {"status": "error", "tool": tool_name, "error": str(e)}


def run_tool_test(tool: dict, controller_url: str, target_url: str, simulate: bool) -> dict:
    """Run a single tool test and return the result."""
    name = tool["name"]
    start = time.time()

    if simulate or not tool["docker_capable"]:
        # Simulate: just post a report directly
        result = simulate_tool_report(controller_url, name)
        elapsed = round(time.time() - start, 3)
        result["elapsed_seconds"] = elapsed
        result["method"] = "simulated"
        return result

    # 1. Prepare command
    adapter = tool["adapter"]
    args = [sys.executable, adapter, "--controller", controller_url, "--target", target_url]
    args.extend(tool.get("cli_args", []))

    # 2. Execute adapter
    try:
        logger.info("Executing adapter: %s", " ".join(args))
        subprocess.run(args, capture_output=True, text=True, timeout=120, check=True)
        
        # 3. Verify controller received the report
        time.sleep(1) # Give it a second to process
        resp = requests.get(f"{controller_url}/results", timeout=5)
        data = resp.json()
        snapshot = data.get("per_tool_summary", {})
        
        if name in snapshot:
            elapsed = round(time.time() - start, 3)
            return {
                "status": "ok",
                "tool": name,
                "report": snapshot[name],
                "elapsed_seconds": elapsed,
                "method": "adapter_executed"
            }
        else:
            return {"status": "error", "tool": name, "error": "Report not found in controller results", "method": "adapter_executed"}

    except subprocess.CalledProcessError as e:
        return {"status": "error", "tool": name, "error": f"Adapter failed: {e.stderr}", "method": "adapter_executed"}
    except Exception as e:
        return {"status": "error", "tool": name, "error": str(e), "method": "adapter_executed"}


# ── Main ─────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Integrated DDOS tool test runner")
    parser.add_argument("--controller", default=DEFAULT_CONTROLLER, help="Controller URL")
    parser.add_argument("--target", default=DEFAULT_TARGET, help="Target URL")
    parser.add_argument("--simulate", action="store_true",
                        help="Simulate all tools (no Docker required)")
    parser.add_argument("--output", default="results/experiment_results.json",
                        help="Output JSON path")
    args = parser.parse_args()

    print("=" * 72)
    print("  DDOS Pipeline — Integrated Tool Test Runner")
    print("=" * 72)
    print()

    # Check controller
    if not check_controller(args.controller):
        logger.error("Controller not reachable at %s", args.controller)
        logger.info("Tip: run 'docker compose up -d' first, or use --simulate")
        sys.exit(1)

    logger.info("Controller healthy at %s", args.controller)
    print()

    # Run tests
    results = []
    for tool in ALL_TOOLS:
        name = tool["name"]
        print(f"  [{len(results)+1:2d}/10]  Testing {name:20s} ... ", end="", flush=True)

        result = run_tool_test(tool, args.controller, args.target, args.simulate)
        results.append(result)

        status = result.get("status", "unknown")
        elapsed = result.get("elapsed_seconds", 0)
        method = result.get("method", "unknown")
        icon = "✅" if status == "ok" else "❌"
        print(f"{icon}  {status:8s}  ({method}, {elapsed:.3f}s)")

    print()

    # Export results via controller API
    try:
        export_resp = requests.get(f"{args.controller}/results/export", timeout=10)
        export_data = export_resp.json()
        logger.info("Controller exported results to: %s", export_data.get("path", "unknown"))
    except requests.RequestException as e:
        logger.warning("Could not export via controller API: %s", e)

    # Also save our own test runner results
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    full_results = {
        "test_run_at": datetime.now(timezone.utc).isoformat(),
        "controller_url": args.controller,
        "target_url": args.target,
        "tools_tested": len(results),
        "tools_passed": sum(1 for r in results if r.get("status") == "ok"),
        "tools_failed": sum(1 for r in results if r.get("status") != "ok"),
        "tool_results": results,
    }

    # Fetch full results from controller
    try:
        ctrl_resp = requests.get(f"{args.controller}/results", timeout=10)
        full_results["controller_results"] = ctrl_resp.json()
    except requests.RequestException:
        pass

    output_path.write_text(json.dumps(full_results, indent=2, default=str))
    logger.info("Test results saved to: %s", output_path)

    # Summary
    print()
    print("=" * 72)
    passed = full_results["tools_passed"]
    failed = full_results["tools_failed"]
    total = full_results["tools_tested"]
    print(f"  Results: {passed}/{total} passed, {failed} failed")
    print(f"  JSON:    {output_path}")
    print(f"  Grafana: http://localhost:3000  (admin/admin)")
    print("=" * 72)

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
