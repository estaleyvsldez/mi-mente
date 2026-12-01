"""Auditoría pasiva de cabeceras HTTP (fase 4, web, operación pasiva remota).

Hace UNA petición GET normal (como un navegador) a la URL autorizada, sin seguir redirecciones (para
no salir del alcance) y con una cabecera ``Origin`` ficticia para detectar CORS que refleja
cualquier origen. No envía cargas maliciosas ni prueba vulnerabilidades: solo revisa la
configuración que el servidor devuelve. Referencia: OWASP Secure Headers / OWASP Top 10 A05.
"""

from __future__ import annotations

import re
import ssl
import urllib.error
import urllib.request
from email.message import Message
from urllib.parse import urlsplit

from stanley.cyber.checks.base import CheckContext
from stanley.cyber.models import FindingDraft, Reference, Severity
from stanley.cyber.targets import resolve

PROBE_ORIGIN = "https://stanley-cyber-probe.invalid"
A05 = Reference("OWASP", "A05:2021")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def _finding(
    title: str, severity: Severity, description: str, fix: str, header: str, refs: list[Reference]
) -> FindingDraft:
    return FindingDraft(
        title=title,
        severity=severity,
        category="web",
        description=description,
        recommendation=fix,
        evidence={"header": header},
        references=refs,
        network_exposed=True,
    )


def _cookie_findings(cookies: list[str], https: bool) -> list[FindingDraft]:
    findings = []
    for cookie in cookies:
        name = cookie.split("=", 1)[0].strip()
        attrs = cookie.lower()
        if "httponly" not in attrs:
            findings.append(
                _finding(
                    f"Cookie '{name}' sin HttpOnly",
                    Severity.MEDIUM,
                    "JavaScript puede leer la cookie (riesgo ante XSS).",
                    "Añade el atributo HttpOnly.",
                    "set-cookie",
                    [Reference("CWE", "CWE-1004"), A05],
                )
            )
        if "secure" not in attrs:
            severity = Severity.MEDIUM if https else Severity.LOW
            findings.append(
                _finding(
                    f"Cookie '{name}' sin Secure",
                    severity,
                    "La cookie puede viajar sin cifrar.",
                    "Añade el atributo Secure (y sirve el sitio por HTTPS).",
                    "set-cookie",
                    [Reference("CWE", "CWE-614"), A05],
                )
            )
        if "samesite" not in attrs:
            findings.append(
                _finding(
                    f"Cookie '{name}' sin SameSite",
                    Severity.LOW,
                    "Sin SameSite aumenta la exposición a CSRF.",
                    "Añade SameSite=Lax o Strict.",
                    "set-cookie",
                    [Reference("CWE", "CWE-1275"), Reference("CWE", "CWE-352")],
                )
            )
    return findings


def evaluate_headers(headers: Message, url: str, loopback: bool) -> list[FindingDraft]:
    https = url.startswith("https://")

    def get(name: str) -> str | None:
        value = headers.get(name)
        return None if value is None else str(value)

    findings: list[FindingDraft] = []
    if not https and not loopback:
        findings.append(
            _finding(
                "Sitio servido sin HTTPS",
                Severity.MEDIUM,
                "El tráfico (incluidas credenciales y cookies) viaja en claro.",
                "Sirve el sitio por HTTPS y redirige HTTP a HTTPS.",
                "scheme",
                [Reference("CWE", "CWE-319"), Reference("OWASP", "A02:2021")],
            )
        )
    if https and not get("Strict-Transport-Security"):
        findings.append(
            _finding(
                "Falta Strict-Transport-Security (HSTS)",
                Severity.MEDIUM,
                "El navegador podría aceptar conexiones HTTP degradadas.",
                "Strict-Transport-Security: max-age=31536000; includeSubDomains",
                "strict-transport-security",
                [Reference("CWE", "CWE-319"), A05],
            )
        )
    if (get("X-Content-Type-Options") or "").lower() != "nosniff":
        findings.append(
            _finding(
                "Falta X-Content-Type-Options: nosniff",
                Severity.LOW,
                "El navegador puede reinterpretar el tipo de contenido.",
                "X-Content-Type-Options: nosniff",
                "x-content-type-options",
                [Reference("CWE", "CWE-693"), A05],
            )
        )
    csp = get("Content-Security-Policy") or ""
    if not get("X-Frame-Options") and "frame-ancestors" not in csp:
        findings.append(
            _finding(
                "Sin protección frente a clickjacking",
                Severity.MEDIUM,
                "La página puede incrustarse en un iframe de otro sitio.",
                "X-Frame-Options: DENY o CSP frame-ancestors 'none'",
                "x-frame-options",
                [Reference("CWE", "CWE-1021"), A05],
            )
        )
    if "html" in (get("Content-Type") or "") and not csp:
        findings.append(
            _finding(
                "Falta Content-Security-Policy",
                Severity.LOW,
                "Sin CSP, un XSS tiene más impacto.",
                "Define una CSP restrictiva (default-src 'self').",
                "content-security-policy",
                [Reference("CWE", "CWE-693"), A05],
            )
        )
    if not get("Referrer-Policy"):
        findings.append(
            _finding(
                "Falta Referrer-Policy",
                Severity.LOW,
                "Las URL pueden filtrarse a terceros en la cabecera Referer.",
                "Referrer-Policy: no-referrer o strict-origin-when-cross-origin",
                "referrer-policy",
                [Reference("CWE", "CWE-200"), A05],
            )
        )
    for name in ("Server", "X-Powered-By", "X-AspNet-Version"):
        value = get(name)
        if value and (name != "Server" or re.search(r"\d", value)):
            findings.append(
                _finding(
                    f"Divulgación de tecnología en {name}",
                    Severity.LOW,
                    f"{name}: {value[:80]}",
                    f"Elimina o generaliza la cabecera {name}.",
                    name.lower(),
                    [Reference("CWE", "CWE-200"), A05],
                )
            )
    findings += _cors_findings(
        get("Access-Control-Allow-Origin"), get("Access-Control-Allow-Credentials")
    )
    findings += _cookie_findings(headers.get_all("Set-Cookie") or [], https)
    return findings


