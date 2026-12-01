"""API de STANLEY CYBER (``/api/v1/cyber``): adaptador HTTP sobre ``CyberService``.

Códigos de las ejecuciones:

* ``201`` la comprobación se ejecutó (``completed``, ``failed`` o ``unsupported``).
* ``202`` operación ACTIVA pendiente: hace falta confirmación humana (``data.confirmation``).
* ``403`` denegada (sin autorización, fuera de alcance, operación no permitida o prohibida).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import PlainTextResponse
from pydantic import Field

from stanley.backend.api.deps import State, acting
from stanley.backend.api.responses import ok
from stanley.backend.errors import BackendError, DomainValidationError, NotFoundError
from stanley.backend.schemas.common import ApiResponse, InputModel
from stanley.cyber import CyberError, CyberService
from stanley.cyber.authorization import AuthorizationError
from stanley.cyber.models import AuthorizationBasis, OperationClass
from stanley.cyber.tools import inventory

router = APIRouter(prefix="/cyber", tags=["cyber"])
Name = Annotated[str, Field(min_length=1, max_length=100)]


class ForbiddenError(BackendError):
    code = "forbidden"
    http_status = 403


class AuthorizationCreate(InputModel):
    title: Annotated[str, Field(min_length=3, max_length=200)]
    basis: AuthorizationBasis
    authorized_by: Name
    targets: Annotated[
        list[Annotated[str, Field(max_length=500)]], Field(min_length=1, max_length=20)
    ]
    operations: Annotated[list[OperationClass], Field(min_length=1)]
    days: Annotated[int, Field(ge=1, le=30)] = 7
    acknowledgement: Annotated[str, Field(min_length=20, max_length=1000)]
    reference: Annotated[str, Field(max_length=500)] = ""
    max_ports: Annotated[int, Field(ge=1, le=100)] = 25
    max_requests: Annotated[int, Field(ge=1, le=1000)] = 50


class RevokeRequest(InputModel):
    revoked_by: Name


class RunRequest(InputModel):
    check_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")]
    target: Annotated[str, Field(min_length=1, max_length=500)]
    authorization_id: Annotated[str, Field(min_length=5, max_length=64)]
    params: dict[str, Any] = Field(default_factory=dict)
    confirmation_id: Annotated[str, Field(max_length=64)] | None = None
    actor: Name = "api"


class ConfirmRequest(InputModel):
    approved_by: Name


class FindingUpdate(InputModel):
    status: Literal["open", "accepted", "fixed", "false_positive"]
    actor: Name = "api"


def _cyber(state: State) -> CyberService:
    service = state.modules.get("cyber")
    assert isinstance(service, CyberService)  # noqa: S101 - registrado al crear la app
    return service


def _guard[T](call: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return call(*args, **kwargs)
    except AuthorizationError as exc:
        raise ForbiddenError(str(exc)) from None
    except CyberError as exc:
        message = str(exc)
        if "desconocid" in message:
            raise NotFoundError(message) from None
        raise DomainValidationError(message) from None


@router.get("/status", response_model=ApiResponse[dict[str, Any]], summary="Estado de seguridad")
def cyber_status(request: Request, state: State) -> ApiResponse[dict[str, Any]]:
    return ok(request, _cyber(state).status())


@router.get("/checks", response_model=ApiResponse[list[dict[str, Any]]], summary="Comprobaciones")
def cyber_checks(request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _cyber(state).checks())


@router.get("/tools", response_model=ApiResponse[list[dict[str, Any]]], summary="Herramientas")
def cyber_tools(request: Request) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, inventory())


@router.post("/authorizations", status_code=201, response_model=ApiResponse[dict[str, Any]])
def create_authorization(
    request: Request, state: State, payload: AuthorizationCreate
) -> ApiResponse[dict[str, Any]]:
    created = _guard(_cyber(state).authorizations.create, **payload.model_dump())
    return ok(request, created.to_dict())


@router.get("/authorizations", response_model=ApiResponse[list[dict[str, Any]]])
def list_authorizations(request: Request, state: State) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, [a.to_dict() for a in _cyber(state).store.list_authorizations()])


@router.get("/authorizations/{authorization_id}", response_model=ApiResponse[dict[str, Any]])
def get_authorization(
    request: Request, state: State, authorization_id: str
) -> ApiResponse[dict[str, Any]]:
    try:
        found = _cyber(state).authorizations.get(authorization_id)
    except AuthorizationError as exc:
        raise NotFoundError(str(exc)) from None
    return ok(request, found.to_dict())


@router.post(
    "/authorizations/{authorization_id}/revoke", response_model=ApiResponse[dict[str, Any]]
)
def revoke_authorization(
    request: Request, state: State, authorization_id: str, payload: RevokeRequest
) -> ApiResponse[dict[str, Any]]:
    try:
        revoked = _cyber(state).authorizations.revoke(authorization_id, payload.revoked_by)
    except AuthorizationError as exc:
        raise NotFoundError(str(exc)) from None
    return ok(request, revoked.to_dict())


@router.post("/runs", status_code=201, response_model=ApiResponse[dict[str, Any]])
def run_check(
    request: Request, response: Response, state: State, payload: RunRequest
) -> ApiResponse[dict[str, Any]]:
    run = _cyber(state).run_check(
        payload.check_id,
        payload.target,
        payload.authorization_id,
        actor=acting(request, payload.actor),
        params=payload.params,
        confirmation_id=payload.confirmation_id,
    )
    if run["status"] == "denied":
        raise ForbiddenError(run.get("error", "Denegado"), details={"run_id": run["id"]})
    if run["status"] == "confirmation_required":
        response.status_code = 202
    return ok(request, run)


@router.post("/confirmations/{confirmation_id}", response_model=ApiResponse[dict[str, Any]])
def confirm(
    request: Request, state: State, confirmation_id: str, payload: ConfirmRequest
) -> ApiResponse[dict[str, Any]]:
    approver = acting(request, payload.approved_by)
    return ok(request, _guard(_cyber(state).confirm, confirmation_id, approver))


@router.get("/runs", response_model=ApiResponse[list[dict[str, Any]]])
def list_runs(
    request: Request,
    state: State,
    check_id: Annotated[str | None, Query(max_length=64)] = None,
    status: Annotated[str | None, Query(max_length=32)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _cyber(state).list_runs(check_id=check_id, status=status, limit=limit))


@router.get("/runs/{run_id}", response_model=ApiResponse[dict[str, Any]])
def get_run(request: Request, state: State, run_id: str) -> ApiResponse[dict[str, Any]]:
    run = _cyber(state).get_run(run_id)
    if run is None:
        raise NotFoundError("Ejecución desconocida", details={"id": run_id})
    return ok(request, run)


@router.get("/findings", response_model=ApiResponse[list[dict[str, Any]]])
def list_findings(
    request: Request,
    state: State,
    severity: Annotated[str | None, Query(max_length=16)] = None,
    status: Annotated[str | None, Query(max_length=32)] = None,
    check_id: Annotated[str | None, Query(max_length=64)] = None,
) -> ApiResponse[list[dict[str, Any]]]:
    found = _cyber(state).list_findings(severity=severity, status=status, check_id=check_id)
    return ok(request, found)


@router.patch("/findings/{finding_id}", response_model=ApiResponse[dict[str, Any]])
def update_finding(
    request: Request, state: State, finding_id: str, payload: FindingUpdate
) -> ApiResponse[dict[str, Any]]:
    service = _cyber(state)
    return ok(
        request,
        _guard(
            service.set_finding_status, finding_id, payload.status, acting(request, payload.actor)
        ),
    )


@router.get("/report", response_model=None, summary="Informe (JSON o Markdown)")
def report(
    request: Request,
    state: State,
    run_id: Annotated[str | None, Query(max_length=64)] = None,
    format: Annotated[Literal["json", "markdown"], Query()] = "json",
) -> ApiResponse[dict[str, Any]] | PlainTextResponse:
    built = _guard(_cyber(state).report, run_id)
    if format == "markdown":
        return PlainTextResponse(built["markdown"], media_type="text/markdown; charset=utf-8")
    return ok(request, built)


@router.get("/kb", response_model=ApiResponse[list[dict[str, Any]]], summary="Conocimiento")
def kb_search(
    request: Request,
    state: State,
    type: Annotated[str | None, Query(max_length=16)] = None,
    q: Annotated[str, Query(max_length=100)] = "",
) -> ApiResponse[list[dict[str, Any]]]:
    return ok(request, _cyber(state).kb.search(entry_type=type, query=q))


@router.get("/kb/{entry_type}/{entry_id}", response_model=ApiResponse[dict[str, Any]])
def kb_get(
    request: Request, state: State, entry_type: str, entry_id: str
) -> ApiResponse[dict[str, Any]]:
    entry = _cyber(state).kb.get(entry_type, entry_id)
    if entry is None:
        raise NotFoundError("Entrada desconocida", details={"type": entry_type, "id": entry_id})
    return ok(request, entry)
