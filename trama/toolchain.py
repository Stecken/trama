from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from . import __version__


EDA_TOOLS = (
    "yosys",
    "iverilog",
    "vvp",
    "verilator",
    "sby",
    "boolector",
    "z3",
    "yices",
    "gtkwave",
)


INSTALL_HINTS = {
    "yosys": "Install OSS CAD Suite, Scoop yosys, or WSL Ubuntu package yosys.",
    "iverilog": "Install OSS CAD Suite, Scoop iverilog, or WSL Ubuntu package iverilog.",
    "vvp": "Install Icarus Verilog; vvp is part of the iverilog toolchain.",
    "verilator": "Prefer WSL Ubuntu or OSS CAD Suite; install Ubuntu package verilator when available.",
    "sby": "Install SymbiYosys. In WSL Ubuntu this may require a source install from the SymbiYosys repository.",
    "boolector": "Install a formal SMT solver, for example Ubuntu package boolector.",
    "z3": "Install a formal SMT solver, for example Ubuntu package z3.",
    "yices": "Install Yices from its upstream packages if your distribution does not provide it.",
    "gtkwave": "Install gtkwave for waveform inspection; it is optional for TRAMA flows.",
}


VERSION_ARGS = {
    "yosys": ["-V"],
    "iverilog": ["-V"],
    "vvp": ["-V"],
    "verilator": ["--version"],
    "sby": ["--version"],
    "boolector": ["--version"],
    "z3": ["--version"],
    "yices": ["--version"],
    "gtkwave": ["--version"],
}


ENV_TOOL_NAMES = {
    "yosys": "TRAMA_YOSYS",
    "iverilog": "TRAMA_IVERILOG",
    "vvp": "TRAMA_VVP",
    "verilator": "TRAMA_VERILATOR",
    "sby": "TRAMA_SBY",
    "boolector": "TRAMA_BOOLECTOR",
    "z3": "TRAMA_Z3",
    "yices": "TRAMA_YICES",
    "gtkwave": "TRAMA_GTKWAVE",
}


@dataclass(frozen=True)
class ToolInfo:
    name: str
    available: bool
    path: str | None = None
    source: str | None = None
    backend: str | None = None
    version: str | None = None
    install_hint: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "path": self.path,
            "source": self.source,
            "backend": self.backend,
            "version": self.version,
            "install_hint": self.install_hint,
        }


@dataclass(frozen=True)
class EDACommandResult:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    backend: str
    duration_seconds: float
    timed_out: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "returncode": self.returncode,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "backend": self.backend,
            "duration_seconds": self.duration_seconds,
            "timed_out": self.timed_out,
        }


def selected_backend(requested: str | None = None) -> str:
    value = requested or os.environ.get("TRAMA_EDA_BACKEND", "auto")
    if value not in {"native", "wsl", "auto"}:
        return "auto"
    return value


