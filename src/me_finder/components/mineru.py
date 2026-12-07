"""Install and supervise MEFinder-managed MinerU runtimes."""

from __future__ import annotations

import json
import os
import platform
import re
import socket
import subprocess
import tarfile
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Mapping, Optional, Sequence
from urllib.request import Request, getproxies, urlopen

from ..import_resume import atomic_write_json
from ..parsers.mineru_local_provider import MinerULocalConfig, MinerULocalProvider
from ..parsers.mineru_local_settings import (
    clear_managed_mineru, configure_managed_mineru, legacy_managed_mineru_config,
    mineru_local_config_summary,
)
from ..parsers.provider import ParserProviderError
from .install import cancel_and_join_operations, stop_process, wait_unless_cancelled
from .local_ocr_installer import (
    LOCAL_OCR_MANIFEST_FILE, PlatformManifest, current_platform_key,
    load_local_ocr_installer_manifest,
)
from .runner import (
    ManagedSlotInstaller, ManagedSlotState, atomic_swap_dir, check_action_preconditions,
    ensure_uv_binary, load_json_object, popen_creationflags, prepare_staging, read_json_mapping,
    read_log_error_tail, run_logged_command, run_operation_worker, stream_url, uv_base_env,
    uv_pip_install_command, uv_venv_command, verify_uv_archive,
)

MANAGED_MINERU_COMPONENT_DIR = "components/mineru"
ACTIVE_STATES = frozenset(
    {"provisioning", "downloading_models", "validating", "starting", "cleaning"}
)
_MODEL_DOWNLOAD_ESTIMATES = {"pipeline": 2_595_586_833, "vlm": 2_328_028_720}
_MODEL_DOWNLOAD_ATTEMPTS = 3
_MODEL_DOWNLOAD_RETRY_DELAYS = (2, 5)
_MODEL_DOWNLOAD_STALL_SECONDS = 120
_PYPI_INSTALL_STALL_SECONDS = 300
_DOWNLOAD_SPEED_WINDOW_SECONDS = 30
_MODEL_NETWORK_ERROR_PATTERN = re.compile(
    r"ConnectionError|Network error|Request middleware error|ConnectError|"
    r"ReadTimeout|ReadError|Connection reset|Connection aborted|"
    r"Temporary failure in name resolution|I/O error|"
    r"error decoding response body|IncompleteRead|ChunkedEncodingError|"
    r"模型下载连续 2 分钟无数据变化",
    re.IGNORECASE,
)
_VERSION_PATTERN = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_MINERU_REQUIREMENT = re.compile(r"^mineru(\[[a-z0-9,_-]+\])?==(?P<version>[^\s]+)$")


class ManagedMinerUError(RuntimeError):
    pass


class _Cancelled(ManagedMinerUError):
    pass


_MINERU_ERRORS = (
    ManagedMinerUError, OSError, ValueError, json.JSONDecodeError,
    subprocess.SubprocessError, tarfile.TarError, zipfile.BadZipFile,
)


@dataclass(frozen=True)
class MinerUProfile:
    profile_id: str
    display_name: str
    packages: tuple[str, ...]
    model_type: str
    backend: str
    minimum_memory_gb: int
    minimum_disk_gb: int
    tier: str = "standard"
    minimum_vram_gb: int = 0
    model_download_bytes: int = 0


@dataclass(frozen=True)
class MinerUManifest:
    version: str
    python: str
    profiles: Dict[str, MinerUProfile]
    supported_profiles: tuple[str, ...]
    platform: Optional[PlatformManifest]
    series: str = ""
    config_style: str = "tools_json"
    model_download_args: tuple[str, ...] = ()
    pinned_version: str = ""
    series_config_styles: Mapping[str, str] = field(default_factory=dict)


def managed_mineru_component_root(runtime_root: Path, platform_key: str) -> Path:
    """Return where this platform's managed MinerU profiles live."""

    legacy_root = Path(runtime_root) / MANAGED_MINERU_COMPONENT_DIR
    for receipt_path in legacy_root.glob("*/installed.json"):
        receipt = read_json_mapping(receipt_path)
        if receipt and receipt.get("platform", platform_key) == platform_key:
            return legacy_root
    return legacy_root / "platforms" / platform_key


def _version_key(value: str) -> Optional[tuple[int, int, int]]:
    match = _VERSION_PATTERN.match(str(value or "").strip())
    return tuple(int(part) for part in match.groups()) if match else None  # type: ignore[return-value]


def _load_mineru_raw(path: Path) -> Mapping[str, object]:
    payload = load_json_object(path, error=ManagedMinerUError, message="MinerU 组件清单无法读取。")
    raw = payload.get("mineru") if isinstance(payload, Mapping) else None
    if not isinstance(raw, Mapping):
        raise ManagedMinerUError("组件清单缺少 MinerU 定义。")
    return raw


