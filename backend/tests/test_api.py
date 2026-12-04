"""API, WebSocket, CORS, validation, and concurrency tests for FastAPI app."""

import asyncio
import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas.telemetry import TelemetryFrame


def test_health_and_cors_restriction() -> None:
    app = create_app(seed=42, sample_rate_hz=20.0, start_background_loop=False)
    with TestClient(app) as client:
        resp = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        assert resp.status_code == 200
        assert resp.json()["source"] == "simulated"
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"

        bad_origin = client.get("/api/health", headers={"Origin": "https://untrusted.example"})
        assert bad_origin.status_code == 200
        assert "access-control-allow-origin" not in bad_origin.headers


def test_motor_lifecycle_and_error_status_codes() -> None:
    app = create_app(seed=42, sample_rate_hz=20.0, start_background_loop=False)
    with TestClient(app) as client:
        # Stop while STOPPED -> 409
        r_stop_bad = client.post("/api/motor/stop")
        assert r_stop_bad.status_code == 409

        # Start -> STARTING
        r_start = client.post("/api/motor/start")
        assert r_start.status_code == 200
        assert r_start.json()["motor_state"] == "STARTING"

        # Start again while STARTING -> 409
        r_start_dup = client.post("/api/motor/start")
        assert r_start_dup.status_code == 409

        # Bad load -> 422
        assert client.post("/api/motor/load", json={"load_percent": 150.0}).status_code == 422
        assert client.post("/api/motor/load", json={"load_percent": -1.0}).status_code == 422
        assert client.post("/api/motor/load", json={}).status_code == 422

        # Valid load -> 200
        r_load = client.post("/api/motor/load", json={"load_percent": 95.0})
        assert r_load.status_code == 200
        assert r_load.json()["load_setpoint_percent"] == 95.0

        # Stop -> STOPPING
        r_stop = client.post("/api/motor/stop")
        assert r_stop.status_code == 200
        assert r_stop.json()["motor_state"] == "STOPPING"

        # Reset -> STOPPED
        r_reset = client.post("/api/motor/reset")
        assert r_reset.status_code == 200
        assert r_reset.json()["motor_state"] == "STOPPED"


def test_faults_diagnostics_and_ml_status_endpoints() -> None:
    app = create_app(seed=42, sample_rate_hz=20.0, start_background_loop=False)
    with TestClient(app) as client:
        r_list = client.get("/api/faults")
        assert r_list.status_code == 200
        assert len(r_list.json()["available_faults"]) == 7

        # Unknown fault -> 404
        r_unknown = client.post(
            "/api/faults/activate",
            json={"fault_type": "flux_capacitor", "severity": 0.5},
        )
        assert r_unknown.status_code == 404

        # Invalid severity -> 422
        r_bad_sev = client.post(
            "/api/faults/activate",
            json={"fault_type": "overload", "severity": 1.5},
        )
        assert r_bad_sev.status_code == 422

        # Activate valid fault -> 200
        r_act = client.post(
            "/api/faults/activate",
            json={"fault_type": "phase_imbalance", "severity": 0.8},
        )
        assert r_act.status_code == 200
        assert r_act.json()["active_fault"] == "phase_imbalance"
        assert r_act.json()["fault_severity"] == 0.8

        # Clear fault -> normal
        r_clr = client.post("/api/faults/clear")
        assert r_clr.status_code == 200
        assert r_clr.json()["active_fault"] == "normal"

        # Telemetry, diagnostics, ml/status
        r_tel = client.get("/api/motor/telemetry")
        assert r_tel.status_code == 200
        TelemetryFrame.model_validate(r_tel.json())
        assert r_tel.json()["source"] == "simulated"

        r_diag = client.get("/api/diagnostics")
        assert r_diag.status_code == 200
        assert r_diag.json()["source"] == "simulated"
        assert r_diag.json()["health_status"] in ("healthy", "warning", "critical")

        r_ml = client.get("/api/ml/status")
        assert r_ml.status_code == 200
        assert r_ml.json()["source"] == "simulated"


def test_websocket_telemetry_stream() -> None:
    app = create_app(seed=42, sample_rate_hz=25.0, start_background_loop=True)
    with TestClient(app) as client:
        client.post("/api/motor/start")
        with client.websocket_connect("/ws/telemetry") as ws:
            frames = [ws.receive_json() for _ in range(4)]
        assert len(frames) == 4
        for raw in frames:
            parsed = TelemetryFrame.model_validate(raw)
            assert parsed.source == "simulated"
        assert frames[-1]["sequence"] >= frames[0]["sequence"]


@pytest.mark.anyio
async def test_concurrent_api_requests_and_stepping() -> None:
    app = create_app(seed=99, sample_rate_hz=20.0, start_background_loop=False)
    mgr = app.state.sim_manager
    await mgr.start_motor()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        async def step_many() -> None:
            for _ in range(30):
                await mgr.step_once()
                await asyncio.sleep(0.002)

        async def load_worker(idx: int) -> int:
            r = await client.post("/api/motor/load", json={"load_percent": 40.0 + (idx % 60)})
            return r.status_code

        async def fault_worker(idx: int) -> int:
            ft = "rotor_imbalance" if idx % 2 == 0 else "normal"
            sev = 0.6 if ft != "normal" else 0.0
            r = await client.post("/api/faults/activate", json={"fault_type": ft, "severity": sev})
            return r.status_code

        async def read_worker() -> int:
            r1 = await client.get("/api/motor/telemetry")
            r2 = await client.get("/api/diagnostics")
            assert r1.json()["source"] == "simulated"
            assert r2.json()["source"] == "simulated"
            return r1.status_code

        tasks = [step_many()]
        tasks.extend(load_worker(i) for i in range(20))
        tasks.extend(fault_worker(i) for i in range(15))
        tasks.extend(read_worker() for _ in range(25))

        results = await asyncio.gather(*tasks)
        status_codes = [res for res in results if isinstance(res, int)]
        assert all(code == 200 for code in status_codes)
