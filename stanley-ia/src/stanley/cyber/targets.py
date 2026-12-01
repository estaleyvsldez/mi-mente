"""Objetivos de auditoría: análisis, validación y comprobación de alcance.

Formatos admitidos:

* ``local``                       el propio equipo (sockets, permisos, configuración)
* ``host:192.168.1.10`` / ``host:servidor.lan``
* ``cidr:192.168.1.0/28``         como máximo /24 en IPv4 y /120 en IPv6
* ``url:http://127.0.0.1:8765/``
* ``path:/var/log/auth.log``      archivo o carpeta local (se resuelve la ruta real)

Reglas de seguridad:

* Nunca se aceptan comodines como ``0.0.0.0/0``, direcciones sin especificar, de difusión o
  multidifusión, ni redes mayores que /24.
* Un objetivo **público** (IP global, nombre de host que no sea ``localhost``, URL hacia él)
  exige una referencia documental de la autorización (contrato, correo, ticket…).
"""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from urllib.parse import urlsplit

MAX_IPV4_PREFIX = 24
MAX_IPV6_PREFIX = 120
IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


class TargetError(ValueError):
    """Objetivo inválido o fuera de las reglas de seguridad."""


class TargetKind(StrEnum):
    LOCAL = "local"
    HOST = "host"
    CIDR = "cidr"
    URL = "url"
    PATH = "path"


@dataclass(frozen=True)
class Target:
    kind: TargetKind
    value: str

    def __str__(self) -> str:
        return self.kind.value if self.kind is TargetKind.LOCAL else f"{self.kind}:{self.value}"

    @property
    def is_public(self) -> bool:
        if self.kind in {TargetKind.LOCAL, TargetKind.PATH}:
            return False
        if self.kind is TargetKind.CIDR:
            return ipaddress.ip_network(self.value).is_global
        host = self.value if self.kind is TargetKind.HOST else (urlsplit(self.value).hostname or "")
        ip = _as_ip(host)
        if ip is None:
            return host.lower() != "localhost"
        return ip.is_global

    @property
    def host(self) -> str | None:
        if self.kind is TargetKind.HOST:
            return self.value
        if self.kind is TargetKind.URL:
            return urlsplit(self.value).hostname
        return None


def _as_ip(value: str) -> IPAddress | None:
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def _check_ip(ip: IPAddress) -> None:
    if ip.is_unspecified or ip.is_multicast or ip.is_reserved:
        raise TargetError(f"Dirección no permitida como objetivo: {ip}")
    if isinstance(ip, ipaddress.IPv4Address) and ip == ipaddress.IPv4Address("255.255.255.255"):
        raise TargetError("No se permite la dirección de difusión")


def _parse_host(value: str) -> str:
    host = value.strip().lower().rstrip(".")
    if not host or any(ch in host for ch in " /\\@*?"):
        raise TargetError(f"Nombre de host inválido: {value!r}")
    ip = _as_ip(host)
    if ip is not None:
        _check_ip(ip)
        return str(ip)
    labels = host.split(".")
    if not all(label and len(label) <= 63 and label.replace("-", "").isalnum() for label in labels):
        raise TargetError(f"Nombre de host inválido: {value!r}")
    return host


def _parse_cidr(value: str) -> str:
    try:
        network = ipaddress.ip_network(value.strip(), strict=True)
    except ValueError as exc:
        raise TargetError(f"Red inválida: {value!r} ({exc})") from None
    limit = MAX_IPV4_PREFIX if network.version == 4 else MAX_IPV6_PREFIX
    if network.prefixlen < limit:
        raise TargetError(f"Red demasiado grande: {network} (máximo /{limit})")
    _check_ip(network.network_address)
    return str(network)


def _parse_url(value: str) -> str:
    parts = urlsplit(value.strip())
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise TargetError(f"URL inválida (solo http/https): {value!r}")
    if parts.username or parts.password:
        raise TargetError("La URL no puede contener credenciales")
    host = _parse_host(parts.hostname)
    host_part = f"[{host}]" if ":" in host else host
    port = f":{parts.port}" if parts.port else ""
    path = parts.path or "/"
    return f"{parts.scheme}://{host_part}{port}{path}"


def _parse_path(value: str) -> str:
    if not value.strip():
        raise TargetError("Ruta vacía")
    return str(Path(value).expanduser().resolve())


_PARSERS = {
    TargetKind.HOST: _parse_host,
    TargetKind.CIDR: _parse_cidr,
    TargetKind.URL: _parse_url,
    TargetKind.PATH: _parse_path,
}


def parse_target(raw: str) -> Target:
    text = raw.strip()
    if text == "local":
        return Target(TargetKind.LOCAL, "local")
    kind_text, sep, value = text.partition(":")
    if not sep:
        raise TargetError(f"Formato de objetivo inválido: {raw!r} (usa tipo:valor o 'local')")
    try:
        kind = TargetKind(kind_text)
    except ValueError:
        raise TargetError(f"Tipo de objetivo desconocido: {kind_text!r}") from None
    if kind is TargetKind.LOCAL:
        raise TargetError("'local' no lleva valor")
    return Target(kind, _PARSERS[kind](value))


def _ip_in(ip: IPAddress, allowed: Target) -> bool:
    if allowed.kind is TargetKind.HOST:
        return _as_ip(allowed.value) == ip
    if allowed.kind is TargetKind.CIDR:
        return ip in ipaddress.ip_network(allowed.value)
    return False


def _url_in(target: Target, allowed: Target) -> bool:
    t, a = urlsplit(target.value), urlsplit(allowed.value)
    same_origin = (t.scheme, t.hostname, t.port) == (a.scheme, a.hostname, a.port)
    return same_origin and (t.path or "/").startswith(a.path or "/")


def _path_in(target: Target, allowed: Target) -> bool:
    return Path(target.value).is_relative_to(Path(allowed.value))


def covered_by(target: Target, allowed: Target) -> bool:
    """¿Está ``target`` dentro del objetivo autorizado ``allowed``?"""
    if target.kind is TargetKind.LOCAL:
        return allowed.kind is TargetKind.LOCAL
    if target.kind is TargetKind.PATH:
        return allowed.kind is TargetKind.PATH and _path_in(target, allowed)
    if target.kind is TargetKind.URL:
        if allowed.kind is TargetKind.URL:
            return _url_in(target, allowed)
        host = target.host or ""
        return covered_by(Target(TargetKind.HOST, host), allowed)
    if target.kind is TargetKind.CIDR:
        network = ipaddress.ip_network(target.value)
        return allowed.kind is TargetKind.CIDR and network.subnet_of(
            ipaddress.ip_network(allowed.value)  # type: ignore[arg-type]
        )
    ip = _as_ip(target.value)
    if ip is not None:
        return _ip_in(ip, allowed)
    return allowed.kind is TargetKind.HOST and allowed.value == target.value


def resolve(host: str) -> list[IPAddress]:
    """Resuelve un nombre (o devuelve la IP). Se usa para conectar a la IP comprobada."""
    ip = _as_ip(host)
    if ip is not None:
        return [ip]
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise TargetError(f"No se pudo resolver {host!r}: {exc}") from None
    seen: list[IPAddress] = []
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if address not in seen:
            seen.append(address)
    return seen
