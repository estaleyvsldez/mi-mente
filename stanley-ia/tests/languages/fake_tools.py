"""Crea ejecutables falsos multiplataforma para probar la detección sin depender del sistema."""

from __future__ import annotations

import os
import stat
from pathlib import Path


def make_tool(
    directory: Path, name: str, *, output: str = "", exit_code: int = 0, sleep: int = 0
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        lines = ["@echo off"]
        if sleep:
            lines.append(f"ping -n {sleep + 1} 127.0.0.1 >nul")
        if output:
            lines.append(f"echo {output}")
        lines.append(f"exit /b {exit_code}")
        path = directory / f"{name}.bat"
        path.write_text("\r\n".join(lines) + "\r\n", encoding="ascii")
    else:
        lines = ["#!/bin/sh"]
        if sleep:
            lines.append(f"sleep {sleep}")
        if output:
            lines.append(f"echo '{output}'")
        lines.append(f"exit {exit_code}")
        path = directory / name
        path.write_text("\n".join(lines) + "\n", encoding="ascii")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path
