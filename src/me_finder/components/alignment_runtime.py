"""Install and manage the isolated alignment compute runtime component."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import uuid
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from importlib.util import find_spec
from pathlib import Path, PurePosixPath
from typing import Callable, Dict, Mapping, Optional, Sequence
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

from ..alignment.compute import ALIGNMENT_COMPUTE_PROTOCOL
from ..alignment.runtime_lock import (
    COMPUTE_LOCK, MAINTENANCE_MARKER, ComputeUnavailable as ComputeUnavailable,
    RuntimeFileLock, compute_admission as compute_admission,
)
from ..import_resume import atomic_write_json
from ..runtime_location import component_runtime_root
from .install import check_cancelled, resolve_manifest_path, stop_process, wait_unless_cancelled
from .local_ocr_installer import (
    LOCAL_OCR_MANIFEST_FILE, PlatformManifest, current_platform_key,
    load_local_ocr_installer_manifest,
)
from .runner import (
    atomic_swap_dir, check_action_preconditions, ensure_uv_binary, load_json_object,
    popen_creationflags, prepare_staging, read_json_mapping, retry_transient_fs,
    run_logged_command, run_operation_worker, stream_url, uv_base_env, uv_pip_install_command,
    uv_venv_command, verify_uv_archive,
)
from .transfer_rate import TransferRate

COMPONENT_ID = "text-alignment-runtime"
ALIGNMENT_RUNTIME_RECEIPT_SCHEMA = 1

_RUNTIME_DIR = "runtime"
_MODELS_DIR = "models"
_MAINTENANCE_WAIT_TIMEOUT = 30 * 60
_REMOVE_TREE_ATTEMPTS = 10
_REMOVE_TREE_INITIAL_DELAY_SECONDS = 0.1
_REMOVE_TREE_MAX_DELAY_SECONDS = 1.0
_TRANSIENT_REMOVE_WINERRORS = frozenset({5, 32, 33, 145})

_INSTALLER_USER_AGENT = "MEFinder-alignment-runtime-installer"
_DOWNLOAD_READ_TIMEOUT = 120
_DOWNLOAD_MAX_ATTEMPTS = 4
_DOWNLOAD_BACKOFF_SECONDS = (2.0, 5.0, 15.0)
_DOWNLOAD_CHUNK = 1024 * 1024

_TUNA_PYPI_INDEX = "https://pypi.tuna.tsinghua.edu.cn/simple"
_TUNA_GITHUB_RELEASE = "https://mirrors.tuna.tsinghua.edu.cn/github-release"
_TUNA_PYTHON_INSTALL_MIRROR = _TUNA_GITHUB_RELEASE + "/astral-sh/python-build-standalone"
_UV_OFFICIAL_HOSTS = ("releases.astral.sh", "github.com")
_REQUIRED_STACK = ("numpy", "fastembed", "onnxruntime")
_FALLBACK_VENV_PYTHONS = (Path("venv/bin/python"), Path("venv/Scripts/python.exe"))


def _mirrors_enabled() -> bool:
    return os.environ.get("MEFINDER_ALIGNMENT_MIRROR", "").strip().lower() not in {
        "off", "0", "false", "no",
    }


def _uv_mirror_url(official_url: str, uv_version: str) -> Optional[str]:
    try:
        parsed = urlsplit(official_url)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or parsed.hostname not in _UV_OFFICIAL_HOSTS:
        return None
    asset = PurePosixPath(parsed.path).name
    return f"{_TUNA_GITHUB_RELEASE}/astral-sh/uv/{uv_version}/{asset}" if asset else None


def _builtin_stack_present() -> bool:
    try:
        return all(find_spec(name) is not None for name in _REQUIRED_STACK)
    except (ImportError, ValueError):
        return False


def _receipt_is_valid(receipt: Mapping[str, object], *, check_protocol: bool = False) -> bool:
    return (
        receipt.get("schema_version") == ALIGNMENT_RUNTIME_RECEIPT_SCHEMA
        and bool(receipt.get("identity"))
        and (not check_protocol or receipt.get("protocol") == ALIGNMENT_COMPUTE_PROTOCOL)
    )


def _alignment_component_root(runtime_root: Path) -> Path:
    return component_runtime_root(Path(runtime_root)) / "components" / "text-alignment"


def _prepend_pythonpath(source_root: Path) -> Dict[str, str]:
    env = os.environ.copy()
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = os.pathsep.join(part for part in (str(source_root), existing) if part)
    return env


def _read_ndjson(path: Path, *, ignore_errors: bool = False) -> list[dict]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        if ignore_errors:
            return []
        raise
    items: list[dict] = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        try:
            items.append(json.loads(line))
        except json.JSONDecodeError:
            if not ignore_errors:
                raise
    return items


class ManagedAlignmentRuntimeError(RuntimeError):
    pass


class _Cancelled(ManagedAlignmentRuntimeError):
    pass


_RUNTIME_ERRORS = (
    ManagedAlignmentRuntimeError, OSError, ValueError, json.JSONDecodeError,
    subprocess.SubprocessError, tarfile.TarError, zipfile.BadZipFile, URLError,
)


@dataclass(frozen=True)
class AlignmentRuntimeManifest:
    runtime_version: str
    python: str
    packages: tuple[str, ...]
    platform: Optional[PlatformManifest]
    configured: bool = True

    def identity(self) -> str:
        """Stable SHA-256 fingerprint of this manifest's pinned stack and protocol."""

        payload = json.dumps(
            {
                "runtime_version": self.runtime_version,
                "python": self.python,
                "packages": sorted(self.packages),
                "protocol": ALIGNMENT_COMPUTE_PROTOCOL,
            },
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass
class _RuntimeState:
    state: str = "not_installed"
    operation: Optional[str] = None
    progress: Optional[float] = None
    downloaded_bytes: int = 0
    total_bytes: int = 0
    message: str = ""
    error: str = ""
    uninstall_deferred: bool = False
    step: int = 0
    step_total: int = 0
    started_at: Optional[float] = None
    rate: TransferRate = field(default_factory=TransferRate)
    cancel_event: threading.Event = field(default_factory=threading.Event)
    process: Optional[subprocess.Popen] = None
    thread: Optional[threading.Thread] = None


def load_alignment_runtime_manifest(
    path: Path, *, platform_key: Optional[str] = None
) -> AlignmentRuntimeManifest:
    """Read the ``alignment`` runtime block and shared platform matrix from ``path``."""

    payload = load_json_object(
        path, error=ManagedAlignmentRuntimeError, message="对齐计算组件清单无法读取。"
    )
    raw = payload.get("alignment") if isinstance(payload, Mapping) else None
    selected_key = platform_key or current_platform_key()
    if not isinstance(raw, Mapping):
        try:
            _, selected_platform = load_local_ocr_installer_manifest(
                Path(path), platform_key=selected_key
            )
        except Exception:  # noqa: BLE001 - platform info is optional here
            selected_platform = None
        return AlignmentRuntimeManifest("", "", (), selected_platform, configured=False)
    packages = raw.get("packages")
    if not isinstance(packages, list) or not all(
        isinstance(item, str) and "==" in item for item in packages
    ):
        raise ManagedAlignmentRuntimeError("对齐计算运行时依赖必须固定版本。")
    if not set(_REQUIRED_STACK).issubset({name.split("==", 1)[0].lower() for name in packages}):
        raise ManagedAlignmentRuntimeError(
            "对齐计算运行时依赖必须包含 numpy、onnxruntime、fastembed。"
        )
    _, selected_platform = load_local_ocr_installer_manifest(Path(path), platform_key=selected_key)
    onnx_pin = raw.get("onnxruntime_by_platform", {}).get(selected_key)
    if onnx_pin is not None:
        packages = [onnx_pin if pin.startswith("onnxruntime==") else pin for pin in packages]
    return AlignmentRuntimeManifest(
        runtime_version=str(raw.get("version") or ""),
        python=str(raw.get("python") or ""),
        packages=tuple(packages),
        platform=selected_platform,
    )


class _CrossProcessOperationLock(RuntimeFileLock):
    """Exclusive installation lock shared across application instances."""

    def acquire(self) -> None:
        try:
            acquired = self.try_acquire()
        except OSError as exc:
            raise ManagedAlignmentRuntimeError(f"无法锁定对齐组件目录：{exc}") from exc
        if not acquired:
            raise ManagedAlignmentRuntimeError(
                "另一个进程正在安装或卸载对齐计算组件，请稍后重试。"
            )

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *_exc):
        self.release()


