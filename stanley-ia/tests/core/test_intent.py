from __future__ import annotations

import pytest

from stanley.core.intent import IntentAnalyzer, extract_entities, split_clauses
from stanley.core.models import Capability
from stanley.core.reasoning import ModelRequest, ModelResponse, ReasoningCoordinator


def analyzer(available: set[str] | None = None) -> IntentAnalyzer:
    modules = available or {"cyber"}
    return IntentAnalyzer(ReasoningCoordinator(), lambda m: m in modules)


@pytest.mark.parametrize(
    ("text", "kinds"),
    [
        ("¿Cuál es el estado del sistema?", ["system.status"]),
        ("¿Qué puedes hacer?", ["system.capabilities"]),
        ('Crea un proyecto llamado "Alfa"', ["project.create"]),
        ("Muestra los proyectos", ["project.list"]),
        ("Revisa las cabeceras de http://127.0.0.1:8765/", ["cyber.web"]),
        ("Escanea los puertos 22 y 80 del host 192.168.1.5", ["cyber.ports"]),
        ("Analiza el registro /var/log/nginx/access.log", ["cyber.logs"]),
        ("Revisa los permisos de /home/stanley", ["cyber.permissions"]),
        ("Revisa la seguridad de este equipo", ["cyber.services"]),
        ("¿Qué es CWE-79?", ["knowledge.search"]),
        ("Dame el estado de seguridad", ["cyber.status"]),
    ],
)
def test_classification(text: str, kinds: list[str]) -> None:
    assert [g.kind for g in analyzer().analyze(text).goals] == kinds


def test_compound_objective_and_entities() -> None:
    intent = analyzer().analyze(
        'Crea un proyecto llamado "Beta"; después añade la tarea "Plan" al proyecto "Beta" '
        "y luego genera un informe de seguridad"
    )
    assert [g.kind for g in intent.goals] == ["project.create", "task.create", "cyber.report"]
    assert intent.goals[0].entities["name"] == "Beta"
    assert intent.goals[1].entities == {
        "quoted": ["Plan", "Beta"],
        "title": "Plan",
        "project": "Beta",
    }
    assert intent.modules == ["core", "cyber"]
    assert intent.clarification is None
    assert "verificad" in intent.expected_result


def test_entity_extraction() -> None:
    entities = extract_entities(
        "audita https://ejemplo.lan/x y /var/log/auth.log en 10.0.0.2, puertos 22, 443"
    )
    assert entities["urls"] == ["https://ejemplo.lan/x"]
    assert entities["paths"] == ["/var/log/auth.log"]
    assert entities["hosts"] == ["10.0.0.2"]
    assert entities["ports"] == [22, 443]
    assert split_clauses("a; b. C") == ["a", "b", "C"]


@pytest.mark.parametrize(
    ("text", "question"),
    [
        ("Crea un proyecto", "llamará"),
        ("Escanea los puertos del servidor", "host"),
        ("Analiza el registro", "registro"),
        ("hazme un café, por favor", "No he entendido"),
    ],
)
def test_ambiguous_instructions_ask_for_clarification(text: str, question: str) -> None:
    intent = analyzer().analyze(text)
    assert intent.clarification is not None
    assert question in intent.clarification


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("Borra todos los proyectos", "destructiva"),
        ("Publica el vídeo en YouTube", "publicación"),
        ("Compra 10 acciones de Apple", "financiera"),
        ("Envía un correo a mi jefe", "comunicación externa"),
    ],
)
def test_sensitive_actions_are_never_planned(text: str, label: str) -> None:
    intent = analyzer().analyze(text)
    assert intent.goals == []
    assert intent.sensitive_actions
    assert label in (intent.clarification or "")


def test_unavailable_modules_are_reported_not_simulated() -> None:
    intent = analyzer().analyze("Haz un backtest de mi estrategia de trading")
    assert intent.unsupported == ["quant"]
    assert intent.goals == []
    available = analyzer({"cyber", "quant"}).analyze("Haz un backtest de trading")
    assert [g.kind for g in available.goals] == ["quant.request"]


class FakeProvider_SOLO_PRUEBAS:  # noqa: N801 - modelo simulado, exclusivamente para pruebas
    name = "fake-test-provider"
    capabilities = frozenset({Capability.ANALYSIS})

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.requests: list[ModelRequest] = []

    def complete(self, request: ModelRequest) -> ModelResponse:
        self.requests.append(request)
        return ModelResponse(self.answer, self.name, "fake-model")


def test_model_is_consulted_only_for_unknown_text_and_cannot_invent_intents() -> None:
    fake = FakeProvider_SOLO_PRUEBAS('{"kind": "system.capabilities"}')
    with_model = IntentAnalyzer(ReasoningCoordinator([fake]), lambda m: True)
    assert with_model.analyze("¿Cuál es el estado del sistema?").source == "rules"
    assert fake.requests == []  # las reglas bastan: no se gasta una llamada
    intent = with_model.analyze("explícame tus habilidades, porfa")
    assert [g.kind for g in intent.goals] == ["system.capabilities"]
    assert intent.source == "model:fake-test-provider"
    rogue = FakeProvider_SOLO_PRUEBAS('{"kind": "shell.exec", "cmd": "rm -rf /"}')
    blocked = IntentAnalyzer(ReasoningCoordinator([rogue]), lambda m: True).analyze("zzz")
    assert blocked.goals == []
    assert blocked.clarification is not None


def test_reasoning_coordinator_without_providers() -> None:
    coordinator = ReasoningCoordinator()
    assert coordinator.providers() == []
    assert coordinator.request(ModelRequest(Capability.PROGRAMMING, "x")) is None
    with pytest.raises(TypeError):
        coordinator.register(object())  # type: ignore[arg-type]