def detect_wsl(timeout: int = 5) -> dict[str, Any]:
    wsl = shutil.which("wsl")
    result: dict[str, Any] = {
        "available": bool(wsl),
        "path": wsl,
        "distributions": [],
        "default_distribution": None,
        "raw": "",
        "error": "",
    }
    if not wsl:
        result["error"] = "wsl executable not found"
        return result
    try:
        completed = subprocess.run(
            [wsl, "-l", "-v"],
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        result["error"] = str(exc)
        return result
    result["raw"] = _clean_wsl_output(completed.stdout or completed.stderr)
    if completed.returncode != 0:
        result["error"] = result["raw"] or f"wsl exited with {completed.returncode}"
        return result
    distributions, default_distribution = parse_wsl_list(result["raw"])
    result["distributions"] = distributions
    result["default_distribution"] = default_distribution
    if not distributions:
        result["error"] = "wsl is installed but no distributions are registered"
    return result


def parse_wsl_list(text: str) -> tuple[list[str], str | None]:
    distributions: list[str] = []
    default_distribution: str | None = None
    for raw_line in _clean_wsl_output(text).splitlines():
        line = raw_line.strip()
        if not line or line.lower().startswith("name"):
            continue
        is_default = line.startswith("*")
        line = line.lstrip("*").strip()
        parts = re.split(r"\s{2,}|\t+", line)
        name = parts[0].strip() if parts else ""
        if name:
            distributions.append(name)
            if is_default:
                default_distribution = name
    if default_distribution is None and distributions:
        default_distribution = distributions[0]
    return distributions, default_distribution


def discover_toolchain(
    backend: str | None = None,
    include_versions: bool = True,
    timeout: int = 5,
) -> dict[str, Any]:
    requested_backend = selected_backend(backend)
    wsl = detect_wsl(timeout=timeout)
    tools: dict[str, Any] = {}
    for tool in EDA_TOOLS:
        tools[tool] = resolve_tool(
            tool,
            backend=requested_backend,
            include_version=include_versions,
            wsl_info=wsl,
            timeout=timeout,
        ).to_dict()
    wsl_tool_probes = _probe_wsl_tools(EDA_TOOLS, wsl, timeout) if requested_backend == "wsl" else {}
    host_confirmed = _host_wsl_confirmed_by_user(requested_backend)
    environment_can_access_wsl = bool(
        wsl.get("available")
        and (
            wsl.get("distributions")
            or any(info.get("backend") == "wsl" and info.get("available") for info in tools.values())
        )
    )
    wsl = dict(wsl)
    wsl["host_wsl_confirmed_by_user"] = host_confirmed
    wsl["environment_can_access_wsl"] = environment_can_access_wsl
    if host_confirmed and not environment_can_access_wsl:
        wsl["reason"] = (
            "execution environment isolation or no visible registered distributions"
        )
    if wsl_tool_probes:
        wsl["tool_probes"] = wsl_tool_probes
    selected = _effective_backend(requested_backend, wsl)
    formal_compatibility = probe_formal_compatibility(tools, timeout=timeout)
    return {
        "version": __version__,
        "metadata": runtime_metadata(selected, include_tools=False),
        "requested_backend": requested_backend,
        "selected_backend": selected,
        "tools": tools,
        "formal_compatibility": formal_compatibility,
        "wsl": wsl,
    }


def probe_formal_compatibility(
    tools: dict[str, Any],
    timeout: int = 5,
) -> dict[str, Any]:
    """Check that the installed SBY/Yosys pair supports the generated flow."""
    sby = tools.get("sby", {})
    yosys = tools.get("yosys", {})
    result: dict[str, Any] = {
        "status": "not_applicable",
        "required_yosys_commands": [
            "hierarchy -smtcheck",
            "write_jny",
            "write_rtlil",
        ],
        "missing_commands": [],
        "reason": "",
    }
    if not sby.get("available") or not yosys.get("available"):
        result["status"] = "missing_tool"
        result["reason"] = "both sby and yosys are required"
        return result
    yosys_path = yosys.get("path")
    if not yosys_path:
        result["status"] = "missing_tool"
        result["reason"] = "Yosys path is unavailable"
        return result
    try:
        hierarchy_probe = subprocess.run(
            [yosys_path, "-Q", "-p", "hierarchy -smtcheck"],
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
        completed = subprocess.run(
            [yosys_path, "-Q", "-p", "help write_jny; help write_rtlil"],
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        result["status"] = "probe_failed"
        result["reason"] = str(exc)
        return result
    hierarchy_transcript = f"{hierarchy_probe.stdout}\n{hierarchy_probe.stderr}"
    transcript = f"{completed.stdout}\n{completed.stderr}"
    missing = []
    if "Unknown option or option in arguments" in hierarchy_transcript:
        missing.append("hierarchy -smtcheck")
    for command in ("write_jny", "write_rtlil"):
        if command not in transcript or f"No such command or cell type: {command}" in transcript:
            missing.append(command)
    result["missing_commands"] = missing
    if missing:
        result["status"] = "incompatible"
        result["reason"] = (
            "installed Yosys lacks commands emitted by the installed SymbiYosys; "
            "use a matched OSS CAD Suite or pinned tool versions"
        )
    else:
        result["status"] = "compatible"
    return result


def resolve_tool(
    name: str,
    backend: str | None = None,
    include_version: bool = True,
    wsl_info: dict[str, Any] | None = None,
    timeout: int = 5,
) -> ToolInfo:
    requested_backend = selected_backend(backend)
    env_tool = _resolve_env_tool(name, include_version=include_version, timeout=timeout)
    if env_tool.available:
        return env_tool

    if requested_backend == "wsl":
        return _resolve_wsl_tool(name, wsl_info or detect_wsl(timeout), include_version, timeout)
    if requested_backend == "native":
        return _resolve_native_tool(name, include_version, timeout)

    native = _resolve_native_tool(name, include_version, timeout)
    if native.available:
        return native
    return _resolve_wsl_tool(name, wsl_info or detect_wsl(timeout), include_version, timeout)


def run_eda_command(
    command: Sequence[str],
    cwd: Path,
    backend: str | None = None,
    timeout: int | None = None,
) -> EDACommandResult:
    requested_backend = selected_backend(backend)
    tool = resolve_tool(Path(command[0]).stem, backend=requested_backend, include_version=False)
    actual_backend = tool.backend or _effective_backend(requested_backend, detect_wsl())
    started = time.monotonic()
    if actual_backend == "wsl":
        completed = _run_wsl_command(command, cwd, tool, timeout)
    else:
        completed = _run_native_command(command, cwd, timeout)
    duration = time.monotonic() - started
    return EDACommandResult(
        command=completed["command"],
        returncode=completed["returncode"],
        stdout=completed["stdout"],
        stderr=completed["stderr"],
        backend=actual_backend,
        duration_seconds=duration,
        timed_out=completed.get("timed_out", False),
    )


def runtime_metadata(
    selected_eda_backend: str | None = None,
    include_tools: bool = True,
) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "trama_version": __version__,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(),
        "platform": sys.platform,
        "python_version": platform.python_version(),
        "selected_eda_backend": selected_eda_backend or selected_backend(None),
        "result_kind": "measured_or_generated",
    }
    if include_tools:
        metadata["toolchain"] = discover_toolchain(
            backend=selected_eda_backend or selected_backend(None),
            include_versions=False,
        )
    return metadata


def render_toolchain_summary(report: dict[str, Any]) -> str:
    lines = [
        "TRAMA EDA Toolchain Doctor",
        f"  requested backend: {report.get('requested_backend')}",
        f"  selected backend: {report.get('selected_backend')}",
    ]
    wsl = report.get("wsl", {})
    lines.append(
        "  WSL: "
        + (
            f"available distributions={wsl.get('distributions')}"
            if wsl.get("available") and wsl.get("distributions")
            else f"unavailable or unconfigured ({wsl.get('error') or 'not found'})"
        )
    )
    lines.append("  tools:")
    for name in EDA_TOOLS:
        info = report["tools"][name]
        if info.get("available"):
            lines.append(
                f"    {name}: yes backend={info.get('backend')} "
                f"source={info.get('source')} version={info.get('version')}"
            )
        else:
            lines.append(f"    {name}: no hint={info.get('install_hint')}")
    compatibility = report.get("formal_compatibility")
    if compatibility:
        lines.append(
            "  formal compatibility: "
            f"{compatibility.get('status')}"
            + (f" ({compatibility.get('reason')})" if compatibility.get("reason") else "")
        )
        if compatibility.get("missing_commands"):
            lines.append(
                "    missing Yosys commands: "
                + ", ".join(compatibility["missing_commands"])
            )
    return "\n".join(lines) + "\n"


def write_toolchain_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def windows_to_wsl_path(path: Path | str) -> str:
    text = str(path)
    match = re.match(r"^([A-Za-z]):[\\/](.*)$", text)
    if not match:
        return text.replace("\\", "/")
    drive = match.group(1).lower()
    rest = match.group(2).replace("\\", "/")
    return f"/mnt/{drive}/{rest}"


def _resolve_env_tool(name: str, include_version: bool, timeout: int) -> ToolInfo:
    env_name = ENV_TOOL_NAMES.get(name, f"TRAMA_{name.upper()}")
    value = os.environ.get(env_name)
    if not value:
        return _missing_tool(name)
    version = _tool_version_native(value, name, timeout) if include_version else None
    return ToolInfo(
        name=name,
        available=True,
        path=value,
        source="env",
        backend="native",
        version=version,
        install_hint=None,
    )


def _resolve_native_tool(name: str, include_version: bool, timeout: int) -> ToolInfo:
    executable = shutil.which(name)
    if not executable:
        return _missing_tool(name)
    version = _tool_version_native(executable, name, timeout) if include_version else None
    return ToolInfo(
        name=name,
        available=True,
        path=executable,
        source=_source_for_path(executable),
        backend="native",
        version=version,
        install_hint=None,
    )


def _resolve_wsl_tool(
    name: str,
    wsl_info: dict[str, Any],
    include_version: bool,
    timeout: int,
) -> ToolInfo:
    distro = os.environ.get("TRAMA_WSL_DISTRO") or wsl_info.get("default_distribution")
    if not wsl_info.get("available") or (not wsl_info.get("distributions") and not distro):
        return _missing_tool(name)
    command = f"command -v {name}"
    found = _run_wsl_shell(command, distro=distro, timeout=timeout)
    if found.returncode != 0 or not found.stdout.strip():
        return _missing_tool(name)
    path = found.stdout.strip().splitlines()[-1]
    version = None
    if include_version:
        args = " ".join(VERSION_ARGS.get(name, ["--version"]))
        version_result = _run_wsl_shell(f"{path} {args}", distro=distro, timeout=timeout)
        version = _first_version_line(version_result.stdout, version_result.stderr)
    return ToolInfo(
        name=name,
        available=True,
        path=path,
        source="wsl",
        backend="wsl",
        version=version,
        install_hint=None,
    )


def _run_native_command(
    command: Sequence[str],
    cwd: Path,
    timeout: int | None,
) -> dict[str, Any]:
    try:
        completed = subprocess.run(
            list(command),
            cwd=str(cwd),
            env=eda_runtime_env(command),
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
        return {
            "command": list(command),
            "returncode": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "command": list(command),
            "returncode": -1,
            "stdout": _timeout_output(exc.stdout),
            "stderr": _timeout_output(exc.stderr) or "command timed out",
            "timed_out": True,
        }


def _run_wsl_command(
    command: Sequence[str],
    cwd: Path,
    tool: ToolInfo,
    timeout: int | None,
) -> dict[str, Any]:
    distro = os.environ.get("TRAMA_WSL_DISTRO")
    wsl_cwd = windows_to_wsl_path(cwd)
    executable = tool.path or command[0]
    shell_command = " ".join([_shell_quote(executable), *(_shell_quote(item) for item in command[1:])])
    return _run_wsl_shell_dict(f"cd {_shell_quote(wsl_cwd)} && {shell_command}", distro, timeout)


def _run_wsl_shell(command: str, distro: str | None, timeout: int | None) -> subprocess.CompletedProcess[str]:
    args = [shutil.which("wsl") or "wsl"]
    if distro:
        args.extend(["-d", distro])
    args.extend(["sh", "-lc", command])
    return subprocess.run(
        args,
        text=True,
        capture_output=True,
        check=False,
        timeout=timeout,
    )


def _run_wsl_shell_dict(command: str, distro: str | None, timeout: int | None) -> dict[str, Any]:
    args = [shutil.which("wsl") or "wsl"]
    if distro:
        args.extend(["-d", distro])
    args.extend(["sh", "-lc", command])
    try:
        completed = subprocess.run(
            args,
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
        return {
            "command": args,
            "returncode": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "command": args,
            "returncode": -1,
            "stdout": _timeout_output(exc.stdout),
            "stderr": _timeout_output(exc.stderr) or "command timed out",
            "timed_out": True,
        }


def _timeout_output(output: bytes | str | None) -> str:
    return output.decode(errors="replace") if isinstance(output, bytes) else output or ""


def _tool_version_native(executable: str, name: str, timeout: int) -> str | None:
    args = [executable, *VERSION_ARGS.get(name, ["--version"])]
    result = _run_native_command(args, Path.cwd(), timeout)
    return _first_version_line(result["stdout"], result["stderr"])


def _first_version_line(stdout: str, stderr: str) -> str | None:
    for text in (stdout, stderr):
        for raw_line in str(text or "").splitlines():
            line = raw_line.strip()
            if line:
                return line
    return None


def eda_runtime_env(command: Sequence[str]) -> dict[str, str]:
    env = os.environ.copy()
    path_entries = _runtime_path_entries(command)
    if path_entries:
        env["PATH"] = os.pathsep.join(path_entries + [env.get("PATH", "")])
    temp_dir = _runtime_temp_dir(env)
    if temp_dir:
        env["TMPDIR"] = temp_dir
        env["TMP"] = temp_dir
        env["TEMP"] = temp_dir
    return env


def _runtime_temp_dir(env: dict[str, str]) -> str | None:
    override = env.get("TRAMA_EDA_TMPDIR")
    if override:
        return override
    if os.name == "posix" and Path("/tmp").is_dir():
        if env.get("WSL_DISTRO_NAME"):
            return "/tmp"
        if any(_is_wsl_windows_mount_path(env.get(name)) for name in ("TMPDIR", "TMP", "TEMP")):
            return "/tmp"
    return None


def _is_wsl_windows_mount_path(value: str | None) -> bool:
    return bool(value and re.match(r"^/mnt/[A-Za-z]/", value))


def _runtime_path_entries(command: Sequence[str]) -> list[str]:
    entries: list[str] = []
    for raw in command:
        executable = Path(raw)
        stem = executable.stem.lower()
        if stem in {"iverilog", "vvp"}:
            entries.extend(_scoop_app_bins(executable, "iverilog"))
        elif stem.startswith("yosys"):
            entries.extend(_scoop_app_bins(executable, "yosys"))
    deduped: list[str] = []
    for entry in entries:
        if entry and entry not in deduped and Path(entry).exists():
            deduped.append(entry)
    return deduped


def _scoop_app_bins(executable: Path, app: str) -> list[str]:
    parts = [part.lower() for part in executable.parts]
    if "scoop" not in parts:
        return []
    scoop_index = parts.index("scoop")
    scoop_root = Path(*executable.parts[: scoop_index + 1])
    return [
        str(scoop_root / "apps" / app / "current" / "bin"),
        str(scoop_root / "apps" / app / "current"),
    ]


def _missing_tool(name: str) -> ToolInfo:
    return ToolInfo(
        name=name,
        available=False,
        install_hint=INSTALL_HINTS.get(name, "Install the tool and ensure it is on PATH."),
    )


def _host_wsl_confirmed_by_user(requested_backend: str) -> bool:
    value = os.environ.get("TRAMA_HOST_WSL_CONFIRMED", "")
    if value.lower() in {"1", "true", "yes"}:
        return True
    return requested_backend == "wsl" and os.environ.get("TRAMA_WSL_DISTRO") == "Ubuntu"


def _probe_wsl_tools(
    tools: Sequence[str],
    wsl_info: dict[str, Any],
    timeout: int,
) -> dict[str, Any]:
    distro = os.environ.get("TRAMA_WSL_DISTRO") or wsl_info.get("default_distribution")
    if not wsl_info.get("available") or not distro:
        return {}
    probes: dict[str, Any] = {}
    for tool in tools:
        command = f"command -v {tool}"
        try:
            completed = _run_wsl_shell(command, distro=distro, timeout=timeout)
            probes[tool] = {
                "command": ["wsl", "-d", distro, "sh", "-lc", command],
                "returncode": completed.returncode,
                "stdout": completed.stdout.strip(),
                "stderr": completed.stderr.strip(),
            }
        except (OSError, subprocess.TimeoutExpired) as exc:
            probes[tool] = {
                "command": ["wsl", "-d", distro, "sh", "-lc", command],
                "returncode": -1,
                "stdout": "",
                "stderr": str(exc),
            }
    return probes


def _source_for_path(path: str) -> str:
    lowered = path.lower()
    if "\\scoop\\" in lowered or "/scoop/" in lowered:
        return "scoop"
    return "native"


def _effective_backend(requested_backend: str, wsl_info: dict[str, Any]) -> str:
    if requested_backend in {"native", "wsl"}:
        return requested_backend
    if wsl_info.get("available") and wsl_info.get("distributions"):
        return "auto"
    return "native"


def _shell_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def _clean_wsl_output(text: str) -> str:
    return text.replace("\x00", "")