def _read_url_bytes(url: str) -> bytes:
    with urlopen(Request(url, headers={"Accept": "application/json"}), timeout=15) as response:
        return response.read(8 * 1024 * 1024)


def resolve_managed_mineru_version(
    path: Path, *, platform_key: Optional[str] = None,
    fetch: Optional[Callable[[str], bytes]] = None,
) -> Dict[str, object]:
    """Pick the newest MinerU release inside the manifest's compatible range."""

    raw = _load_mineru_raw(path)
    pinned = str(raw.get("version") or "")
    result: Dict[str, object] = {"pinned": pinned, "resolved": pinned, "source": "manifest", "detail": ""}
    upgrade = raw.get("auto_upgrade")
    if not isinstance(upgrade, Mapping):
        return result
    metadata_url = str(upgrade.get("metadata_url") or "")
    minimum = _version_key(str(upgrade.get("minimum") or pinned))
    below = _version_key(str(upgrade.get("below") or ""))
    pinned_key = _version_key(pinned)
    if not metadata_url or minimum is None or below is None or pinned_key is None:
        return result
    raw_series = raw.get("series")
    supported_series = {str(k) for k in raw_series} if isinstance(raw_series, Mapping) else set()
    try:
        metadata = json.loads((fetch or _read_url_bytes)(metadata_url).decode("utf-8"))
    except Exception as exc:  # network, TLS, JSON, decoding - all non-fatal
        result["detail"] = f"无法读取 PyPI 版本列表：{exc}"
        return result
    releases = metadata.get("releases") if isinstance(metadata, Mapping) else None
    if not isinstance(releases, Mapping):
        result["detail"] = "PyPI 版本列表结构无法识别。"
        return result
    best = pinned_key
    for candidate, files in releases.items():
        key = _version_key(str(candidate))
        if (
            key is None or key <= best or not (minimum <= key < below)
            or str(key[0]) not in supported_series
            or not isinstance(files, list) or not files
            or all(isinstance(item, Mapping) and item.get("yanked") for item in files)
        ):
            continue
        best = key
    resolved = ".".join(str(part) for part in best)
    result["resolved"] = resolved
    result["source"] = "pypi" if resolved != pinned else "manifest"
    return result


def load_managed_mineru_manifest(
    path: Path, *, platform_key: Optional[str] = None, version: Optional[str] = None
) -> MinerUManifest:
    """Load the resolved MinerU profile recipe and shared platform metadata."""

    raw = _load_mineru_raw(path)
    raw_profiles, raw_platforms, raw_series = raw.get("profiles"), raw.get("platforms"), raw.get("series")
    if not all(isinstance(m, Mapping) for m in (raw_profiles, raw_platforms, raw_series)):
        raise ManagedMinerUError("MinerU 组件清单结构无效。")
    selected_key = platform_key or current_platform_key()
    supported = raw_platforms.get(selected_key, [])  # type: ignore[union-attr]
    if not isinstance(supported, list):
        raise ManagedMinerUError("MinerU 平台安装矩阵无效。")
    pinned = str(raw.get("version") or "")
    resolved_version = str(version or pinned)
    key = _version_key(resolved_version)
    series = str(key[0]) if key else ""
    series_manifest = raw_series.get(series)  # type: ignore[union-attr]
    if not isinstance(series_manifest, Mapping):
        raise ManagedMinerUError(f"MinerU {resolved_version} 属于未支持的大版本系列，请更新 MEFinder。")
    series_packages = series_manifest.get("packages")
    if not isinstance(series_packages, Mapping):
        raise ManagedMinerUError("MinerU 系列安装配方无效。")
    profiles: Dict[str, MinerUProfile] = {}
    for profile_id, item in raw_profiles.items():  # type: ignore[union-attr]
        if not isinstance(profile_id, str) or not isinstance(item, Mapping):
            raise ManagedMinerUError("MinerU 组件配置无效。")
        packages = _series_profile_packages(series_packages.get(profile_id), selected_key, resolved_version)
        if profile_id in supported and not packages:
            raise ManagedMinerUError("MinerU 安装包未固定到目标版本。")
        profiles[profile_id] = MinerUProfile(
            profile_id=profile_id,
            display_name=str(item.get("display_name") or profile_id),
            packages=packages,
            model_type=str(item.get("model_type") or ""),
            backend=str(item.get("backend") or ""),
            tier=str(item.get("tier") or "standard"),
            minimum_memory_gb=int(item.get("minimum_memory_gb") or 0),
            minimum_disk_gb=int(item.get("minimum_disk_gb") or 0),
            minimum_vram_gb=int(item.get("minimum_vram_gb") or 0),
            model_download_bytes=int(
                item.get("model_download_bytes") or _MODEL_DOWNLOAD_ESTIMATES.get(profile_id, 0)
            ),
        )
    if any(not isinstance(item, str) or item not in profiles for item in supported):
        raise ManagedMinerUError("MinerU 平台安装矩阵无效。")
    download_args = series_manifest.get("model_download_args")
    if not isinstance(download_args, list) or not all(isinstance(item, str) for item in download_args):
        raise ManagedMinerUError("MinerU 模型下载参数无效。")
    _, selected_platform = load_local_ocr_installer_manifest(Path(path), platform_key=selected_key)
    return MinerUManifest(
        version=resolved_version, python=str(raw.get("python") or ""), profiles=profiles,
        supported_profiles=tuple(supported), platform=selected_platform, series=series,
        config_style=str(series_manifest.get("config_style") or "tools_json"),
        model_download_args=tuple(download_args), pinned_version=pinned,
        series_config_styles={
            str(k): str(v.get("config_style") or "tools_json")
            for k, v in raw_series.items() if isinstance(v, Mapping)  # type: ignore[union-attr]
        },
    )


