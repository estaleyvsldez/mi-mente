"""STANLEY QUANT por la API: datos con procedencia, permisos por rol, simulación y CORE."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from stanley.quant.engine import QuantError
from stanley.quant.execution import OrderIn

from .conftest import API, data

Q = f"{API}/quant"
S = "X-Stanley-Session"
PASSWORD = "clave-de-pruebas-quant-2026"  # noqa: S105  # pragma: allowlist secret
CSV = (
    b"Date,Open,High,Low,Close,Volume\n"
    + b"".join(
        f"2024-01-15 09:{30 + i:02d},{100 + i * 0.25},{100.5 + i * 0.25},{99.75 + i * 0.25},"
        f"{100.25 + i * 0.25},{10 + i}\n".encode()
        for i in range(25)
    )
    + b"2024-01-15 09:40,1,1,1,1,1\n"  # duplicado en conflicto con la fila de 09:40
)


def _user(client: TestClient, username: str, role: str) -> dict[str, str]:
    user = data(
        client.post(
            f"{API}/users", json={"username": username, "display_name": username, "role": role}
        )
    )
    reset = client.post(f"{API}/security/users/{user['id']}/password", json={"password": PASSWORD})
    assert reset.status_code == 200, reset.text
    login = client.post(f"{API}/auth/login", json={"username": username, "password": PASSWORD})
    return {S: data(login)["token"]}


def _synthetic(client: TestClient, **extra: Any) -> dict[str, Any]:
    body = {"kind": "bars", "symbol": "ES", "seed": 3, "count": 3000, "price": 5000} | extra
    response = client.post(f"{Q}/data/synthetic", json=body)
    assert response.status_code == 201, response.text
    return dict(data(response))


def test_status_is_honest_about_realtime_and_execution(client: TestClient) -> None:
    status = data(client.get(f"{Q}/status"))
    assert "tiempo real" in status["realtime_note"].lower()
    assert "deshabilitada" in status["execution"]["live"].lower()
    providers = {p["name"]: p for p in data(client.get(f"{Q}/providers"))}
    available = [p for p in providers.values() if p["status"] == "available"]
    assert available
    assert all(p["freshness"] != "realtime" for p in available)
    assert all(p["status"] == "pending" for p in providers.values() if p["freshness"] == "realtime")
    assert data(client.get(f"{Q}/datasets")) == []


def test_import_validates_and_records_provenance(client: TestClient) -> None:
    params = {
        "kind": "bars",
        "symbol": "ES",
        "timezone": "America/New_York",
        "source": "Export de prueba",
    }
    response = client.post(
        f"{Q}/data/import", params=params, content=CSV, headers={"Content-Type": "text/csv"}
    )
    assert response.status_code == 201, response.text
    imported = data(response)
    assert imported["quality"]["duplicate_conflicts"] == 1
    assert imported["rows"] == 24  # 25 filas − la de 09:40 en conflicto
    assert imported["synthetic"] is False
    assert imported["freshness"] == "historical"
    assert imported["start"] == "2024-01-15T14:30:00+00:00"
    assert len(imported["sha256"]) == 64
    again = client.post(
        f"{Q}/data/import", params=params, content=CSV, headers={"Content-Type": "text/csv"}
    )
    assert again.status_code == 422
    assert "ya está importado" in again.text
    no_source = client.post(f"{Q}/data/import", params=params | {"source": " "}, content=CSV)
    assert no_source.status_code == 422


def test_import_by_authorized_path_only(client: TestClient) -> None:
    computer = client.app.state.stanley.modules.get("computer")  # type: ignore[attr-defined]
    target = computer.files.workspace / "ES_1m.csv"
    target.write_bytes(CSV)
    body = {
        "path": "ES_1m.csv",
        "kind": "bars",
        "symbol": "ES",
        "timezone": "America/New_York",
        "source": "Export de prueba",
    }
    imported = client.post(f"{Q}/data/import-file", json=body)
    assert imported.status_code == 201, imported.text
    assert data(imported)["file_name"] == "ES_1m.csv"
    outside = client.post(f"{Q}/data/import-file", json=body | {"path": "/etc/passwd"})
    assert outside.status_code == 403
    missing = client.post(f"{Q}/data/import-file", json=body | {"path": "no-existe.csv"})
    assert missing.status_code == 404


def test_options_and_macro_imports(client: TestClient) -> None:
    """Cadena y calendario de PRUEBA escritos para el test (no son datos de mercado reales)."""
    chain = (
        b"timestamp,expiration,strike,right,bid,ask,volume,open_interest,underlying_price\n"
        b"2024-06-03 10:00,2024-06-21,100,C,2.0,2.2,5000,1000,100\n"
        b"2024-06-03 10:00,2024-06-21,95,P,0.5,0.6,1000,4000,100\n"
    )
    params = {
        "kind": "options",
        "symbol": "TEST",
        "timezone": "America/New_York",
        "source": "Prueba",
    }
    imported = client.post(f"{Q}/data/import", params=params, content=chain)
    assert imported.status_code == 201, imported.text
    analysis = data(client.get(f"{Q}/options/{data(imported)['id']}"))
    assert analysis["contracts"] == 2
    assert analysis["put_call_volume_ratio"] == 0.2
    assert "No se infiere dirección" in analysis["interpretation"]
    assert analysis["unusual_activity"][0]["iv_computed"] is not None
    calendar = b"event,datetime,actual,forecast,previous\nCPI,2024-01-02 09:30,3.1,3.2,3.4\n"
    macro_params = {
        "kind": "macro",
        "timezone": "America/New_York",
        "source": "Prueba (inventado para el test)",
    }
    assert client.post(f"{Q}/data/import", params=macro_params, content=calendar).status_code == 201
    events = data(client.get(f"{Q}/macro", params={"days": 365}))["events"]
    assert events[0]["ts"] == "2024-01-02T14:30:00+00:00"
    assert events[0]["source"].startswith("Prueba")
    ds = _synthetic(client)  # empieza el 2024-01-02 a las 14:30 UTC: contiene el evento
    reaction = data(
        client.post(f"{Q}/macro/reaction", json={"dataset_id": ds["id"], "codes": ["CPI"]})
    )
    assert reaction["limitations"]


def test_full_research_cycle_with_synthetic_data(client: TestClient) -> None:
    ds = _synthetic(client)
    assert ds["synthetic"] is True
    assert ds["quality"]["trend_regimes"] is False
    overview = data(client.get(f"{Q}/datasets/{ds['id']}/overview"))
    assert overview["trend"]["criterion"]
    technical = data(client.get(f"{Q}/datasets/{ds['id']}/technical", params={"last": 200}))
    assert len(technical["series"]["rsi14"]) == 200
    strategy = data(
        client.post(
            f"{Q}/strategies",
            json={
                "name": "Cruce",
                "entry_long": "crosses_above(ema(close, 9), ema(close, 21))",
                "exit_long": "crosses_below(ema(close, 9), ema(close, 21))",
            },
        )
    )
    run = data(
        client.post(f"{Q}/backtests", json={"dataset_id": ds["id"], "strategy_id": strategy["id"]})
    )
    assert run["synthetic"] is True
    assert any("SINTÉTICOS" in w for w in run["warnings"])
    assert any("no garantiza" in w for w in run["warnings"])
    assert run["result"]["lookahead_check"]["ok"] is True
    assert run["datasets"][0]["sha256"] == ds["sha256"]
    assert run["code_version"].startswith(data(client.get(f"{Q}/status"))["code_version"])
    again = data(
        client.post(f"{Q}/backtests", json={"dataset_id": ds["id"], "strategy_id": strategy["id"]})
    )
    assert again["result"]["metrics"] == run["result"]["metrics"]  # reproducible
    interpretation = data(client.post(f"{Q}/runs/{run['id']}/interpret", json={"question": ""}))
    assert interpretation["verification"]["unverified"] == []
    split = data(
        client.post(
            f"{Q}/backtests",
            json={"dataset_id": ds["id"], "strategy_id": strategy["id"], "train_fraction": 0.7},
        )
    )
    assert split["kind"] == "train_test"
    memory = data(client.get(f"{Q}/memory"))
    assert any(m["kind"] == "backtest" for m in memory["memories"])
    compare = data(client.post(f"{Q}/runs/compare", json={"run_ids": [run["id"], again["id"]]}))
    assert len(compare["runs"]) == 2


def test_walkforward_and_study_endpoints(client: TestClient) -> None:
    ds = _synthetic(client, count=4000)
    template = {
        "name": "Cruce",
        "entry_long": "crosses_above(ema(close, {f}), ema(close, 21))",
        "exit_long": "crosses_below(ema(close, {f}), ema(close, 21))",
    }
    wf = client.post(
        f"{Q}/walkforward",
        json={
            "dataset_id": ds["id"],
            "template": template,
            "params": {"f": [5, 9]},
            "train_bars": 1500,
            "test_bars": 500,
        },
    )
    assert wf.status_code == 201, wf.text
    assert len(data(wf)["result"]["windows"]) == 5
    too_long = client.post(
        f"{Q}/walkforward",
        json={
            "dataset_id": ds["id"],
            "template": template,
            "params": {"f": [5]},
            "train_bars": 5000,
            "test_bars": 500,
        },
    )
    assert too_long.status_code == 422
    study = client.post(
        f"{Q}/research",
        json={
            "dataset_id": ds["id"],
            "hypothesis": {
                "title": "Velas grandes",
                "question": "¿Continúan?",
                "event": "abs(close - open) > 2 * atr(14)",
            },
        },
    )
    assert study.status_code == 201, study.text
    steps = data(study)["result"]["steps"]
    assert any("SINTÉTICOS" in x for x in steps["8_limitations"])


def test_permissions_by_role(client: TestClient) -> None:
    ds = _synthetic(client)
    viewer = _user(client, "vera", "viewer")
    member = _user(client, "mario", "member")
    assert client.get(f"{Q}/datasets", headers=viewer).status_code == 200
    blocked = [
        client.post(
            f"{Q}/strategies", json={"name": "x1", "entry_long": "close > open"}, headers=viewer
        ),
        client.post(
            f"{Q}/backtests", json={"dataset_id": ds["id"], "spec": {"name": "x2"}}, headers=viewer
        ),
        client.post(
            f"{Q}/orders",
            json={"instrument": "ES", "side": "buy", "quantity": 1, "reference_price": 1},
            headers=viewer,
        ),
        client.put(f"{Q}/risk/limits", json={}, headers=member),  # límites: solo administración
    ]
    assert [r.status_code for r in blocked] == [403, 403, 403, 403]
    spec = {"name": "Prueba", "entry_long": "close > open"}
    assert (
        client.post(
            f"{Q}/backtests", json={"dataset_id": ds["id"], "spec": spec}, headers=member
        ).status_code
        == 201
    )
    assert client.put(f"{Q}/risk/limits", json={"max_daily_loss": 500}).status_code == 200


def test_ai_actors_cannot_trade_or_import(client: TestClient) -> None:
    """Las IA (CORE, agentes, misiones) llegan al motor con un actor no humano: se rechaza."""
    engine = client.app.state.stanley.modules.get("quant")  # type: ignore[attr-defined]
    order = OrderIn(instrument="ES", side="buy", quantity=1, reference_price=5000, stop_loss=4995)
    for actor in ("core:quant", "agent:analista", "service:bot", "ai", ""):
        with pytest.raises(QuantError, match="Solo una persona") as refused:
            engine.place_order(order, actor=actor)
        assert refused.value.kind == "denied"
        with pytest.raises(QuantError, match="Solo una persona"):
            engine.create_synthetic(kind="bars", symbol="ES", seed=1, count=50, actor=actor)
    assert data(client.get(f"{Q}/orders")) == []


def test_orders_are_simulated_risk_checked_and_live_is_refused(client: TestClient) -> None:
    order = {
        "instrument": "ES",
        "side": "buy",
        "quantity": 1,
        "reference_price": 5000,
        "stop_loss": 4995,
    }
    filled = data(client.post(f"{Q}/orders", json=order))
    assert filled["status"] == "filled"
    assert filled["mode"] == "simulation"
    assert filled["fill_price"] == 5000.25
    rejected = data(client.post(f"{Q}/orders", json=order | {"quantity": 50}))
    assert rejected["status"] == "rejected"
    assert rejected["risk_check"]["violations"]
    live = client.post(f"{Q}/orders", json=order | {"mode": "live"})
    assert live.status_code == 403
    assert "deshabilitada" in live.text
    closing = data(
        client.post(
            f"{Q}/orders", json=order | {"side": "sell", "stop_loss": 5010, "reference_price": 5010}
        )
    )
    assert closing["status"] == "filled"
    positions = data(client.get(f"{Q}/positions", params={"include_closed": True}))
    assert positions[0]["realized_pnl"] == (5009.75 - 5000.25) * 50


def test_journal_alerts_and_screenshots(client: TestClient) -> None:
    entry = {
        "instrument": "ES",
        "ts": "2024-01-15T15:00:00Z",
        "direction": "long",
        "entry": 5000,
        "stop_loss": 4995,
        "exit_price": 5010,
        "point_value": 50,
    }
    created = data(client.post(f"{Q}/journal", json=entry))
    assert created["result"] == 500
    assert created["r_multiple"] == 2
    png = b"\x89PNG\r\n\x1a\n" + b"\0" * 32
    shot = client.post(
        f"{Q}/journal/screenshots", content=png, headers={"Content-Type": "image/png"}
    )
    assert shot.status_code == 201, shot.text
    assert client.get(f"{Q}/journal/screenshots/{data(shot)['name']}").content == png
    fake = client.post(
        f"{Q}/journal/screenshots", content=b"<svg/>", headers={"Content-Type": "image/png"}
    )
    assert fake.status_code == 422
    assert client.get(f"{Q}/journal/screenshots/..%2F..%2Fstanley.db").status_code in (404, 422)
    ds = _synthetic(client)
    rule = {
        "name": "Siempre",
        "kind": "expression",
        "dataset_id": ds["id"],
        "params": {"condition": "close > 0"},
        "channels": ["internal", "telegram"],
    }
    assert client.post(f"{Q}/alerts/rules", json=rule).status_code == 201
    first = data(client.post(f"{Q}/alerts/evaluate"))
    assert len(first) == 1
    assert first[0]["deliveries"]["telegram"].startswith("pendiente")
    assert data(client.post(f"{Q}/alerts/evaluate")) == []  # mismo dato: no se repite
    assert [a["read"] for a in data(client.get(f"{Q}/alerts"))] == [False]
    assert data(client.post(f"{Q}/alerts/read")) == {"marked": 1}
    assert [a["read"] for a in data(client.get(f"{Q}/alerts"))] == [True]


def test_core_answers_with_real_lab_state(client: TestClient) -> None:
    _synthetic(client)
    answer = data(
        client.post(f"{API}/core/instructions", json={"instruction": "Haz un backtest de trading"})
    )
    assert [s["tool"] for s in answer["plan"]] == ["quant.request"]
    assert "1 conjuntos de datos (1 sintéticos)" in answer["response"]
    assert "no hay datos en tiempo real" in answer["response"]


def test_analysis_endpoints_and_lifecycle(client: TestClient) -> None:
    a = _synthetic(client)
    b = _synthetic(client, seed=4, symbol="NQ")
    mtf = data(
        client.post(f"{Q}/analysis/mtf", json={"dataset_id": a["id"], "frames": ["5m", "1h"]})
    )
    assert set(mtf["frames"]) == {"5m", "1h"}
    corr = data(client.post(f"{Q}/analysis/correlations", json={"dataset_ids": [a["id"], b["id"]]}))
    assert corr["observations"] == 2999
    assert corr["matrix"][0][0]["pearson"] == 1.0
    assert abs(corr["matrix"][0][1]["pearson"]) < 0.1  # paseos aleatorios independientes
    assert "no implica causalidad" in corr["note"]
    indicator = client.post(
        f"{Q}/analysis/indicator",
        json={"dataset_id": a["id"], "name": "x", "expression": "shift(close, -1)"},
    )
    assert indicator.status_code == 422  # el futuro no se puede consultar
    sessions = data(client.get(f"{Q}/datasets/{a['id']}/sessions"))
    assert sessions
    ticks = _synthetic(client, kind="ticks", count=2000, seconds=1)
    flow = data(client.get(f"{Q}/datasets/{ticks['id']}/orderflow", params={"bar_seconds": 60}))
    assert flow["delta"]["basis"]["label"] == "observado"
    assert "iceberg" in flow["unavailable"]
    size = data(client.post(f"{Q}/risk/size", json={"symbol": "ES", "entry": 5000, "stop": 4990}))
    assert size["quantity"] == 2
    assert client.get(f"{Q}/datasets/no-existe/overview").status_code == 404
    rule = data(
        client.post(
            f"{Q}/alerts/rules",
            json={"name": "Volumen", "kind": "volume_spike", "dataset_id": a["id"]},
        )
    )
    assert client.delete(f"{Q}/alerts/rules/{rule['id']}").status_code == 200
    entry = {"instrument": "ES", "ts": "2024-01-15T15:00:00Z", "direction": "long", "entry": 5000}
    created = data(client.post(f"{Q}/journal", json=entry))
    assert client.delete(f"{Q}/journal/{created['id']}").status_code == 200
    assert data(client.get(f"{Q}/journal")) == []
    assert client.delete(f"{Q}/datasets/{b['id']}").status_code == 200
    assert {d["id"] for d in data(client.get(f"{Q}/datasets"))} == {a["id"], ticks["id"]}
    bad = client.post(f"{Q}/strategies", json={"name": "mala", "entry_long": "__import__('os')"})
    assert bad.status_code == 422


def test_fetch_from_a_provider_records_provenance_and_respects_permissions(
    client: TestClient,
) -> None:
    """Descarga por la API con un transporte simulado que devuelve la respuesta REAL grabada
    de Yahoo (SPY diario); la descarga contra el servidor real está en tests/quant (opcional)."""
    from pathlib import Path

    from stanley.quant.feeds import Feeds
    from stanley.router.transport import HttpResult, TransportError

    body = (Path(__file__).parents[1] / "quant" / "fixtures" / "yahoo_spy_1d.json").read_bytes()
    answers: list[Any] = []

    class Transport:
        def request(self, method: str, url: str, **_: Any) -> HttpResult:
            item = answers[0] if answers else (200, body)
            if isinstance(item, Exception):
                raise item
            return HttpResult(item[0], {}, item[1], 1.0)

    engine = client.app.state.stanley.modules.get("quant")  # type: ignore[attr-defined]
    engine.feeds = Feeds(Transport(), sleep=lambda _s: None)
    request = {
        "provider": "yahoo",
        "symbol": "SPY",
        "start": "2026-11-01T00:00:00Z",
        "end": "2026-12-01T00:00:00Z",
        "timeframe": "1d",
    }
    viewer = _user(client, "vio", "viewer")
    assert client.post(f"{Q}/data/fetch", json=request, headers=viewer).status_code == 403
    assert (
        client.post(f"{Q}/data/fetch", json=request, headers={"X-Stanley-Actor": "ai"}).status_code
        == 403
    )

    created = client.post(f"{Q}/data/fetch", json=request)
    assert created.status_code == 201, created.text
    saved = data(created)
    assert saved["rows"] == 19
    assert saved["origin"] == "provider"
    assert saved["freshness"] == "delayed"
    assert saved["synthetic"] is False
    assert saved["source"].startswith("Yahoo Finance")
    assert saved["info"]["exchange_timezone"] == "America/New_York"
    listed = {d["id"]: d for d in data(client.get(f"{Q}/datasets"))}
    assert listed[saved["id"]]["file_name"].startswith("yahoo:SPY 1d")
    # la misma descarga no se guarda dos veces
    assert client.post(f"{Q}/data/fetch", json=request).status_code == 409
    # proveedor caído: 502 con el motivo (no es un error del usuario ni de STANLEY)
    answers.append(TransportError("connection", "No se pudo conectar: reset"))
    down = client.post(f"{Q}/data/fetch", json=request | {"symbol": "QQQ"})
    assert down.status_code == 502
    assert "no respondió tras 3 intentos" in down.text
    # proveedor sin descarga por red y temporalidad no admitida: 422
    answers.clear()
    assert client.post(f"{Q}/data/fetch", json=request | {"provider": "ibkr"}).status_code == 422
    bad = client.post(f"{Q}/data/fetch", json=request | {"timeframe": "1w"})
    assert bad.status_code == 422
    assert "Temporalidad no disponible" in bad.text


def test_code_version_is_the_same_on_every_system_and_never_looks_personal(
    tmp_path: Any,
) -> None:
    """Regresión (CI de Windows): Git extrae con CRLF en Windows y la huella cambiaba; allí salió
    «744137707489», que el detector de datos personales tomó por un teléfono, y la memoria del
    backtest quedó oculta."""
    from pathlib import Path

    from stanley.memory.analyzer import assess
    from stanley.quant import engine as quant_engine

    source = Path(quant_engine.__file__).parent
    lf, crlf = tmp_path / "lf", tmp_path / "crlf"
    lf.mkdir()
    crlf.mkdir()
    for path in source.glob("*.py"):
        text = path.read_bytes().replace(b"\r\n", b"\n")
        (lf / path.name).write_bytes(text)
        (crlf / path.name).write_bytes(text.replace(b"\n", b"\r\n"))
    version = quant_engine.code_version(lf)
    assert version == quant_engine.code_version(crlf)
    assert len(version.rsplit(".", 1)[1]) == 16
    # una huella solo de cifras (la que salió en Windows, a 16 caracteres) no es un dato personal
    assert not assess("- code_version: 0.14.1+quant.7441377074891234").sensitive