class ManagedAlignmentRuntime:
    """Manage the isolated alignment compute runtime lifecycle."""

    component_id = COMPONENT_ID
    _INSTALL_STEPS = 4

    def __init__(
        self, runtime_root: Path, *,
        manifest_path: Path | Callable[[], Path] = LOCAL_OCR_MANIFEST_FILE,
        platform_key: Optional[str] = None,
        opener: Callable = urlopen,
        process_launcher: Callable = subprocess.Popen,
        catalog_summary: Optional[Callable[[], Dict[str, object]]] = None,
        models_component: Optional[object] = None,
        is_compute_active: Optional[Callable[[], bool]] = None,
        worker_context: Optional[Callable[[], tuple[str, Path]]] = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.runtime_root = Path(runtime_root)
        self._clock = clock
        self.component_root = _alignment_component_root(self.runtime_root)
        self.runtime_dir = self.component_root / _RUNTIME_DIR
        self.models_dir = self.component_root / _MODELS_DIR
        self._manifest_path = manifest_path
        self.platform_key = platform_key or current_platform_key()
        self.opener = opener
        self.process_launcher = process_launcher
        self._catalog_summary = catalog_summary
        self._models_component = models_component
        self._is_compute_active = is_compute_active or (lambda: False)
        self._worker_context = worker_context or default_worker_context
        self.manifest = self._load_manifest_safely()
        self._lock = threading.RLock()
        self._operation_lock = threading.Lock()
        self._closing = False
        self._recover_interrupted_state()
        self._state = _RuntimeState(state="installed" if self._installed() else "not_installed")

    def _load_manifest_safely(self) -> AlignmentRuntimeManifest:
        try:
            return load_alignment_runtime_manifest(
                resolve_manifest_path(self._manifest_path), platform_key=self.platform_key
            )
        except (ManagedAlignmentRuntimeError, OSError, ValueError):
            return AlignmentRuntimeManifest("", "", (), None, configured=False)

    def refresh_manifest(self) -> None:
        manifest = self._load_manifest_safely()
        with self._lock:
            if not self._state.operation:
                self.manifest = manifest

    def _receipt(self) -> Mapping[str, object]:
        return read_json_mapping(self.runtime_dir / "installed.json")

    def _venv_python(self, root: Path) -> Optional[Path]:
        return None if self.manifest.platform is None else root / self.manifest.platform.venv_python

    def _installed(self) -> bool:
        python = self._venv_python(self.runtime_dir)
        return _receipt_is_valid(self._receipt()) and python is not None and python.exists()

    def _update_available(self) -> bool:
        return self._installed() and self._receipt().get("identity") != self.manifest.identity()

    def _is_valid_runtime(self, root: Path) -> bool:
        if not _receipt_is_valid(read_json_mapping(root / "installed.json")):
            return False
        python = self._venv_python(root)
        if python is not None and python.exists():
            return True
        return any((root / rel).exists() for rel in _FALLBACK_VENV_PYTHONS)

    def _recover_interrupted_state(self) -> None:
        root = self.component_root
        if not root.is_dir():
            return
        lock = _CrossProcessOperationLock(root / ".operation.lock")
        try:
            lock.acquire()
        except ManagedAlignmentRuntimeError:
            return
        try:
            (root / MAINTENANCE_MARKER).unlink(missing_ok=True)
            for stale in (*root.glob(".staging-*"), *root.glob(".uv-*")):
                self._remove_tree(stale)
            if not self._is_valid_runtime(self.runtime_dir):
                for candidate in sorted(root.glob(".previous-*")):
                    if self._is_valid_runtime(candidate):
                        self._remove_tree(self.runtime_dir)
                        candidate.replace(self.runtime_dir)
                        break
            for candidate in root.glob(".previous-*"):
                self._remove_tree(candidate)
        finally:
            lock.release()

    def installed_venv_python(self) -> Optional[Path]:
        """Return the interpreter path of a validly installed runtime, else ``None``."""

        return self._venv_python(self.runtime_dir) if self._installed() else None

    def compute_status(self) -> Dict[str, object]:
        """Report whether alignment compute is available and via which provider."""

        try:
            launch = resolve_installed_runtime_launch(
                self.runtime_root, platform_key=self.platform_key,
                manifest_path=self._manifest_path, worker_context=self._worker_context,
            )
        except Exception:  # noqa: BLE001 - status must never raise
            launch = None
        if launch is not None:
            return {"available": True, "provider": "independent", "detail": ""}
        incompatible = self._installed()
        if _builtin_stack_present():
            detail = "已安装的独立运行时不兼容，当前使用随应用提供的运行时" if incompatible else ""
            return {"available": True, "provider": "builtin", "detail": detail}
        detail = "已安装的独立运行时不兼容，请重新安装" if incompatible else ""
        return {"available": False, "provider": "none", "detail": detail}

    def summary(self) -> Dict[str, object]:
        with self._lock:
            state, receipt, now = self._state, self._receipt(), self._clock()
            speed = eta = None
            if state.total_bytes and state.downloaded_bytes < state.total_bytes:
                state.rate.observe(now, state.downloaded_bytes)
                speed = state.rate.bytes_per_second()
                eta = state.rate.eta_seconds(state.total_bytes)
            result: Dict[str, object] = {
                "component_id": self.component_id,
                "supported": self.manifest.configured and self.manifest.platform is not None,
                "platform": self.platform_key,
                "version": self.manifest.runtime_version,
                "installed": self._installed(),
                "installed_version": str(receipt.get("runtime_version") or ""),
                "update_available": self._update_available(),
                "has_models": self.models_dir.is_dir() and any(self.models_dir.iterdir()),
                "compute": self.compute_status(),
                "runtime_dir": str(self.runtime_dir),
                "state": state.state,
                "operation": state.operation,
                "progress": state.progress,
                "downloaded_bytes": state.downloaded_bytes,
                "total_bytes": state.total_bytes,
                "download_speed_bps": None if speed is None else int(speed),
                "eta_seconds": eta,
                "step": state.step,
                "step_total": state.step_total,
                "elapsed_seconds": None if state.started_at is None else int(now - state.started_at),
                "uninstall_deferred": state.uninstall_deferred,
                "message": state.message,
                "error": state.error,
            }
        if self._catalog_summary is not None:
            result["catalog"] = self._catalog_summary()
        return result

    def diagnostics(self) -> Dict[str, object]:
        with self._lock:
            return {
                "component_id": self.component_id,
                "supported": self.manifest.configured and self.manifest.platform is not None,
                "platform": self.platform_key,
                "installed": self._installed(),
                "update_available": self._update_available(),
                "operation": self._state.operation,
            }

    def perform(self, payload: Mapping[str, object]) -> Dict[str, object]:
        action = str(payload.get("action") or "").strip().lower()
        if action == "cancel":
            self._cancel()
            return self.summary()
        if action not in {"install", "update", "uninstall", "validate"}:
            raise ManagedAlignmentRuntimeError("不支持的对齐计算组件操作。")
        self._start_operation(action)
        return self.summary()

    def _start_operation(self, action: str) -> None:
        if self._closing:
            raise ManagedAlignmentRuntimeError("应用正在关闭。")
        check_action_preconditions(
            action, self._installed(), self._update_available(),
            need_installed={"uninstall", "validate"}, error=ManagedAlignmentRuntimeError,
            installed_msg="对齐计算组件已安装。",
            no_update_msg="对齐计算组件没有可安装的更新。",
            not_installed_msg="对齐计算组件尚未安装。",
        )
        if action in {"install", "update"} and not self.manifest.configured:
            raise ManagedAlignmentRuntimeError("当前组件清单未定义对齐计算运行时，请更新应用后再安装。")
        if action in {"install", "update"} and self.manifest.platform is None:
            raise ManagedAlignmentRuntimeError("当前平台不在对齐计算安装矩阵中。")
        if not self._operation_lock.acquire(blocking=False):
            raise ManagedAlignmentRuntimeError("对齐计算组件正在操作中。")
        initial = {
            "install": "provisioning", "update": "provisioning",
            "uninstall": "cleaning", "validate": "validating",
        }[action]
        with self._lock:
            if self._closing:
                self._operation_lock.release()
                raise ManagedAlignmentRuntimeError("应用正在关闭。")
            self._state.__dict__.update(vars(_RuntimeState(
                state=initial, operation=action,
                step_total=1 if action == "validate" else 0, started_at=self._clock(),
            )))
            thread = threading.Thread(
                target=self._operation_worker, args=(action,),
                name=f"managed-alignment-runtime-{action}", daemon=True,
            )
            self._state.thread = thread
            thread.start()

    def _operation_worker(self, action: str) -> None:
        fallback = lambda: "installed" if self._installed() else "not_installed"
        cross_lock = _CrossProcessOperationLock(self.component_root / ".operation.lock")
        try:
            cross_lock.acquire()
        except ManagedAlignmentRuntimeError as exc:
            self._set_state(fallback(), operation=None, message="操作失败", error=str(exc))
            self._operation_lock.release()
            return

        def body() -> None:
            if action == "install":
                self._install()
                final_state, message = "installed", "对齐计算组件安装完成"
            elif action == "update":
                with self._maintenance("upgrade_pending", "任务结束后升级", deferred=False):
                    self._install()
                final_state, message = "installed", "对齐计算组件升级完成"
            elif action == "validate":
                self._set_step(1)
                self._validate(self.runtime_dir)
                final_state, message = "installed", "对齐计算组件验证通过"
            else:
                with self._maintenance("uninstall_pending", "任务结束后卸载", deferred=True):
                    self._perform_uninstall()
                final_state, message = "not_installed", "对齐计算组件已卸载"
            self._set_state(final_state, operation=None, message=message)

        run_operation_worker(
            self._state, self._lock, self._operation_lock, body,
            cancel_error=_Cancelled, catch_errors=_RUNTIME_ERRORS,
            on_cancel=lambda: self._set_state(fallback(), operation=None, message="操作已取消"),
            on_error=lambda exc: self._set_state(fallback(), operation=None, message="操作失败", error=str(exc)),
            clear_operation=False, extra_release=cross_lock.release,
        )

    def _install(self) -> None:
        platform_manifest = self.manifest.platform
        if platform_manifest is None:
            raise ManagedAlignmentRuntimeError("当前平台不在对齐计算安装矩阵中。")
        staging = prepare_staging(self.component_root, clean_stale=True, remove_fn=self._remove_tree)
        previous = self.component_root / f".previous-{uuid.uuid4().hex}"
        try:
            self._set_step(1, "正在准备安装工具")
            uv_path = self._ensure_uv(platform_manifest)
            with self._lock:
                self._state.total_bytes = self._state.downloaded_bytes = 0
                self._state.progress = None
            install_log, venv_dir = staging / "install.log", staging / "venv"
            self._set_step(2)
            self._set_state("provisioning", message="正在创建独立 Python 环境")
            self._run_uv_command(
                uv_venv_command(uv_path, self.manifest.python, venv_dir),
                staging=staging, cwd=staging, log_path=install_log, timeout=1800,
                cleanup=lambda: self._remove_tree(venv_dir),
            )
            python_path = staging / platform_manifest.venv_python
            self._set_step(3)
            self._set_state("provisioning", message=f"正在安装对齐计算依赖（{len(self.manifest.packages)} 个）")
            self._run_uv_command(
                uv_pip_install_command(uv_path, python_path, self.manifest.packages),
                staging=staging, cwd=staging, log_path=install_log, timeout=3600,
            )
            self._set_step(4)
            self._set_state("validating", message="正在验证独立运行时")
            self._validate(staging)
            self._raise_if_cancelled()
            atomic_write_json(staging / "installed.json", {
                "schema_version": ALIGNMENT_RUNTIME_RECEIPT_SCHEMA,
                "runtime_version": self.manifest.runtime_version,
                "python": self.manifest.python,
                "platform": self.platform_key,
                "protocol": ALIGNMENT_COMPUTE_PROTOCOL,
                "packages": list(self.manifest.packages),
                "identity": self.manifest.identity(),
                "installed_at": datetime.now(timezone.utc).isoformat(),
            })
            atomic_swap_dir(staging, self.runtime_dir, previous, remove_fn=self._remove_tree)
        finally:
            self._remove_tree(staging)

    def _validate(self, root: Path) -> None:
        python = self._venv_python(root)
        if python is None or not python.exists():
            raise ManagedAlignmentRuntimeError("独立运行时缺少 Python 解释器。")
        module, source_root = self._worker_context()
        control = root / "probe.ndjson"
        control.write_text("", encoding="utf-8")
        try:
            self._run_command(
                [str(python), "-m", module, "--verify", str(control)],
                cwd=source_root, environment=_prepend_pythonpath(source_root),
                log_path=root / "validation.log", timeout=300,
            )
        except _Cancelled:
            raise
        except ManagedAlignmentRuntimeError as exc:
            detail = next(
                (str(m.get("message") or "") for m in reversed(_read_ndjson(control, ignore_errors=True))
                 if m.get("type") == "error"),
                "",
            )
            raise ManagedAlignmentRuntimeError(detail or str(exc)) from exc
        messages = _read_ndjson(control)
        hello = next((m for m in messages if m.get("type") == "hello"), None)
        if hello is None:
            error = next((m for m in messages if m.get("type") == "error"), None)
            detail = str(error.get("message")) if error else "未返回能力应答"
            raise ManagedAlignmentRuntimeError(f"独立运行时验证失败：{detail}")
        if hello.get("protocol") != ALIGNMENT_COMPUTE_PROTOCOL:
            raise ManagedAlignmentRuntimeError("独立运行时协议版本不兼容。")
        capabilities = dict(hello.get("capabilities") or {})
        missing = [name for name in _REQUIRED_STACK if not capabilities.get(name)]
        if missing:
            raise ManagedAlignmentRuntimeError("独立运行时缺少计算依赖：" + "、".join(missing))

    @contextmanager
    def _maintenance(self, state_name: str, message: str, *, deferred: bool):
        self.component_root.mkdir(parents=True, exist_ok=True)
        marker = self.component_root / MAINTENANCE_MARKER
        marker.write_text(f"pid={os.getpid()}", encoding="utf-8")
        with self._lock:
            self._state.state = state_name
            self._state.message = message
            if deferred:
                self._state.uninstall_deferred = True
        lease = RuntimeFileLock(self.component_root / COMPUTE_LOCK)
        deadline = time.monotonic() + _MAINTENANCE_WAIT_TIMEOUT
        try:
            while True:
                self._raise_if_cancelled()
                if lease.try_acquire():
                    break
                if time.monotonic() >= deadline:
                    raise ManagedAlignmentRuntimeError("等待当前对齐任务结束超时。")
                wait_unless_cancelled(self._state, 0.1, _Cancelled)
            self._set_state("cleaning" if deferred else "provisioning")
            yield
        finally:
            lease.release()
            marker.unlink(missing_ok=True)
            with self._lock:
                self._state.uninstall_deferred = False

    def _perform_uninstall(self) -> None:
        for path in (self.runtime_dir, self.component_root / "_tools", self.component_root / "_python"):
            self._remove_tree(path, strict=True)
        component = self._models_component
        if component is not None and hasattr(component, "delete_all_models"):
            component.delete_all_models()
        self._remove_tree(self.models_dir, strict=True)

    def _ensure_uv(self, platform_manifest: PlatformManifest) -> Path:
        uv = platform_manifest.uv
        path, _ = ensure_uv_binary(
            self.component_root, platform_manifest,
            download=lambda archive: self._download_file(
                self._uv_download_candidates(platform_manifest), archive, uv.size, uv.sha256
            ),
            remove_tree=self._remove_tree, error=ManagedAlignmentRuntimeError,
        )
        return path

    def _uv_download_candidates(self, platform_manifest: PlatformManifest) -> list[str]:
        official = platform_manifest.uv.url
        mirror = _uv_mirror_url(official, platform_manifest.uv.version) if _mirrors_enabled() else None
        return [mirror, official] if mirror else [official]

    def _download_file(
        self, urls: Sequence[str], target: Path, expected_size: int, expected_sha256: str
    ) -> None:
        errors: list[str] = []
        with self._lock:
            self._state.total_bytes = expected_size
            self._state.downloaded_bytes = 0
            self._state.progress = None
            self._state.rate.reset()
        for url in urls:
            try:
                self._download_one(url, target, expected_size, expected_sha256)
                return
            except _Cancelled:
                raise
            except ManagedAlignmentRuntimeError as exc:
                errors.append(f"{url} → {exc}")
                try:
                    target.unlink()
                except OSError:
                    pass
        detail = "；".join(errors[-3:]) or "无可用下载源"
        raise ManagedAlignmentRuntimeError(f"uv 下载失败（已尝试镜像与官方源）：{detail}")

    def _download_one(
        self, url: str, target: Path, expected_size: int, expected_sha256: str
    ) -> None:
        last_error: Optional[BaseException] = None
        for attempt in range(_DOWNLOAD_MAX_ATTEMPTS):
            self._raise_if_cancelled()
            if attempt:
                self._backoff_sleep(attempt)
            try:
                resume_from = target.stat().st_size if target.exists() else 0
                if expected_size and resume_from >= expected_size:
                    resume_from = 0
                stream_url(
                    url, target, opener=self.opener, user_agent=_INSTALLER_USER_AGENT,
                    timeout=_DOWNLOAD_READ_TIMEOUT, resume_from=resume_from,
                    raise_if_cancelled=self._raise_if_cancelled,
                    on_start=lambda pos: self._record_download(pos, expected_size),
                    on_progress=lambda count: self._record_download(count, expected_size),
                    error=ManagedAlignmentRuntimeError, chunk_bytes=_DOWNLOAD_CHUNK,
                )
            except _Cancelled:
                raise
            except (URLError, TimeoutError, OSError) as exc:
                last_error = exc
                continue
            verify_uv_archive(target, expected_size, expected_sha256, ManagedAlignmentRuntimeError)
            return
        raise ManagedAlignmentRuntimeError(
            f"下载多次失败：{last_error}" if last_error is not None else "下载失败。"
        )

    def _record_download(self, downloaded: int, expected_size: int) -> None:
        with self._lock:
            self._state.downloaded_bytes = downloaded
            if expected_size:
                self._state.progress = min(downloaded / expected_size, 0.99)

    def _backoff_sleep(self, attempt: int) -> None:
        index = min(attempt - 1, len(_DOWNLOAD_BACKOFF_SECONDS) - 1)
        wait_unless_cancelled(self._state, _DOWNLOAD_BACKOFF_SECONDS[index], _Cancelled)

    def _install_environment(self, staging: Path, *, use_mirror: bool) -> Dict[str, str]:
        env = uv_base_env(staging, self.component_root)
        if use_mirror:
            env.setdefault("UV_PYTHON_INSTALL_MIRROR", _TUNA_PYTHON_INSTALL_MIRROR)
            env.setdefault("UV_DEFAULT_INDEX", _TUNA_PYPI_INDEX)
        return env

    def _run_uv_command(
        self, command: Sequence[str], *, staging: Path, cwd: Path, log_path: Path,
        timeout: int, cleanup: Optional[Callable[[], None]] = None,
    ) -> None:
        last_error: Optional[ManagedAlignmentRuntimeError] = None
        for index, use_mirror in enumerate((True, False) if _mirrors_enabled() else (False,)):
            self._raise_if_cancelled()
            if index and cleanup is not None:
                cleanup()
            try:
                self._run_command(
                    list(command), cwd=cwd,
                    environment=self._install_environment(staging, use_mirror=use_mirror),
                    log_path=log_path, timeout=timeout,
                )
                return
            except _Cancelled:
                raise
            except ManagedAlignmentRuntimeError as exc:
                last_error = exc
        raise last_error or ManagedAlignmentRuntimeError("uv 步骤失败。")

    def _run_command(
        self, command: Sequence[str], *, cwd: Path, environment: Mapping[str, str],
        log_path: Path, timeout: int,
    ) -> None:
        run_logged_command(
            self.process_launcher, command, cwd=cwd, environment=environment,
            log_path=log_path, timeout=timeout, state=self._state, lock=self._lock,
            cancel_error=_Cancelled, error=ManagedAlignmentRuntimeError,
            timeout_message="对齐计算安装子进程超时。", exit_prefix="对齐计算安装子进程退出",
        )

    def _cancel(self) -> None:
        with self._lock:
            if self._state.operation is None:
                return
            self._state.cancel_event.set()
            process = self._state.process
        if process is not None:
            stop_process(process)

    def _raise_if_cancelled(self) -> None:
        check_cancelled(self._state, _Cancelled)

    def _set_step(self, step: int, message: str = "") -> None:
        with self._lock:
            if self._state.step_total != 1:
                self._state.step_total = self._INSTALL_STEPS
            self._state.step = step
            if message:
                self._state.message = message

    def _set_state(
        self, new_state: str, *, operation: object = "keep", message: str = "", error: str = ""
    ) -> None:
        with self._lock:
            state = self._state
            state.state = new_state
            if operation != "keep":
                state.operation = operation  # type: ignore[assignment]
            if operation is None:
                state.step = state.step_total = 0
                state.started_at = None
            if message:
                state.message = message
            state.error = error

    def begin_shutdown(self) -> None:
        with self._lock:
            self._closing = True
            self._state.cancel_event.set()

    def close(self, timeout: float | None = 30) -> bool:
        """Cancel any in-flight operation and wait for its worker thread to exit."""

        self.begin_shutdown()
        with self._lock:
            thread = self._state.thread
            process = self._state.process if self._state.operation is not None else None
        if process is not None:
            stop_process(process)
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=timeout)
        return thread is None or not thread.is_alive()

    @staticmethod
    def _remove_tree(path: Path, *, strict: bool = False) -> None:
        if strict:
            def _delete() -> None:
                if path.is_dir():
                    shutil.rmtree(path)
                elif path.exists():
                    path.unlink()

            retry_transient_fs(
                _delete,
                is_transient=lambda exc: getattr(exc, "winerror", None) in _TRANSIENT_REMOVE_WINERRORS,
                attempts=_REMOVE_TREE_ATTEMPTS,
                initial_delay=_REMOVE_TREE_INITIAL_DELAY_SECONDS,
                max_delay=_REMOVE_TREE_MAX_DELAY_SECONDS,
            )
            return
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        elif path.exists():
            try:
                path.unlink()
            except OSError:
                pass