def _series_profile_packages(entry: object, platform_key: str, version: str) -> tuple[str, ...]:
    if not isinstance(entry, Mapping):
        return ()
    raw = entry.get(platform_key)
    if raw is None:
        raw = entry.get("default")
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list) or not raw:
        return ()
    packages: list[str] = []
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            return ()
        req = item.replace("{version}", version)
        match = _MINERU_REQUIREMENT.match(req)
        if match is not None and match.group("version") != version:
            return ()
        packages.append(req)
    return tuple(packages) if any(_MINERU_REQUIREMENT.match(p) for p in packages) else ()


def _cpu_hardware() -> Dict[str, object]:
    return {
        "kind": "cpu", "name": "CPU", "vlm_supported": False,
        "recommended_profile": "pipeline", "vram_mb": None, "compute_capability": None,
    }


def detect_mineru_hardware(
    *, platform_key: Optional[str] = None, command_runner: Callable = subprocess.run
) -> Dict[str, object]:
    """Detect local accelerator capabilities to recommend a MinerU profile."""

    key = platform_key or current_platform_key()
    if key == "darwin-arm64":
        memory_mb, detection_error = None, ""
        try:
            res = command_runner(
                ["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=10, check=True
            )
            memory_mb = int(res.stdout.strip()) // (1024 * 1024)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            detection_error = f"无法读取统一内存：{exc}"
        try:
            major_version = int(platform.mac_ver()[0].split(".", 1)[0])
        except ValueError:
            major_version = 0
            detection_error = detection_error or "无法识别 macOS 版本"
        supported = memory_mb is not None and memory_mb >= 16 * 1024 and major_version >= 14
        return {
            "kind": "apple_silicon", "name": "Apple Silicon", "vlm_supported": supported,
            "recommended_profile": "vlm" if supported else "pipeline",
            "vram_mb": None, "memory_mb": memory_mb,
            "compute_capability": None, "detection_error": detection_error,
        }
    if key not in {"win32-x86_64", "linux-x86_64"}:
        return _cpu_hardware()
    try:
        res = command_runner(
            ["nvidia-smi", "--query-gpu=name,memory.total,compute_cap", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=True,
            creationflags=popen_creationflags(key == "win32-x86_64"),
        )
    except (OSError, subprocess.SubprocessError):
        return _cpu_hardware()
    candidates = []
    for line in res.stdout.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 3:
            continue
        try:
            candidates.append((int(float(parts[1])), float(parts[2]), parts[0]))
        except ValueError:
            continue
    if not candidates:
        raise ManagedMinerUError("nvidia-smi 未返回可识别的显卡信息。")
    memory, capability, name = max(candidates)
    supported = memory >= 8192 and capability >= 7.0
    return {
        "kind": "nvidia", "name": name, "vlm_supported": supported,
        "recommended_profile": "vlm" if supported else "pipeline",
        "vram_mb": memory, "compute_capability": capability,
    }


class ManagedMinerU(ManagedSlotInstaller):
    component_id = "mineru-local"
    _error_type = ManagedMinerUError
    _cancel_error_type = _Cancelled
    _active_states = ACTIVE_STATES
    _cancel_error_message = "该 MinerU 组件当前没有可取消的操作。"
    _default_speed_window = _DOWNLOAD_SPEED_WINDOW_SECONDS
    _uv_rolling_window = True
    _keep_none_messages = False
    _clock = staticmethod(lambda: time.monotonic())

    def __init__(
        self, runtime_root: Path, config_path: Path, *,
        manifest_path: Path | Callable[[], Path] = LOCAL_OCR_MANIFEST_FILE,
        platform_key: Optional[str] = None,
        opener: Callable = urlopen,
        process_launcher: Callable = subprocess.Popen,
        hardware_detector: Optional[Callable[[], Dict[str, object]]] = None,
        catalog_summary: Optional[Callable[[], Dict[str, object]]] = None,
        version_fetch: Optional[Callable[[str], bytes]] = None,
    ) -> None:
        self.runtime_root = Path(runtime_root).resolve()
        self.config_path = Path(config_path).resolve()
        self._manifest_path = manifest_path
        self.platform_key = platform_key or current_platform_key()
        self.component_root = managed_mineru_component_root(self.runtime_root, self.platform_key)
        self.opener = opener
        self.process_launcher = process_launcher
        self._hardware_detector = hardware_detector or (
            lambda: detect_mineru_hardware(platform_key=self.platform_key)
        )
        self._hardware = self._hardware_detector()
        self._catalog_summary = catalog_summary
        self.manifest = load_managed_mineru_manifest(
            self._current_manifest_path(), platform_key=self.platform_key
        )
        self._version_fetch = version_fetch
        self._version_resolution: Dict[str, object] = {
            "pinned": self.manifest.pinned_version or self.manifest.version,
            "resolved": self.manifest.version, "source": "manifest", "detail": "",
        }
        self._lock = threading.RLock()
        self._operation_lock = threading.Lock()
        self._service_process: Optional[subprocess.Popen] = None
        self._service_profile = self._service_endpoint = ""
        self._service_log = None
        self._states = self._init_slot_states(self.manifest.profiles, self._installed)
        legacy = legacy_managed_mineru_config(self.config_path)
        profile_id = str(legacy.get("managed_profile") or "")
        if legacy and self._installed(profile_id):
            configure_managed_mineru(
                self.config_path, endpoint=str(legacy["endpoint"]),
                backend=str(legacy["backend"]), profile=profile_id,
            )

    def summary(self) -> Dict[str, object]:
        with self._lock:
            profiles = [self._profile_summary(pid, st) for pid, st in self._states.items()]
            process = self._service_process
            running = process is not None and process.poll() is None
        result: Dict[str, object] = {
            "supported": self.manifest.platform is not None,
            "platform": self.platform_key,
            "version": self.manifest.version,
            "pinned_version": self.manifest.pinned_version or self.manifest.version,
            "series": self.manifest.series,
            "version_source": str(self._version_resolution.get("source") or "manifest"),
            "version_detail": str(self._version_resolution.get("detail") or ""),
            "hardware": dict(self._hardware),
            "profiles": profiles,
            "service": {
                "running": running,
                "profile": self._service_profile if running else "",
                "endpoint": self._service_endpoint if running else "",
            },
        }
        if self._catalog_summary is not None:
            result["catalog"] = self._catalog_summary()
        return result

    def refresh_available_version(self) -> Dict[str, object]:
        """Re-target the newest compatible MinerU release without failing offline."""

        with self._lock:
            if any(state.operation is not None for state in self._states.values()):
                self._version_resolution = {
                    **self._version_resolution, "detail": "组件正在操作中，暂不检查新版本。",
                }
                return self.summary()
        resolution = self._resolve_version()
        with self._lock:
            self._version_resolution = dict(self._retarget(resolution))
        return self.summary()

    def _resolve_version(self) -> Dict[str, object]:
        return resolve_managed_mineru_version(
            self._current_manifest_path(), platform_key=self.platform_key, fetch=self._version_fetch
        )

    def _retarget(self, resolution: Mapping[str, object]) -> Dict[str, object]:
        resolved = str(resolution.get("resolved") or "")
        if not resolved or resolved == self.manifest.version:
            return dict(resolution)
        try:
            self.manifest = load_managed_mineru_manifest(
                self._current_manifest_path(), platform_key=self.platform_key, version=resolved
            )
        except ManagedMinerUError as exc:
            return {
                **resolution, "resolved": self.manifest.version,
                "source": "manifest", "detail": str(exc),
            }
        return dict(resolution)

    def diagnostics(self) -> Dict[str, object]:
        summary = self.summary()
        return self._slot_diagnostics(
            "profiles", "installed", summary=summary,
            service_running=bool(summary["service"]["running"]),
        )

    def refresh_manifest(self) -> None:
        manifest = load_managed_mineru_manifest(
            self._current_manifest_path(), platform_key=self.platform_key
        )
        with self._lock:
            if any(state.operation for state in self._states.values()):
                return
            self.manifest = manifest
            self._rebuild_slot_states(manifest.profiles, self._installed)

    def perform(self, payload: Mapping[str, object]) -> Dict[str, object]:
        action = str(payload.get("action") or "").strip().lower()
        if action == "check-updates":
            return self.refresh_available_version()
        requested = str(payload.get("profile") or "auto").strip().lower()
        profile_id = str(self._hardware["recommended_profile"]) if requested == "auto" else requested
        if profile_id not in self.manifest.profiles:
            raise ManagedMinerUError("未知的 MinerU 本地组件。")
        if profile_id not in self.manifest.supported_profiles:
            raise ManagedMinerUError("当前平台不支持该 MinerU 组件。")
        if profile_id == "vlm" and not self._hardware["vlm_supported"]:
            raise ManagedMinerUError("当前显卡未通过 VLM 最低要求检测。")
        if action == "cancel":
            self._cancel(profile_id)
            return self.summary()
        if action == "stop":
            self.stop()
            return self.summary()
        if action not in {"install", "update", "start", "validate", "uninstall"}:
            raise ManagedMinerUError("不支持的 MinerU 本地组件操作。")
        self._start_operation(profile_id, action)
        return self.summary()

    def start_installed_if_managed(self) -> bool:
        config = mineru_local_config_summary(self.config_path)
        profile_id = str(config.get("managed_profile") or "")
        if config.get("managed") is not True or not self._installed(profile_id):
            return False
        self._start_operation(profile_id, "start")
        return True

    def stop(self) -> None:
        with self._lock:
            process, self._service_process = self._service_process, None
            self._service_profile = self._service_endpoint = ""
            log, self._service_log = self._service_log, None
        if process is not None:
            stop_process(process)
        if log is not None:
            log.close()

    def close(self, timeout: float | None = 30) -> bool:
        """Cancel operations and wait for worker file handles to close."""

        stopped = cancel_and_join_operations(
            self._states.values(), self._lock, timeout, before_join=self.stop
        )
        if stopped:
            self.stop()
        return stopped

    def _start_operation(self, profile_id: str, action: str) -> None:
        check_action_preconditions(
            action, self._installed(profile_id), self._update_available(profile_id),
            need_installed={"start", "validate", "uninstall"}, error=ManagedMinerUError,
            installed_msg="该 MinerU 组件已安装。",
            no_update_msg="该 MinerU 组件没有可安装的更新。",
            not_installed_msg="该 MinerU 组件尚未安装。",
        )
        if not self._operation_lock.acquire(blocking=False):
            raise ManagedMinerUError("另一个 MinerU 组件正在操作。")
        initial = {
            "install": "provisioning", "update": "provisioning", "start": "starting",
            "validate": "validating", "uninstall": "cleaning",
        }[action]
        with self._lock:
            manifest = self.manifest
            state = self._reset_slot_state(profile_id, initial, action)
            thread = threading.Thread(
                target=self._operation_worker, args=(profile_id, action, manifest),
                name=f"managed-mineru-{action}-{profile_id}", daemon=True,
            )
            state.thread = thread
        thread.start()

    def _operation_worker(self, profile_id: str, action: str, manifest: MinerUManifest) -> None:
        def body() -> None:
            active_manifest = manifest
            if action in {"install", "update"}:
                with self._lock:
                    self._version_resolution = dict(self._retarget(self._resolve_version()))
                    active_manifest = self.manifest
                self._install(profile_id, active_manifest)
                self._start_service(profile_id)
                message = "安装并启动完成"
            elif action == "start":
                self._start_service(profile_id)
                message = f"运行于 {self._service_endpoint}"
            elif action == "validate":
                self._validate(profile_id)
                message = "组件验证通过"
            else:
                self._uninstall(profile_id)
                message = "组件已卸载"
            self._set_state(
                profile_id, "installed" if action != "uninstall" else "not_installed", message=message
            )

        fallback = lambda: "installed" if self._installed(profile_id) else "not_installed"
        run_operation_worker(
            self._states[profile_id], self._lock, self._operation_lock, body,
            cancel_error=_Cancelled, catch_errors=_MINERU_ERRORS,
            on_cancel=lambda: self._set_state(profile_id, fallback(), message="操作已取消"),
            on_error=lambda exc: self._set_state(profile_id, fallback(), message="操作失败", error=str(exc)),
        )

    def _install(self, profile_id: str, manifest: MinerUManifest) -> None:
        platform_manifest = manifest.platform
        if platform_manifest is None:
            raise ManagedMinerUError("当前平台不在 MinerU 安装矩阵中。")
        if self._service_profile == profile_id:
            self.stop()
        profile = manifest.profiles[profile_id]
        staging = prepare_staging(
            self.component_root, profile_id, clean_stale=True, remove_fn=self._remove_tree
        )
        final = self.component_root / profile_id
        previous = self.component_root / f".previous-{profile_id}-{uuid.uuid4().hex}"
        try:
            uv_path = self._ensure_uv(profile_id, platform_manifest)
            environment = self._install_environment(staging, manifest)
            install_log = staging / "install.log"
            self._set_state(profile_id, "provisioning", message="正在创建独立 Python 环境")
            self._run_command(
                profile_id, uv_venv_command(uv_path, manifest.python, staging / "venv"),
                cwd=staging, environment=environment, log_path=install_log, timeout=1800,
                track_uv_downloads=True,
            )
            python_path = staging / platform_manifest.venv_python
            self._set_state(profile_id, "provisioning", message=f"正在解析并安装 MinerU {manifest.version} 依赖")
            self._run_command(
                profile_id, uv_pip_install_command(uv_path, python_path, profile.packages),
                cwd=staging, environment=environment, log_path=install_log, timeout=3600,
                track_uv_downloads=True, track_directory=staging / ".uv-cache",
                stall_timeout=_PYPI_INSTALL_STALL_SECONDS,
                stall_message="从 PyPI 安装依赖连续 5 分钟无数据变化。请检查网络或代理后重试。",
            )
            downloader = self._venv_executable(staging, "mineru-models-download")
            self._set_state(
                profile_id, "downloading_models", message=f"正在下载 {profile.display_name} 模型",
                total_bytes=profile.model_download_bytes, total_is_estimate=True,
            )
            for attempt in range(1, _MODEL_DOWNLOAD_ATTEMPTS + 1):
                try:
                    self._run_command(
                        profile_id, [str(downloader), *self._model_download_args(profile, manifest)],
                        cwd=staging, environment=environment, log_path=staging / "models.log",
                        timeout=14400, track_directory=staging / "models",
                        estimated_total_bytes=profile.model_download_bytes,
                        stall_timeout=_MODEL_DOWNLOAD_STALL_SECONDS,
                    )
                    break
                except ManagedMinerUError as exc:
                    if not _MODEL_NETWORK_ERROR_PATTERN.search(str(exc)):
                        raise
                    if attempt == _MODEL_DOWNLOAD_ATTEMPTS:
                        raise ManagedMinerUError(
                            "模型下载网络连接中断，已自动重试 2 次。请检查网络或代理后重试。"
                        ) from exc
                    with self._lock:
                        self._states[profile_id].message = f"模型下载网络中断，正在自动重试（{attempt}/2）"
                    wait_unless_cancelled(
                        self._states[profile_id], _MODEL_DOWNLOAD_RETRY_DELAYS[attempt - 1], _Cancelled
                    )
            atomic_write_json(staging / "installed.json", {
                "schema_version": 1, "profile": profile_id, "version": manifest.version,
                "series": manifest.series, "config_style": manifest.config_style,
                "backend": profile.backend, "packages": list(profile.packages),
                "platform": self.platform_key, "installed_at": datetime.now(timezone.utc).isoformat(),
            })

            def _after_swap() -> None:
                if manifest.config_style != "mineru_home":
                    self._rewrite_config_paths(final / "mineru.json", staging, final)
                self._validate(profile_id)

            atomic_swap_dir(
                staging, final, previous, remove_fn=self._remove_tree,
                after_swap=_after_swap, rollback_on=_MINERU_ERRORS,
            )
        finally:
            self._remove_tree(staging)

    def _validate(self, profile_id: str) -> None:
        final = self.component_root / profile_id
        self._run_command(
            profile_id, [str(self._venv_executable(final, "mineru-api")), "--help"],
            cwd=final, environment=self._runtime_environment(final, self._installed_config_style(profile_id)),
            log_path=final / "validation.log", timeout=120,
        )

    def _uninstall(self, profile_id: str) -> None:
        if self._service_profile == profile_id:
            self.stop()
        if mineru_local_config_summary(self.config_path).get("managed_profile") == profile_id:
            clear_managed_mineru(self.config_path)
        self._remove_tree(self.component_root / profile_id)
        if not any(self._installed(item) for item in self.manifest.profiles):
            self._remove_tree(self.component_root / "_tools")
            self._remove_tree(self.component_root / "_python")

    def _start_service(self, profile_id: str) -> None:
        self.stop()
        final = self.component_root / profile_id
        profile = self.manifest.profiles[profile_id]
        port = self._available_port()
        endpoint = f"http://127.0.0.1:{port}"
        log_path = final / "service.log"
        log = log_path.open("ab")
        try:
            process = self.process_launcher(
                [str(self._venv_executable(final, "mineru-api")), "--host", "127.0.0.1", "--port", str(port)],
                cwd=str(final),
                env=self._runtime_environment(final, self._installed_config_style(profile_id)),
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                creationflags=popen_creationflags(),
            )
        except (OSError, ValueError, subprocess.SubprocessError):
            log.close()
            raise
        with self._lock:
            self._service_process, self._service_log = process, log
            self._service_profile, self._service_endpoint = profile_id, endpoint
        deadline = time.monotonic() + 180
        provider = MinerULocalProvider(
            MinerULocalConfig(endpoint=endpoint, backend=profile.backend, timeout_seconds=2)
        )
        try:
            while time.monotonic() < deadline:
                self._raise_if_cancelled(profile_id)
                if process.poll() is not None:
                    self.stop()
                    raise ManagedMinerUError(f"MinerU 本地服务启动失败：{read_log_error_tail(log_path)}")
                try:
                    provider.health()
                    configure_managed_mineru(
                        self.config_path, endpoint=endpoint, backend=profile.backend, profile=profile_id
                    )
                    return
                except ParserProviderError:
                    time.sleep(0.5)
        except _Cancelled:
            self.stop()
            raise
        self.stop()
        raise ManagedMinerUError("MinerU 本地服务启动超时。")

    def _ensure_uv(self, profile_id: str, platform_manifest: PlatformManifest) -> Path:
        uv = platform_manifest.uv
        path, _ = ensure_uv_binary(
            self.component_root, platform_manifest,
            download=lambda archive: self._download_file(profile_id, uv.url, archive, uv.size, uv.sha256),
            remove_tree=self._remove_tree, error=ManagedMinerUError,
        )
        return path

    def _download_file(
        self, profile_id: str, url: str, target: Path, expected_size: int, expected_sha256: str
    ) -> None:
        self._begin_download_progress(profile_id, 0, expected_size)
        stream_url(
            url, target, opener=self.opener, user_agent="MEFinder-MinerU-installer",
            timeout=30, resume_from=0,
            raise_if_cancelled=lambda: self._raise_if_cancelled(profile_id),
            on_progress=lambda count: self._set_download_progress(profile_id, count, expected_size),
            error=ManagedMinerUError,
        )
        verify_uv_archive(target, expected_size, expected_sha256, ManagedMinerUError)

    def _run_command(
        self, profile_id: str, command: Sequence[str], *, cwd: Path,
        environment: Mapping[str, str], log_path: Path, timeout: int,
        track_uv_downloads: bool = False, track_directory: Optional[Path] = None,
        estimated_total_bytes: int = 0, stall_timeout: Optional[float] = None,
        stall_message: str = "模型下载连续 2 分钟无数据变化。",
    ) -> None:
        tracked_bytes = self._model_payload_size(track_directory) if track_directory is not None else 0
        tracked_log_size: Optional[int] = None
        last_activity = time.monotonic()

        def on_tick(now: float, log_offset: int, process: subprocess.Popen) -> None:
            nonlocal tracked_bytes, tracked_log_size, last_activity
            if tracked_log_size is None:
                tracked_log_size = log_offset
            if track_uv_downloads:
                self._update_uv_download_progress(profile_id, log_path, start_offset=log_offset)
                log_size = log_path.stat().st_size
                if log_size != tracked_log_size:
                    tracked_log_size, last_activity = log_size, now
            if track_directory is not None:
                current_bytes = self._model_payload_size(track_directory)
                if not track_uv_downloads:
                    self._set_download_progress(
                        profile_id, current_bytes, estimated_total_bytes, total_is_estimate=True
                    )
                if current_bytes != tracked_bytes:
                    tracked_bytes, last_activity = current_bytes, now
                elif stall_timeout is not None and now - last_activity >= stall_timeout:
                    stop_process(process)
                    raise ManagedMinerUError(stall_message)

        def on_done(log_offset: int) -> None:
            if track_uv_downloads:
                self._update_uv_download_progress(profile_id, log_path, start_offset=log_offset)
            elif track_directory is not None:
                self._set_download_progress(
                    profile_id, self._model_payload_size(track_directory),
                    estimated_total_bytes, total_is_estimate=True,
                )

        needs_hooks = track_uv_downloads or track_directory is not None
        run_logged_command(
            self.process_launcher, command, cwd=cwd, environment=environment,
            log_path=log_path, timeout=timeout, state=self._states[profile_id], lock=self._lock,
            cancel_error=_Cancelled, error=ManagedMinerUError,
            timeout_message="MinerU 安装子进程超时。", exit_prefix="MinerU 安装子进程退出",
            clock=self._clock, on_tick=on_tick if needs_hooks else None,
            on_done=on_done if needs_hooks else None, check_cancel_after=False,
        )

    @staticmethod
    def _model_download_args(profile: MinerUProfile, manifest: MinerUManifest) -> list[str]:
        subs = {"{model_type}": profile.model_type, "{tier}": profile.tier, "{profile}": profile.profile_id}
        args: list[str] = []
        for item in manifest.model_download_args:
            for token, value in subs.items():
                item = item.replace(token, value)
            args.append(item)
        return args

    @staticmethod
    def _config_environment(root: Path, config_style: str) -> Dict[str, str]:
        if config_style == "mineru_home":
            return {"MINERU_HOME": str(root)}
        return {"MINERU_TOOLS_CONFIG_JSON": str(root / "mineru.json")}

    def _installed_config_style(self, profile_id: str) -> str:
        receipt = self._receipt(profile_id)
        recorded = str(receipt.get("config_style") or "")
        if recorded:
            return recorded
        series = str(receipt.get("series") or "")
        return str(self.manifest.series_config_styles.get(series) or "tools_json") if series else "tools_json"

    def _install_environment(self, staging: Path, manifest: MinerUManifest) -> Dict[str, str]:
        base = os.environ.copy()
        proxies = getproxies()
        for scheme in ("http", "https"):
            upper = f"{scheme.upper()}_PROXY"
            if upper not in base and f"{scheme}_proxy" not in base:
                proxy = str(proxies.get(scheme) or "").strip()
                if proxy:
                    base[upper] = proxy
        env = uv_base_env(
            staging, self.component_root, base=base,
            extra={
                **self._config_environment(staging, manifest.config_style),
                "HF_HOME": str(staging / "models/huggingface"),
                "MODELSCOPE_CACHE": str(staging / "models/modelscope"),
            },
        )
        env.pop("MINERU_MODEL_SOURCE", None)
        return env

    def _runtime_environment(self, final: Path, config_style: str) -> Dict[str, str]:
        return {
            **os.environ,
            **self._config_environment(final, config_style),
            "MINERU_MODEL_SOURCE": "local",
            "HF_HOME": str(final / "models/huggingface"),
            "MODELSCOPE_CACHE": str(final / "models/modelscope"),
            "MINERU_API_MAX_CONCURRENT_REQUESTS": "1",
        }

    def _profile_summary(self, profile_id: str, state: ManagedSlotState) -> Dict[str, object]:
        profile, receipt = self.manifest.profiles[profile_id], self._receipt(profile_id)
        return self._slot_summary(
            profile_id, state,
            {
                "profile": profile_id, "display_name": profile.display_name,
                "backend": profile.backend, "version": self.manifest.version,
                "supported": profile_id in self.manifest.supported_profiles,
                "installed": self._installed(profile_id),
                "installed_version": str(receipt.get("version") or ""),
                "update_available": self._update_available(profile_id),
                "minimum_vram_gb": profile.minimum_vram_gb,
                "minimum_memory_gb": profile.minimum_memory_gb,
                "minimum_disk_gb": profile.minimum_disk_gb,
            },
            include_estimate=True,
        )

    def _installed(self, profile_id: str) -> bool:
        if profile_id not in self.manifest.profiles or self.manifest.platform is None:
            return False
        final = self.component_root / profile_id
        return (
            self._receipt(profile_id).get("profile") == profile_id
            and (final / self.manifest.platform.venv_python).is_file()
            and self._venv_executable(final, "mineru-api").is_file()
            and (self._installed_config_style(profile_id) == "mineru_home" or (final / "mineru.json").is_file())
        )

    def _update_available(self, profile_id: str) -> bool:
        return self._installed(profile_id) and self._receipt(profile_id).get("version") != self.manifest.version

    @staticmethod
    def _model_payload_size(root: Path) -> int:
        if not root.exists():
            return 0
        total = 0
        for path in root.rglob("*"):
            if path.is_symlink() or not path.is_file():
                continue
            parts = path.relative_to(root).parts
            if "logs" in parts or ".locks" in parts:
                continue
            try:
                total += path.stat().st_size
            except FileNotFoundError:
                continue
        return total

    def _venv_executable(self, root: Path, name: str) -> Path:
        if self.manifest.platform is None:
            raise ManagedMinerUError("当前平台没有 MinerU 运行时定义。")
        suffix = ".exe" if self.platform_key.startswith("win32-") else ""
        return (root / self.manifest.platform.venv_python).parent / f"{name}{suffix}"

    @staticmethod
    def _available_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            return int(listener.getsockname()[1])

    @staticmethod
    def _rewrite_config_paths(path: Path, source: Path, destination: Path) -> None:
        src, dst = str(source), str(destination)

        def rewrite(item):
            if isinstance(item, str):
                return item.replace(src, dst)
            if isinstance(item, list):
                return [rewrite(child) for child in item]
            if isinstance(item, dict):
                return {k: rewrite(v) for k, v in item.items()}
            return item

        atomic_write_json(path, rewrite(json.loads(path.read_text(encoding="utf-8"))))
