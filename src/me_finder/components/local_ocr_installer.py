"""Manifest-driven installer for the two managed local OCR runtimes."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable, Dict, Mapping, Optional, Sequence
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from ..import_resume import ResumeManifestError, atomic_write_json
from ..parsers.local_ocr_runtime import local_ocr_engine_lock
from ..parsers.local_ocr_settings import (
    LocalOCRError, clear_managed_local_ocr_engine, configure_managed_local_ocr_engine,
)
from ..runtime_location import component_runtime_root
from .install import cancel_and_join_operations, copy_response_to_file, verify_download
from .runner import (
    ManagedSlotInstaller, ManagedSlotState, atomic_swap_dir, check_action_preconditions,
    ensure_uv_binary, load_json_object, prepare_staging, retry_transient_fs, run_logged_command,
    run_operation_worker, stream_url, uv_base_env, uv_pip_install_command, uv_tool_dir,
    uv_venv_command,
)

LOCAL_OCR_MANIFEST_FILE = Path(__file__).parent.parent / "local_ocr_manifest.json"
LOCAL_OCR_COMPONENT_DIR = "components/local-ocr"
ACTIVE_INSTALL_STATES = frozenset(
    {"downloading", "verifying", "extracting", "provisioning", "validating", "cleaning"}
)
_PUBLISH_REPLACE_ATTEMPTS = 10
_PUBLISH_REPLACE_INITIAL_DELAY_SECONDS = 0.1
_PUBLISH_REPLACE_MAX_DELAY_SECONDS = 1.0
_TRANSIENT_REPLACE_WINERRORS = frozenset({5, 32, 33})

_SBOM_SCRIPT = (
    "import importlib.metadata as m, json, sys; items=[]; "
    "[(items.append({'name': d.metadata.get('Name') or d.name, "
    "'version': d.version, 'license': d.metadata.get('License-Expression') "
    "or d.metadata.get('License') or 'NOASSERTION', "
    "'license_classifiers': [v for v in d.metadata.get_all('Classifier', []) "
    "if v.startswith('License ::')], "
    "'license_files': [str(f) for f in (d.files or []) if "
    "'.dist-info/licenses/' in str(f).lower() or "
    "str(f).lower().endswith(('.dist-info/license', '.dist-info/copying'))]})) "
    "for d in m.distributions()]; "
    "open(sys.argv[1], 'w', encoding='utf-8').write(json.dumps(items))"
)
_PNG_CONVERT_SCRIPT = (
    "from PIL import Image; import sys; "
    "Image.open(sys.argv[1]).convert('RGB').save(sys.argv[2], format='PNG')"
)


def _replace_with_retry(source: Path, target: Path, attempts: Optional[int] = None) -> None:
    """Rename ``source`` to ``target``, retrying short-lived Windows sharing locks."""

    retry_transient_fs(
        lambda: source.replace(target),
        is_transient=lambda exc: isinstance(exc, PermissionError)
        or getattr(exc, "winerror", None) in _TRANSIENT_REPLACE_WINERRORS,
        attempts=_PUBLISH_REPLACE_ATTEMPTS if attempts is None else attempts,
        initial_delay=_PUBLISH_REPLACE_INITIAL_DELAY_SECONDS,
        max_delay=_PUBLISH_REPLACE_MAX_DELAY_SECONDS,
    )


class LocalOCRInstallerError(RuntimeError):
    pass


class _InstallCancelled(LocalOCRInstallerError):
    pass


_INSTALL_ERRORS = (
    LocalOCRInstallerError, LocalOCRError, ResumeManifestError, OSError,
    tarfile.TarError, zipfile.BadZipFile, json.JSONDecodeError, KeyError,
    ValueError, subprocess.SubprocessError,
)


@dataclass(frozen=True)
class EngineManifest:
    provider_id: str
    display_name: str
    version: str
    tag: str
    tarball_url: str
    tarball_size: int
    tarball_sha256: str
    archive_root: str
    script_path: Path
    sample_path: Path
    cli_extra_args: tuple[str, ...]
    dependencies: tuple[str, ...]
    license: str
    license_path: Path
    attribution: str
    modification_notice: str


@dataclass(frozen=True)
class UVManifest:
    version: str
    url: str
    size: int
    sha256: str
    archive_type: str
    member: str


@dataclass(frozen=True)
class PlatformManifest:
    key: str
    python: str
    venv_python: Path
    onnxruntime: str
    uv: UVManifest
    notes: str


def current_platform_key() -> str:
    """Return the normalized ``<sys.platform>-<arch>`` key for the host machine."""

    machine = platform.machine().strip().lower()
    normalized = {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64"}.get(machine, machine)
    return f"{sys.platform}-{normalized}"


def load_local_ocr_installer_manifest(
    path: Path = LOCAL_OCR_MANIFEST_FILE, *, platform_key: Optional[str] = None
) -> tuple[Dict[str, EngineManifest], Optional[PlatformManifest]]:
    """Load the local OCR engine definitions and selected platform matrix entry."""

    raw = load_json_object(path, error=LocalOCRInstallerError, message="本地 OCR 安装清单无法读取。")
    if not isinstance(raw, Mapping) or raw.get("schema_version") != 1:
        raise LocalOCRInstallerError("本地 OCR 安装清单版本不受支持。")
    raw_engines, raw_platforms = raw.get("engines"), raw.get("platforms")
    if not isinstance(raw_engines, Mapping) or not isinstance(raw_platforms, Mapping):
        raise LocalOCRInstallerError("本地 OCR 安装清单结构无效。")
    engines: Dict[str, EngineManifest] = {}
    for provider_id, value in raw_engines.items():
        if not isinstance(provider_id, str) or not isinstance(value, Mapping):
            raise LocalOCRInstallerError("本地 OCR 组件清单无效。")
        try:
            engines[provider_id] = EngineManifest(
                provider_id=provider_id,
                display_name=str(value["display_name"]),
                version=str(value["version"]),
                tag=str(value["tag"]),
                tarball_url=str(value["tarball_url"]),
                tarball_size=int(value["tarball_size"]),
                tarball_sha256=str(value["tarball_sha256"]),
                archive_root=str(value["archive_root"]),
                script_path=Path(str(value["script_path"])),
                sample_path=Path(str(value["sample_path"])),
                cli_extra_args=tuple(str(item) for item in value["cli_extra_args"]),
                dependencies=tuple(str(item) for item in value["dependencies"]),
                license=str(value["license"]),
                license_path=Path(str(value["license_path"])),
                attribution=str(value["attribution"]),
                modification_notice=str(value["modification_notice"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise LocalOCRInstallerError(f"本地 OCR 组件清单无效：{provider_id}") from exc
    selected_key = platform_key or current_platform_key()
    raw_platform = raw_platforms.get(selected_key)
    if raw_platform is None:
        return engines, None
    if not isinstance(raw_platform, Mapping):
        raise LocalOCRInstallerError("本地 OCR 平台清单无效。")
    raw_uv = raw_platform.get("uv")
    if not isinstance(raw_uv, Mapping):
        raise LocalOCRInstallerError("本地 OCR uv 清单无效。")
    try:
        selected = PlatformManifest(
            key=selected_key,
            python=str(raw_platform["python"]),
            venv_python=Path(str(raw_platform["venv_python"])),
            onnxruntime=str(raw_platform["onnxruntime"]),
            uv=UVManifest(
                version=str(raw["uv_version"]), url=str(raw_uv["url"]),
                size=int(raw_uv["size"]), sha256=str(raw_uv["sha256"]),
                archive_type=str(raw_uv["archive_type"]), member=str(raw_uv["member"]),
            ),
            notes=str(raw_platform.get("notes") or ""),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise LocalOCRInstallerError("本地 OCR 平台清单无效。") from exc
    return engines, selected


class LocalOCRInstaller(ManagedSlotInstaller):
    component_id = "local-ocr"
    _error_type = LocalOCRInstallerError
    _cancel_error_type = _InstallCancelled
    _active_states = ACTIVE_INSTALL_STATES
    _cancel_error_message = "该组件当前没有可取消的操作。"
    _default_speed_window = 8
    _uv_rolling_window = False
    _keep_none_messages = True
    _clock = staticmethod(lambda: time.monotonic())

    def __init__(
        self, runtime_root: Path, config_path: Path, *,
        manifest_path: Path | Callable[[], Path] = LOCAL_OCR_MANIFEST_FILE,
        platform_key: Optional[str] = None,
        catalog_summary: Optional[Callable[[], Dict[str, object]]] = None,
        process_launcher: Callable = subprocess.Popen,
    ) -> None:
        self.runtime_root = component_runtime_root(runtime_root).resolve()
        self.config_path = Path(config_path).resolve()
        self.component_root = self.runtime_root / LOCAL_OCR_COMPONENT_DIR
        self._manifest_path = manifest_path
        self._catalog_summary = catalog_summary
        self.process_launcher = process_launcher
        self.engines, self.platform = load_local_ocr_installer_manifest(
            self._current_manifest_path(), platform_key=platform_key
        )
        self.platform_key = platform_key or current_platform_key()
        self._state_lock = self._lock = threading.Lock()
        self._operation_lock = threading.Lock()
        self._states = self._init_slot_states(self.engines, self._managed_install_is_valid)

    def summary(self) -> Dict[str, object]:
        with self._state_lock:
            engines = [self._engine_summary(pid, st) for pid, st in self._states.items()]
        result: Dict[str, object] = {
            "supported": self.platform is not None,
            "platform": self.platform_key,
            "platform_notes": self.platform.notes if self.platform else "",
            "uv_version": self.platform.uv.version if self.platform else None,
            "engines": engines,
        }
        if self._catalog_summary is not None:
            result["catalog"] = self._catalog_summary()
        return result

    def diagnostics(self) -> Dict[str, object]:
        return self._slot_diagnostics("engines", "managed")

    def refresh_manifest(self) -> None:
        engines, selected = load_local_ocr_installer_manifest(
            self._current_manifest_path(), platform_key=self.platform_key
        )
        with self._state_lock:
            if any(state.operation is not None for state in self._states.values()):
                return
            self.engines, self.platform = engines, selected
            self._rebuild_slot_states(engines, self._managed_install_is_valid)

    def perform(self, payload: Mapping[str, object]) -> Dict[str, object]:
        provider_id = str(payload.get("provider_id") or "").strip()
        action = str(payload.get("action") or "").strip().lower()
        if provider_id not in self.engines:
            raise LocalOCRInstallerError("未知的本地 OCR 组件。")
        if action == "cancel":
            self._cancel(provider_id)
            return self.summary()
        if action not in {"install", "update", "validate", "uninstall"}:
            raise LocalOCRInstallerError("不支持的本地 OCR 组件操作。")
        if self.platform is None:
            raise LocalOCRInstallerError(f"当前平台不在首发安装矩阵中：{self.platform_key}")
        self._start_operation(provider_id, action)
        return self.summary()

    def close(self, timeout: float | None = 30) -> bool:
        """Cancel installation and wait for worker file handles to close."""

        return cancel_and_join_operations(self._states.values(), self._state_lock, timeout)

    def _start_operation(self, provider_id: str, action: str) -> None:
        with self._state_lock:
            if self._states[provider_id].state in ACTIVE_INSTALL_STATES:
                raise LocalOCRInstallerError("该组件正在执行其他操作。")
            check_action_preconditions(
                action, self._managed_install_is_valid(provider_id),
                self._update_available(provider_id),
                need_installed={"validate", "uninstall"}, error=LocalOCRInstallerError,
                installed_msg="该组件已安装。",
                no_update_msg="该组件没有可安装的更新。",
                not_installed_msg="该组件尚未由 MEFinder 安装。",
            )
        if not self._operation_lock.acquire(blocking=False):
            raise LocalOCRInstallerError("另一个 OCR 组件正在操作，请稍后再试。")
        engine_lock = local_ocr_engine_lock(provider_id)
        if not engine_lock.acquire(blocking=False):
            self._operation_lock.release()
            raise LocalOCRInstallerError("该组件正在执行 OCR 任务，请等任务结束后再试。")
        initial = {
            "install": "downloading", "update": "downloading",
            "validate": "validating", "uninstall": "cleaning",
        }[action]
        with self._state_lock:
            state = self._reset_slot_state(provider_id, initial, action)
            thread = threading.Thread(
                target=self._operation_worker, args=(provider_id, action, engine_lock),
                name=f"local-ocr-{action}-{provider_id}", daemon=True,
            )
            state.thread = thread
        thread.start()

    def _operation_worker(
        self, provider_id: str, action: str, engine_lock: threading.Lock
    ) -> None:
        def body() -> None:
            if action in {"install", "update"}:
                self._install(provider_id)
                self._set_state(provider_id, "installed", progress=1.0, message="安装并验证完成")
            elif action == "validate":
                self._revalidate(provider_id)
                self._set_state(provider_id, "installed", progress=1.0, message="重新验证通过")
            else:
                self._uninstall(provider_id)
                self._set_state(provider_id, "not_installed", progress=None, message="已卸载")

        run_operation_worker(
            self._states[provider_id], self._state_lock, self._operation_lock, body,
            cancel_error=_InstallCancelled, catch_errors=_INSTALL_ERRORS,
            on_cancel=lambda: self._set_state(
                provider_id, "not_installed" if action == "install" else "installed",
                progress=None, message="操作已取消",
            ),
            on_error=lambda exc: self._set_state(
                provider_id,
                "installed" if self._managed_install_is_valid(provider_id) else "not_installed",
                progress=None, error=str(exc), message="操作失败",
            ),
            extra_release=engine_lock.release,
        )

    def _install(self, provider_id: str) -> None:
        assert self.platform is not None
        engine, platform_manifest = self.engines[provider_id], self.platform
        staging = prepare_staging(self.component_root, provider_id)
        final = self.component_root / provider_id
        uv_created = False
        try:
            archive = staging / "source.tar.gz"
            self._set_state(provider_id, "downloading", message="正在下载源码与模型", total_bytes=engine.tarball_size)
            self._download_file(provider_id, engine.tarball_url, archive, engine.tarball_size)
            self._set_state(provider_id, "verifying", progress=None, message="正在校验源码包")
            self._verify_file(archive, engine.tarball_size, engine.tarball_sha256)
            self._set_state(provider_id, "extracting", message="正在解压组件")
            source_dir = staging / "source"
            self._extract_engine_archive(provider_id, archive, source_dir, engine)
            archive.unlink()
            self._set_state(provider_id, "provisioning", message="正在准备 uv 与独立 Python")
            uv_path, uv_created = self._ensure_uv(provider_id)
            environment, install_log = uv_base_env(staging, self.component_root), staging / "install.log"
            for attempt in range(2):
                try:
                    self._run_command(
                        provider_id,
                        uv_venv_command(
                            uv_path, platform_manifest.python, staging / "venv",
                            extra_args=("--no-python-downloads",) if attempt else (),
                        ),
                        cwd=staging, environment=environment, log_path=install_log,
                        timeout=1800, track_uv_downloads=True,
                    )
                    break
                except LocalOCRInstallerError as exc:
                    if (
                        attempt or not platform_manifest.key.startswith("win32-")
                        or "Failed to create Python minor version link directory" not in str(exc)
                        or "(os error 448)" not in str(exc)
                    ):
                        raise
                    self._set_state(
                        provider_id, "provisioning",
                        message="Windows 阻止创建版本链接，正在复用已下载的 Python",
                    )
            python_path = staging / platform_manifest.venv_python
            dependencies = (*engine.dependencies, platform_manifest.onnxruntime)
            self._set_state(provider_id, "provisioning", message="正在安装已固定的 CPU 依赖")
            self._run_command(
                provider_id, uv_pip_install_command(uv_path, python_path, dependencies),
                cwd=staging, environment=environment, log_path=install_log,
                timeout=1800, track_uv_downloads=True,
            )
            self._write_sbom(provider_id, python_path, staging / "sbom.spdx.json")
            self._set_state(provider_id, "validating", message="正在启动 CLI 并识别自带样图")
            self._validate_runtime(
                provider_id, python_path=python_path, script_path=source_dir / engine.script_path,
                source_dir=source_dir, work_dir=staging / ".validation",
                log_path=staging / "validation.log",
            )
            shutil.rmtree(staging / ".validation")
            self._remove_tree(staging / ".uv-cache")
            self._write_install_receipt(staging, engine, dependencies)
            atomic_swap_dir(
                staging, final,
                self.component_root / f".previous-{provider_id}-{uuid.uuid4().hex}",
                replace_fn=_replace_with_retry, remove_fn=self._remove_tree,
                after_swap=lambda: configure_managed_local_ocr_engine(
                    self.config_path, provider_id,
                    python_path=final / platform_manifest.venv_python,
                    script_path=final / "source" / engine.script_path,
                ),
                rollback_on=(LocalOCRError, ResumeManifestError, OSError),
            )
        finally:
            self._remove_tree(staging)
            if not self._managed_install_is_valid(provider_id):
                if uv_created and self.platform is not None:
                    self._remove_tree(uv_tool_dir(self.component_root, self.platform))
                self._cleanup_shared_runtime_if_unused()

    def _revalidate(self, provider_id: str) -> None:
        assert self.platform is not None
        final = self.component_root / provider_id
        work_dir = self.component_root / f".validation-{provider_id}-{uuid.uuid4().hex}"
        try:
            self._validate_runtime(
                provider_id, python_path=final / self.platform.venv_python,
                script_path=final / "source" / self.engines[provider_id].script_path,
                source_dir=final / "source", work_dir=work_dir, log_path=work_dir / "validation.log",
            )
        finally:
            self._remove_tree(work_dir)

    def _uninstall(self, provider_id: str) -> None:
        assert self.platform is not None
        final = self.component_root / provider_id
        clear_managed_local_ocr_engine(
            self.config_path, provider_id,
            python_path=final / self.platform.venv_python,
            script_path=final / "source" / self.engines[provider_id].script_path,
        )
        shutil.rmtree(final)
        self._cleanup_shared_runtime_if_unused()

    def _download_file(self, provider_id: str, url: str, target: Path, expected_size: int) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        existing = target.stat().st_size if target.exists() else 0
        if existing > expected_size:
            target.unlink()
            existing = 0
        self._begin_download_progress(provider_id, existing, expected_size)
        for attempt in range(1, 5):
            existing = target.stat().st_size if target.exists() else 0
            if existing == expected_size:
                return
            self._raise_if_cancelled(provider_id)
            if existing > expected_size:
                target.unlink()
                existing = 0
                self._begin_download_progress(provider_id, 0, expected_size)
            try:
                downloaded = stream_url(
                    url, target, opener=urlopen, user_agent="MEFinder-local-ocr-installer",
                    timeout=30, resume_from=existing,
                    raise_if_cancelled=lambda: self._raise_if_cancelled(provider_id),
                    on_progress=lambda count: self._set_download_progress(provider_id, count, expected_size),
                    error=LocalOCRInstallerError, replay_on_200=True,
                )
                if downloaded == expected_size:
                    return
            except HTTPError as exc:
                if exc.code == 416 and existing == expected_size:
                    return
                if attempt >= 4:
                    raise LocalOCRInstallerError(f"下载失败（HTTP {exc.code}）。") from exc
            except (URLError, TimeoutError, ConnectionError) as exc:
                if attempt >= 4:
                    raise LocalOCRInstallerError(f"下载中断：{exc}") from exc
        raise LocalOCRInstallerError("下载中断，重试后仍未完成。")

    @staticmethod
    def _verify_file(path: Path, expected_size: int, expected_sha256: str) -> None:
        verify_download(
            path, expected_size=expected_size, expected_sha256=expected_sha256,
            error=LocalOCRInstallerError,
            size_message="下载文件大小与清单不一致。",
            digest_message="SHA-256 校验失败，已取消安装。",
        )

    def _extract_engine_archive(
        self, provider_id: str, archive_path: Path, destination: Path, engine: EngineManifest
    ) -> None:
        prefix = PurePosixPath(engine.archive_root).name
        destination.mkdir()
        cancel = lambda: self._raise_if_cancelled(provider_id)
        with tarfile.open(archive_path, "r:gz") as archive:
            for member in archive.getmembers():
                cancel()
                member_path = PurePosixPath(member.name)
                if (
                    member_path.is_absolute() or ".." in member_path.parts
                    or not member_path.parts or member_path.parts[0] != prefix
                ):
                    raise LocalOCRInstallerError("源码包包含不安全路径。")
                relative = Path(*member_path.parts[1:])
                if not relative.parts:
                    continue
                target = destination / relative
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                if not member.isfile():
                    raise LocalOCRInstallerError("源码包包含不支持的文件类型。")
                source = archive.extractfile(member)
                if source is None:
                    raise LocalOCRInstallerError("源码包文件无法读取。")
                target.parent.mkdir(parents=True, exist_ok=True)
                with source, target.open("wb") as output:
                    copy_response_to_file(
                        source, output, downloaded=0, raise_if_cancelled=cancel, on_progress=lambda _: None
                    )
        if not all((destination / rel).is_file() for rel in (engine.script_path, engine.sample_path, engine.license_path)):
            raise LocalOCRInstallerError("源码包缺少 CLI、样图或许可证。")

    def _ensure_uv(self, provider_id: str) -> tuple[Path, bool]:
        assert self.platform is not None
        uv = self.platform.uv

        def download(archive: Path) -> None:
            self._set_state(
                provider_id, "provisioning", message=f"正在下载 uv {uv.version}",
                total_bytes=uv.size, downloaded_bytes=0,
            )
            self._download_file(provider_id, uv.url, archive, uv.size)
            self._verify_file(archive, uv.size, uv.sha256)

        return ensure_uv_binary(
            self.component_root, self.platform, download=download,
            remove_tree=self._remove_tree, error=LocalOCRInstallerError,
            staging_prefix=".uv-staging-", archive_name="uv-archive", require_receipt=True,
            receipt={
                "version": uv.version, "url": uv.url, "size": uv.size,
                "sha256": uv.sha256, "license": "Apache-2.0 OR MIT",
            },
        )

    def _validate_runtime(
        self, provider_id: str, *, python_path: Path, script_path: Path,
        source_dir: Path, work_dir: Path, log_path: Path,
    ) -> None:
        engine = self.engines[provider_id]
        work_dir.mkdir(parents=True, exist_ok=True)
        self._run_command(
            provider_id, [str(python_path), str(script_path), "--help"],
            cwd=script_path.parent, environment=os.environ.copy(), log_path=log_path, timeout=60,
        )
        source_sample = source_dir / engine.sample_path
        validation_input = work_dir / "validation-input.png"
        if source_sample.suffix.lower() == ".png":
            shutil.copyfile(source_sample, validation_input)
        else:
            self._run_command(
                provider_id, [str(python_path), "-c", _PNG_CONVERT_SCRIPT, str(source_sample), str(validation_input)],
                cwd=work_dir, environment=os.environ.copy(), log_path=log_path, timeout=60,
            )
        output_dir = work_dir / "output"
        output_dir.mkdir()
        self._run_command(
            provider_id,
            [
                str(python_path), str(script_path), "--sourceimg", str(validation_input),
                "--output", str(output_dir), *engine.cli_extra_args,
            ],
            cwd=script_path.parent, environment=os.environ.copy(), log_path=log_path, timeout=900,
        )
        result = load_json_object(
            output_dir / "validation-input.json", error=LocalOCRInstallerError,
            message="样图识别未产生有效 JSON。", encoding="utf-8-sig",
        )
        if not isinstance(result, Mapping):
            raise LocalOCRInstallerError("样图识别 JSON 结构无效。")

    def _run_command(
        self, provider_id: str, command: Sequence[str], *, cwd: Path,
        environment: Mapping[str, str], log_path: Path, timeout: int,
        track_uv_downloads: bool = False,
    ) -> None:
        update_uv = lambda offset: self._update_uv_download_progress(
            provider_id, log_path, start_offset=offset
        )
        run_logged_command(
            self.process_launcher, command, cwd=cwd, environment=environment,
            log_path=log_path, timeout=timeout, state=self._states[provider_id],
            lock=self._state_lock, cancel_error=_InstallCancelled,
            error=LocalOCRInstallerError, timeout_message="安装子进程超时。",
            exit_prefix="安装子进程退出", clock=self._clock,
            on_tick=(lambda _now, offset, _proc: update_uv(offset)) if track_uv_downloads else None,
            on_done=update_uv if track_uv_downloads else None, clear_only_if_same=False,
        )

    def _write_sbom(self, provider_id: str, python_path: Path, output_path: Path) -> None:
        raw_path = output_path.with_name(".sbom-packages.json")
        self._run_command(
            provider_id, [str(python_path), "-c", _SBOM_SCRIPT, str(raw_path)],
            cwd=output_path.parent, environment=os.environ.copy(),
            log_path=output_path.with_name("sbom.log"), timeout=60,
        )
        packages = json.loads(raw_path.read_text(encoding="utf-8"))
        raw_path.unlink()
        atomic_write_json(output_path, {
            "spdxVersion": "SPDX-2.3",
            "dataLicense": "CC0-1.0",
            "SPDXID": "SPDXRef-DOCUMENT",
            "name": f"MEFinder-{provider_id}-runtime",
            "documentNamespace": f"https://mefinder.local/spdx/{uuid.uuid4()}",
            "creationInfo": {
                "created": datetime.now(timezone.utc).isoformat(),
                "creators": ["Tool: MEFinder-local-ocr-installer"],
            },
            "packages": [
                {
                    "SPDXID": f"SPDXRef-Package-{index}",
                    "name": item["name"],
                    "versionInfo": item["version"],
                    "downloadLocation": "NOASSERTION",
                    "filesAnalyzed": False,
                    "licenseConcluded": "NOASSERTION",
                    "licenseDeclared": "NOASSERTION",
                }
                for index, item in enumerate(packages, start=1)
            ],
            "license_inventory": packages,
        })

    def _write_install_receipt(
        self, staging: Path, engine: EngineManifest, dependencies: Sequence[str]
    ) -> None:
        assert self.platform is not None
        uv = self.platform.uv
        atomic_write_json(staging / "installed.json", {
            "schema_version": 1,
            "provider_id": engine.provider_id,
            "display_name": engine.display_name,
            "version": engine.version,
            "tag": engine.tag,
            "installed_at": datetime.now(timezone.utc).isoformat(),
            "platform": self.platform.key,
            "python": self.platform.python,
            "source": {
                "url": engine.tarball_url, "size": engine.tarball_size,
                "sha256": engine.tarball_sha256, "license": engine.license,
                "license_path": str(Path("source") / engine.license_path),
                "attribution": engine.attribution,
                "modification_notice": engine.modification_notice,
            },
            "uv": {"version": uv.version, "url": uv.url, "size": uv.size, "sha256": uv.sha256},
            "dependencies": list(dependencies),
            "sbom": "sbom.spdx.json",
            "validation": {
                "help": True, "sample": str(engine.sample_path),
                "input_mode": "single-page-png", "json": True,
            },
        })

    def _managed_install_is_valid(self, provider_id: str) -> bool:
        engine = self.engines.get(provider_id)
        if engine is None or self.platform is None:
            return False
        final = self.component_root / provider_id
        return (
            self._receipt(provider_id).get("provider_id") == provider_id
            and (final / self.platform.venv_python).is_file()
            and (final / "source" / engine.script_path).is_file()
        )

    def _engine_summary(self, provider_id: str, state: ManagedSlotState) -> Dict[str, object]:
        engine, receipt = self.engines[provider_id], self._receipt(provider_id)
        return self._slot_summary(
            provider_id, state,
            {
                "provider_id": provider_id, "display_name": engine.display_name,
                "version": engine.version, "tag": engine.tag,
                "managed": self._managed_install_is_valid(provider_id),
                "installed_at": receipt.get("installed_at"),
                "installed_tag": receipt.get("tag"),
                "update_available": self._update_available(provider_id),
            },
        )

    def _update_available(self, provider_id: str) -> bool:
        return self._managed_install_is_valid(provider_id) and (
            self._receipt(provider_id).get("tag") != self.engines[provider_id].tag
        )

    def _cleanup_shared_runtime_if_unused(self) -> None:
        if any(self._managed_install_is_valid(pid) for pid in self.engines):
            return
        self._remove_tree(self.component_root / "_tools")
        self._remove_tree(self.component_root / "_python")
        for directory in (self.component_root, self.component_root.parent):
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