@dataclass(frozen=True)
class RuntimeLaunch:
    command: tuple[str, ...]
    env: Dict[str, str]
    cwd: str


def resolve_installed_runtime_launch(
    runtime_root: Path, *, platform_key: Optional[str] = None,
    manifest_path: Path | Callable[[], Path] = LOCAL_OCR_MANIFEST_FILE,
    worker_context: Optional[Callable[[], tuple[str, Path]]] = None,
) -> Optional[RuntimeLaunch]:
    """Return launch parameters for a validly installed independent runtime, else ``None``."""

    selected_key = platform_key or current_platform_key()
    try:
        _, platform_manifest = load_local_ocr_installer_manifest(
            resolve_manifest_path(manifest_path), platform_key=selected_key
        )
    except Exception:  # noqa: BLE001 - a bad manifest must not break launching
        return None
    if platform_manifest is None:
        return None
    runtime_dir = _alignment_component_root(runtime_root) / _RUNTIME_DIR
    if not _receipt_is_valid(read_json_mapping(runtime_dir / "installed.json"), check_protocol=True):
        return None
    python = runtime_dir / platform_manifest.venv_python
    if not python.exists():
        return None
    module, source_root = (worker_context or default_worker_context)()
    return RuntimeLaunch((str(python), "-m", module), _prepend_pythonpath(source_root), str(source_root))


