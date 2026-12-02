"""Proveedores de generación y de publicación: contratos y estado **real**.

Para que una integración cuente como operativa tiene que tener un adaptador implementado,
credenciales configuradas y haber sido probada. Hoy:
- **Operativo en local:**
  - edición, audio, subtítulos y miniaturas con ffmpeg;
  - voz sintética **en inglés** con flite, si el ffmpeg instalado la incluye.
- **Sin adaptador:** los servicios externos (imagen, voz, transcripción, vídeo por IA, redes
  sociales). No hay credenciales ni acceso de red en este entorno para probarlos, así que no se
  ha escrito código que no se pueda verificar.
  - Si existe la variable ``STANLEY_*`` de un servicio, se indica que la credencial está
    presente, pero el servicio sigue sin adaptador.

Los ``Protocol`` de abajo son el contrato que cumplirá cada adaptador futuro. Las claves
siguen la regla del MODEL ROUTER: solo variables ``STANLEY_*``, nunca en la base de datos.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from stanley.media.tools import FLITE_VOICES, Toolbox


class ImageProvider(Protocol):
    name: str

    def generate(self, prompt: str, *, width: int, height: int, style: str) -> bytes: ...


class SpeechProvider(Protocol):
    name: str

    def synthesize(self, text: str, *, voice: str, rate: float) -> bytes: ...


class TranscriptionProvider(Protocol):
    name: str

    def transcribe(self, audio: bytes, *, language: str) -> list[dict[str, Any]]: ...


class VideoProvider(Protocol):
    name: str

    def generate(self, prompt: str, *, seconds: float, aspect: str) -> bytes: ...


class SocialPublisher(Protocol):
    platform: str

    def publish(self, package: dict[str, Any]) -> dict[str, Any]: ...

    def stats(self, external_id: str) -> dict[str, Any]: ...


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    kind: str  # image|speech|transcription|video|social|text
    name: str
    env: tuple[str, ...]  # variables STANLEY_* que necesitará
    needs: str
    local: bool = False


CATALOG = (
    ProviderInfo(
        "flite",
        "speech",
        "flite (en ffmpeg, local)",
        (),
        "ffmpeg con libflite; solo voces en inglés",
        local=True,
    ),
    ProviderInfo(
        "openai_images",
        "image",
        "OpenAI Images",
        ("STANLEY_OPENAI_API_KEY",),
        "Clave de API, acceso de red y adaptador",
    ),
    ProviderInfo(
        "stability",
        "image",
        "Stability AI",
        ("STANLEY_STABILITY_API_KEY",),
        "Clave de API, acceso de red y adaptador",
    ),
    ProviderInfo(
        "elevenlabs",
        "speech",
        "ElevenLabs",
        ("STANLEY_ELEVENLABS_API_KEY",),
        "Clave de API, acceso de red y adaptador; voces de personas solo con "
        "consentimiento registrado",
    ),
    ProviderInfo(
        "openai_tts",
        "speech",
        "OpenAI TTS",
        ("STANLEY_OPENAI_API_KEY",),
        "Clave de API, acceso de red y adaptador",
    ),
    ProviderInfo(
        "whisper_local",
        "transcription",
        "Whisper (local)",
        (),
        "Instalar Whisper o whisper.cpp y un modelo; adaptador",
        local=True,
    ),
    ProviderInfo(
        "openai_stt",
        "transcription",
        "OpenAI transcripción",
        ("STANLEY_OPENAI_API_KEY",),
        "Clave de API, acceso de red y adaptador",
    ),
    ProviderInfo(
        "video_ai",
        "video",
        "Generación de vídeo por IA (Runway, Luma…)",
        ("STANLEY_RUNWAY_API_KEY", "STANLEY_LUMA_API_KEY"),
        "Clave de API, acceso de red y adaptador",
    ),
    ProviderInfo(
        "youtube",
        "social",
        "YouTube Data API v3",
        ("STANLEY_YOUTUBE_CLIENT_ID", "STANLEY_YOUTUBE_CLIENT_SECRET"),
        "Proyecto en Google Cloud, OAuth del canal y adaptador",
    ),
    ProviderInfo(
        "tiktok",
        "social",
        "TikTok Content Posting API",
        ("STANLEY_TIKTOK_CLIENT_KEY", "STANLEY_TIKTOK_CLIENT_SECRET"),
        "App aprobada por TikTok, OAuth y adaptador",
    ),
    ProviderInfo(
        "instagram",
        "social",
        "Instagram Graph API (Meta)",
        ("STANLEY_META_APP_ID", "STANLEY_META_APP_SECRET"),
        "Cuenta profesional, app de Meta revisada, OAuth y adaptador",
    ),
    ProviderInfo(
        "facebook",
        "social",
        "Facebook Pages API (Meta)",
        ("STANLEY_META_APP_ID", "STANLEY_META_APP_SECRET"),
        "Página, app de Meta revisada, OAuth y adaptador",
    ),
    ProviderInfo(
        "x",
        "social",
        "X API",
        ("STANLEY_X_API_KEY", "STANLEY_X_API_SECRET"),
        "Plan de API de X con escritura, OAuth y adaptador",
    ),
)
IMPLEMENTED: dict[str, str] = {"flite": "local"}  # adaptadores con código y pruebas


def status(toolbox: Toolbox, environ: Mapping[str, str] | None = None) -> list[dict[str, Any]]:
    env = os.environ if environ is None else environ
    out = []
    for p in CATALOG:
        credentials = {name: bool(env.get(name)) for name in p.env}
        if p.id == "flite":
            state = "available" if toolbox.has("local_tts") else "unavailable"
            detail = (
                f"Voces: {', '.join(FLITE_VOICES)} (inglés)"
                if state == "available"
                else "El ffmpeg de este equipo no incluye libflite"
            )
        elif p.id in IMPLEMENTED:
            state, detail = "available", ""
        else:
            state = "not_implemented"
            detail = (
                "Credencial presente, pero el adaptador no está implementado ni probado"
                if credentials and all(credentials.values())
                else "Sin adaptador ni credenciales"
            )
        out.append(
            {
                "id": p.id,
                "kind": p.kind,
                "name": p.name,
                "status": state,
                "detail": detail,
                "needs": p.needs,
                "credentials": credentials,
                "local": p.local,
            }
        )
    return out


VOICE_RIGHTS = (
    "Las voces sintéticas incluidas (flite) son voces genéricas. Una voz que imite a una persona "
    "real exige su consentimiento expreso y registrado. STANLEY MEDIA no ofrece clonación de voz"
)
