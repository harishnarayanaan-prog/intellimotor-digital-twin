"""API, WebSocket, CORS, validation, and concurrency tests for FastAPI app."""

import asyncio
import httpx
import pytest
from fastapi.testclient import TestClient

from pathlib import Path

from app.api.state import SimulationManager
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


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"load_percent": -0.1}, id="load_below_zero_422"),
        pytest.param({"load_percent": 120.1}, id="load_above_120_422"),
        pytest.param({}, id="load_missing_field_422"),
        pytest.param({"load_percent": 50.0, "unexpected": True}, id="load_extra_field_422"),
    ],
)
def test_load_validation_422(payload: dict) -> None:
    app = create_app(seed=42, sample_rate_hz=20.0, start_background_loop=False)
    with TestClient(app) as client:
        assert client.post("/api/motor/load", json=payload).status_code == 422


@pytest.mark.parametrize(
    ("payload", "expected_status"),
    [
        pytest.param({"fault_type": "overload", "severity": -0.1}, 422, id="severity_below_zero_422"),
        pytest.param({"fault_type": "overload", "severity": 1.1}, 422, id="severity_above_one_422"),
        pytest.param({"fault_type": "overload"}, 422, id="fault_missing_severity_422"),
        pytest.param({"severity": 0.5}, 422, id="fault_missing_type_422"),
        pytest.param(
            {"fault_type": "overload", "severity": 0.5, "extra": 1},
            422,
            id="fault_extra_field_422",
        ),
        pytest.param({"fault_type": "flux_capacitor", "severity": 0.5}, 404, id="unknown_fault_404"),
    ],
)
def test_fault_activate_validation_and_unknown_type(
    payload: dict, expected_status: int
) -> None:
    app = create_app(seed=42, sample_rate_hz=20.0, start_background_loop=False)
    with TestClient(app) as client:
        assert client.post("/api/faults/activate", json=payload).status_code == expected_status


@pytest.mark.parametrize(
    ("setup_actions", "action", "expected_status"),
    [
        pytest.param([], "stop", 409, id="stop_while_stopped_409"),
        pytest.param(["start"], "start", 409, id="start_while_starting_409"),
        pytest.param(["start", "stop"], "stop", 409, id="stop_while_stopping_409"),
        pytest.param(["start"], "reset", 200, id="reset_from_starting_200"),
        pytest.param([], "reset", 200, id="reset_from_stopped_200"),
    ],
)
def test_state_transition_status_codes(
    setup_actions: list[str], action: str, expected_status: int
) -> None:
    app = create_app(seed=42, sample_rate_hz=20.0, start_background_loop=False)
    with TestClient(app) as client:
        for pre in setup_actions:
            assert client.post(f"/api/motor/{pre}").status_code == 200
        assert client.post(f"/api/motor/{action}").status_code == expected_status


@pytest.mark.parametrize(
    ("origin", "allowed"),
    [
        pytest.param("http://localhost:5173", True, id="cors_allow_localhost_5173"),
        pytest.param("http://127.0.0.1:5173", True, id="cors_allow_127_5173"),
        pytest.param("https://untrusted.example", False, id="cors_deny_untrusted"),
        pytest.param("http://evil.local:5173", False, id="cors_deny_evil_local"),
    ],
)
def test_cors_allow_and_deny(origin: str, allowed: bool) -> None:
    app = create_app(seed=42, sample_rate_hz=20.0, start_background_loop=False)
    with TestClient(app) as client:
        resp = client.get("/api/health", headers={"Origin": origin})
        assert resp.status_code == 200
        if allowed:
            assert resp.headers.get("access-control-allow-origin") == origin
        else:
            assert "access-control-allow-origin" not in resp.headers


def test_websocket_message_schema_fields() -> None:
    app = create_app(seed=42, sample_rate_hz=25.0, start_background_loop=True)
    with TestClient(app) as client:
        client.post("/api/motor/start")
        with client.websocket_connect("/ws/telemetry") as ws:
            msg = ws.receive_json()

        for key in (
            "source",
            "sequence",
            "timestamp",
            "motor_state",
            "active_fault",
            "phase_currents_a",
            "alerts",
        ):
            assert key in msg
        assert msg["source"] == "simulated"
        assert set(msg["phase_currents_a"].keys()) == {"phase_a_a", "phase_b_a", "phase_c_a"}
        TelemetryFrame.model_validate(msg)


def test_motor_status_and_untrained_ml_status_branch(tmp_path: Path) -> None:
    app = create_app(seed=42, sample_rate_hz=20.0, start_background_loop=False)
    app.state.sim_manager = SimulationManager(
        seed=42, sample_rate_hz=20.0, model_dir=tmp_path
    )
    with TestClient(app) as client:
        st = client.get("/api/motor/status")
        assert st.status_code == 200
        assert st.json()["source"] == "simulated"

        ml = client.get("/api/ml/status")
        assert ml.status_code == 200
        assert ml.json()["trained"] is False
        assert ml.json()["model_loaded"] is False


def test_frontend_use_motor_api_contract_bodies() -> None:
    """Validate exact request bodies sent by frontend/src/hooks/useMotorApi.ts."""
    app = create_app(seed=42, sample_rate_hz=20.0, start_background_loop=False)
    with TestClient(app) as client:
        assert client.post("/api/motor/start").status_code == 200
        assert client.post("/api/motor/load", json={"load_percent": 75}).status_code == 200
        assert (
            client.post(
                "/api/faults/activate",
                json={"fault_type": "overheating", "severity": 0.7},
            ).status_code
            == 200
        )
        assert client.post("/api/faults/clear").status_code == 200
        assert client.post("/api/motor/stop").status_code == 200
        assert client.post("/api/motor/reset").status_code == 200