def make_model_downloader(
    runtime_root: Path, *, platform_key: Optional[str] = None,
    manifest_path: Path | Callable[[], Path] = LOCAL_OCR_MANIFEST_FILE,
    worker_context: Optional[Callable[[], tuple[str, Path]]] = None,
    process_launcher: Callable = subprocess.Popen,
    cancel_check: Callable[[], bool] = lambda: False,
) -> Callable[[str, Path], None]:
    """Return a model downloader targeting the independent runtime when installed."""

    def _download(model_id: str, cache_dir: Path) -> None:
        if cancel_check():
            raise _Cancelled("模型下载已取消。")
        launch = resolve_installed_runtime_launch(
            runtime_root, platform_key=platform_key,
            manifest_path=manifest_path, worker_context=worker_context,
        )
        if launch is None:
            if not _builtin_stack_present():
                raise ManagedAlignmentRuntimeError("对齐计算运行时未安装：请先安装对齐计算组件后再下载模型。")
            from .embedding_models import download_embedding_model

            download_embedding_model(model_id, cache_dir)
            return
        work = Path(tempfile.mkdtemp(prefix="mefinder-model-download-"))
        control = work / "control.ndjson"
        control.write_text("", encoding="utf-8")
        process = None
        try:
            kwargs = {"creationflags": popen_creationflags(True)} if os.name == "nt" else {}
            process = process_launcher(
                [*launch.command, "--download-model", str(model_id), str(cache_dir), str(control)],
                cwd=launch.cwd, env=dict(launch.env),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                **kwargs,
            )
            while process.poll() is None:
                if cancel_check():
                    raise _Cancelled("模型下载已取消。")
                time.sleep(0.05)
            if cancel_check():
                raise _Cancelled("模型下载已取消。")
            messages = _read_ndjson(control)
            error = next((m for m in messages if m.get("type") == "error"), None)
            if error is not None:
                raise ManagedAlignmentRuntimeError(f"独立运行时下载模型失败：{error.get('message')}")
            if process.returncode or not any(m.get("type") == "result" for m in messages):
                raise ManagedAlignmentRuntimeError(f"独立运行时未完成模型下载(exit={process.returncode})。")
        finally:
            if process is not None:
                stop_process(process)
                process.wait()
            shutil.rmtree(work)

    return _download


def default_worker_context() -> tuple[str, Path]:
    """Return ``(module, source_root)`` for launching the compute worker externally."""

    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass is not None:
            return "me_finder.alignment.compute_worker", Path(meipass)
        from ..runtime_location import app_root

        return "me_finder.alignment.compute_worker", app_root()
    return "src.me_finder.alignment.compute_worker", Path(__file__).resolve().parents[3]