def _cors_findings(origin: str | None, credentials: str | None) -> list[FindingDraft]:
    if not origin:
        return []
    with_credentials = (credentials or "").lower() == "true"
    if origin == PROBE_ORIGIN:
        severity = Severity.HIGH if with_credentials else Severity.MEDIUM
        return [
            _finding(
                "CORS refleja cualquier origen",
                severity,
                f"El servidor aceptó el origen ficticio {PROBE_ORIGIN}"
                + (" con credenciales." if with_credentials else "."),
                "Usa una lista blanca de orígenes.",
                "access-control-allow-origin",
                [Reference("CWE", "CWE-942"), A05],
            )
        ]
    if origin == "*":
        severity = Severity.HIGH if with_credentials else Severity.LOW
        return [
            _finding(
                "CORS abierto a cualquier origen (*)",
                severity,
                "Cualquier sitio puede leer las respuestas.",
                "Restringe Access-Control-Allow-Origin.",
                "access-control-allow-origin",
                [Reference("CWE", "CWE-942"), A05],
            )
        ]
    return []


def run(ctx: CheckContext) -> None:
    url = ctx.target.value
    host = urlsplit(url).hostname or ""
    addresses = resolve(host)
    ctx.action("analyze", f"{host} resuelve a {', '.join(map(str, addresses))}")
    loopback = all(a.is_loopback for a in addresses)
    opener = urllib.request.build_opener(
        _NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context())
    )
    request = urllib.request.Request(  # noqa: S310 - solo http(s), URL validada y autorizada
        url,
        headers={
            "Origin": PROBE_ORIGIN,
            "User-Agent": "STANLEY-CYBER/0.1 (auditoria autorizada)",
        },
    )
    ctx.action("http_request", f"GET {url} (1 petición, sin seguir redirecciones)")
    try:
        response = opener.open(request, timeout=ctx.settings.http_timeout_seconds)
        status, headers = response.status, response.headers
        response.close()
    except urllib.error.HTTPError as exc:  # 3xx/4xx/5xx: las cabeceras siguen siendo útiles
        status, headers = exc.code, exc.headers
        exc.close()
    except ssl.SSLError as exc:
        ctx.outcome.findings.append(
            _finding(
                "Certificado TLS no válido",
                Severity.HIGH,
                f"La verificación TLS falló: {exc.reason}",
                "Usa un certificado válido para el nombre del host.",
                "tls",
                [Reference("CWE", "CWE-319"), Reference("OWASP", "A02:2021")],
            )
        )
        return
    ctx.outcome.inventory.update(
        {
            "status": status,
            "location": headers.get("Location"),
            "headers": sorted(h.lower() for h in headers),
        }
    )
    ctx.outcome.findings.extend(evaluate_headers(headers, url, loopback))
