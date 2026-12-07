"""Shared execution, state, and atomic-publish helpers for component installers.

Every helper here is shared by at least two modules across ``alignment_runtime``,
``mineru``, and ``local_ocr_installer``. Thread creation and ``thread.join`` stay
with the declared lifecycle owners.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable, Collection, Dict, Iterable, Mapping, Optional, Sequence
from urllib.request import Request

from ..tasks import TaskEvent
from .install import (
    DOWNLOAD_CHUNK_BYTES, begin_download_progress, check_cancelled, copy_response_to_file,
    install_uv_executable, read_log_tail, record_download_progress, remove_tree_if_present,
    request_cancel, resolve_manifest_path, stop_if_cancelled, stop_process, uv_download_totals,
    verify_download,
)


@dataclass
class ManagedSlotState:
    """In-memory lifecycle and transfer-progress state for one install slot."""

    state: str = "not_installed"
    operation: Optional[str] = None
    progress: Optional[float] = None
    downloaded_bytes: int = 0
    total_bytes: int = 0
    total_is_estimate: bool = False
    download_speed_bps: float = 0.0
    eta_seconds: Optional[int] = None
    download_samples: list[tuple[float, int]] = field(default_factory=list)
    message: str = ""
    error: str = ""
    cancel_event: threading.Event = field(default_factory=threading.Event)
    process: Optional[subprocess.Popen] = None
    thread: Optional[threading.Thread] = None


def read_json_mapping(path: Path) -> Mapping[str, object]:
    """Read a JSON object from ``path``, returning ``{}`` on missing/corrupt data."""

    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, Mapping) else {}


def load_json_object(
    path: Path, *, error: type[Exception], message: str, encoding: str = "utf-8"
) -> object:
    """Parse JSON from ``path`` or raise ``error(message)``."""

    try:
        return json.loads(Path(path).read_text(encoding=encoding))
    except (OSError, json.JSONDecodeError) as exc:
        raise error(message) from exc


def popen_creationflags(is_windows: Optional[bool] = None) -> int:
    """Return ``CREATE_NO_WINDOW`` on Windows and ``0`` elsewhere."""

    flag = sys.platform == "win32" if is_windows is None else is_windows
    return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if flag else 0


def uv_base_env(
    staging: Path, component_root: Path,
    extra: Optional[Mapping[str, str]] = None, base: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    """Build an environment pointing uv's cache and Python dir at managed roots."""

    env = os.environ.copy() if base is None else base
    env.update({
        "UV_CACHE_DIR": str(staging / ".uv-cache"),
        "UV_PYTHON_INSTALL_DIR": str(component_root / "_python"),
        "UV_NO_PROGRESS": "1",
        **(extra or {}),
    })
    return env


def uv_tool_dir(component_root: Path, platform_manifest) -> Path:
    """Return the pinned uv installation directory under ``component_root``."""

    return component_root / "_tools" / f"uv-{platform_manifest.uv.version}-{platform_manifest.key}"


def uv_venv_command(
    uv_path: Path, python_version: str, venv_dir: Path, extra_args: Sequence[str] = ()
) -> list[str]:
    """Build a ``uv venv`` command for a relocatable managed Python venv."""

    return [
        str(uv_path), "venv", "--python", python_version,
        "--managed-python", "--relocatable", *extra_args, str(venv_dir),
    ]


def uv_pip_install_command(
    uv_path: Path, python_path: Path, packages: Sequence[str]
) -> list[str]:
    """Build a ``uv pip install`` command targeting ``python_path``."""

    return [str(uv_path), "pip", "install", "--python", str(python_path), *packages]


def prepare_staging(
    component_root: Path, prefix: str = "", *, clean_stale: bool = False,
    remove_fn: Callable[[Path], None] = remove_tree_if_present,
) -> Path:
    """Create a fresh staging directory under ``component_root``."""

    component_root.mkdir(parents=True, exist_ok=True)
    if clean_stale:
        for stale in component_root.glob(".staging-*"):
            remove_fn(stale)
    tag = f"{prefix}-" if prefix else ""
    staging = component_root / f".staging-{tag}{uuid.uuid4().hex}"
    staging.mkdir(parents=True)
    return staging


def read_log_error_tail(log_path: Path, limit: int = 2000) -> str:
    """Return the trimmed UTF-8 tail of a subprocess log."""

    return log_path.read_text(encoding="utf-8", errors="replace")[-limit:].strip()


def verify_uv_archive(
    path: Path, expected_size: int, expected_sha256: str, error: type[Exception]
) -> None:
    """Verify a downloaded uv archive's byte size and SHA-256 digest."""

    verify_download(
        path, expected_size=expected_size, expected_sha256=expected_sha256, error=error,
        size_message="uv 下载文件大小与清单不一致。", digest_message="uv 下载文件 SHA-256 校验失败。",
    )


def check_action_preconditions(
    action: str, installed: bool, update_available: bool, *,
    need_installed: Collection[str], error: type[Exception],
    installed_msg: str, no_update_msg: str, not_installed_msg: str,
) -> None:
    """Validate standard install/update/uninstall/validate preconditions."""

    if action == "install" and installed:
        raise error(installed_msg)
    if action == "update" and not update_available:
        raise error(no_update_msg)
    if action in need_installed and not installed:
        raise error(not_installed_msg)


def retry_transient_fs(
    action: Callable[[], None], *, is_transient: Callable[[OSError], bool],
    attempts: int, initial_delay: float, max_delay: float,
) -> None:
    """Retry a filesystem operation on short-lived sharing locks with capped backoff."""

    total = max(1, int(attempts))
    for attempt in range(total):
        try:
            action()
            return
        except OSError as exc:
            if not is_transient(exc) or attempt + 1 >= total:
                raise
            time.sleep(min(initial_delay * (2**attempt), max_delay))


def atomic_swap_dir(
    staging: Path, final: Path, previous: Path, *,
    replace_fn: Optional[Callable[[Path, Path], object]] = None,
    remove_fn: Callable[[Path], None] = remove_tree_if_present,
    after_swap: Optional[Callable[[], None]] = None,
    rollback_on: tuple[type[BaseException], ...] = (BaseException,),
) -> None:
    """Atomically swap ``staging`` into ``final``, rolling back to ``previous`` on failure."""

    replace = replace_fn or (lambda src, dst: src.replace(dst))
    published = False
    try:
        if final.exists():
            replace(final, previous)
        replace(staging, final)
        published = True
        if after_swap is not None:
            after_swap()
    except rollback_on:
        if published:
            remove_fn(final)
        if previous.exists():
            replace(previous, final)
        raise
    remove_fn(previous)


def ensure_uv_binary(
    component_root: Path, platform_manifest, *, download: Callable[[Path], None],
    error: type[Exception], remove_tree: Callable[[Path], None] = remove_tree_if_present,
    staging_prefix: str = ".uv-", archive_name: str = "archive",
    receipt: Optional[Mapping[str, object]] = None, require_receipt: bool = False,
) -> tuple[Path, bool]:
    """Return ``(uv_executable, newly_installed)`` for ``platform_manifest``."""

    tool_dir = uv_tool_dir(component_root, platform_manifest)
    executable = tool_dir / PurePosixPath(platform_manifest.uv.member).name
    if executable.is_file() and (not require_receipt or (tool_dir / "receipt.json").is_file()):
        return executable, False
    installed = install_uv_executable(
        uv=platform_manifest.uv, tool_dir=tool_dir,
        staging=component_root / f"{staging_prefix}{uuid.uuid4().hex}",
        archive_name=archive_name, download=download, remove_tree=remove_tree,
        error=error, receipt=receipt,
    )
    return installed, True


def stream_url(
    url: str, target: Path, *, opener: Callable, user_agent: str, timeout: float,
    resume_from: int, raise_if_cancelled: Callable[[], None],
    on_progress: Callable[[int], None], error: type[Exception],
    replay_on_200: bool = False, on_start: Optional[Callable[[int], None]] = None,
    chunk_bytes: int = DOWNLOAD_CHUNK_BYTES,
) -> int:
    """Open ``url`` (with optional HTTP Range) and stream bytes into ``target``."""

    headers = {"User-Agent": user_agent}
    if resume_from:
        headers["Range"] = f"bytes={resume_from}-"
    with opener(Request(url, headers=headers), timeout=timeout) as response:
        status = getattr(response, "status", None)
        if status is None:
            status = getattr(response, "code", None)
        if resume_from and status != 206:
            if replay_on_200:
                replayed = 0
                while replayed < resume_from:
                    raise_if_cancelled()
                    chunk = response.read(min(chunk_bytes, resume_from - replayed))
                    if not chunk:
                        raise error("服务器无法重放下载断点。")
                    replayed += len(chunk)
            else:
                resume_from = 0
        if on_start is not None:
            on_start(resume_from)
        with target.open("ab" if resume_from else "wb") as output:
            return copy_response_to_file(
                response, output, downloaded=resume_from,
                raise_if_cancelled=raise_if_cancelled, on_progress=on_progress,
                chunk_bytes=chunk_bytes,
            )


def run_logged_command(
    process_launcher: Callable, command: Sequence[str], *, cwd: Path,
    environment: Mapping[str, str], log_path: Path, timeout: float, state, lock,
    cancel_error: type[Exception], error: type[Exception], timeout_message: str,
    exit_prefix: str, clock: Callable[[], float] = time.monotonic,
    on_tick: Optional[Callable[[float, int, subprocess.Popen], None]] = None,
    on_done: Optional[Callable[[int], None]] = None,
    check_cancel_after: bool = True, clear_only_if_same: bool = True,
) -> None:
    """Run a child process logged to ``log_path`` with cancel, timeout, and tick hooks."""

    check_cancelled(state, cancel_error)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("ab") as output:
        log_offset = output.tell()
        process = process_launcher(
            list(command), cwd=str(cwd), env=dict(environment),
            stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
            creationflags=popen_creationflags(),
        )
        with lock:
            state.process = process
        try:
            deadline = clock() + timeout
            next_tick = 0.0
            while process.poll() is None:
                stop_if_cancelled(state, process, 0.1, cancel_error)
                now = clock()
                if on_tick is not None and now >= next_tick:
                    on_tick(now, log_offset, process)
                    next_tick = now + 0.5
                if now >= deadline:
                    stop_process(process)
                    raise error(timeout_message)
        finally:
            with lock:
                if not clear_only_if_same or state.process is process:
                    state.process = None
    if on_done is not None:
        on_done(log_offset)
    if check_cancel_after:
        check_cancelled(state, cancel_error)
    if process.returncode:
        raise error(f"{exit_prefix} {process.returncode}：{read_log_error_tail(log_path)}")


def run_operation_worker(
    state, lock, operation_lock: threading.Lock, body: Callable[[], None], *,
    cancel_error: type[Exception], catch_errors: tuple[type[BaseException], ...],
    on_cancel: Callable[[], None], on_error: Callable[[BaseException], None],
    clear_operation: bool = True, extra_release: Optional[Callable[[], None]] = None,
) -> None:
    """Execute one background operation with standard cancel, error, and lock cleanup."""

    try:
        body()
    except cancel_error:
        on_cancel()
    except catch_errors as exc:
        on_error(exc)
    finally:
        with lock:
            state.process = None
            if clear_operation:
                state.operation = None
            state.thread = None
        if extra_release is not None:
            extra_release()
        operation_lock.release()


class ManagedSlotInstaller:
    """Shared slot-state, progress, receipt, and cancel mixin for multi-slot installers."""

    component_id: str
    component_root: Path
    _error_type: type[Exception]
    _cancel_error_type: type[Exception]
    _active_states: frozenset[str]
    _cancel_error_message: str
    _default_speed_window: Optional[float]
    _uv_rolling_window: bool = True
    _keep_none_messages: bool = False
    _lock: threading.Lock | threading.RLock
    _states: Dict[str, ManagedSlotState]
    _manifest_path: Path | Callable[[], Path]
    _remove_tree = staticmethod(remove_tree_if_present)
    _clock = staticmethod(time.monotonic)

    @staticmethod
    def _init_slot_states(
        keys: Iterable[str], is_installed: Callable[[str], bool]
    ) -> Dict[str, ManagedSlotState]:
        return {
            k: ManagedSlotState(state="installed" if is_installed(k) else "not_installed")
            for k in keys
        }

    def _rebuild_slot_states(
        self, keys: Iterable[str], is_installed: Callable[[str], bool]
    ) -> None:
        self._states = {
            k: self._states.get(
                k, ManagedSlotState(state="installed" if is_installed(k) else "not_installed")
            )
            for k in keys
        }

    def _reset_slot_state(
        self, slot_id: str, initial_state: str, action: str
    ) -> ManagedSlotState:
        state = self._states[slot_id]
        state.__dict__.update(vars(ManagedSlotState(state=initial_state, operation=action)))
        return state

    def _receipt(self, slot_id: str) -> Mapping[str, object]:
        return read_json_mapping(self.component_root / slot_id / "installed.json")

    def _slot_summary(
        self, slot_id: str, state: ManagedSlotState, extra: Mapping[str, object],
        *, include_estimate: bool = False,
    ) -> Dict[str, object]:
        payload: Dict[str, object] = {
            **extra,
            "state": state.state,
            "operation": state.operation,
            "progress": state.progress,
            "downloaded_bytes": state.downloaded_bytes,
            "total_bytes": state.total_bytes,
            "download_speed_bps": round(state.download_speed_bps),
            "eta_seconds": state.eta_seconds,
            "message": state.message,
            "error": state.error,
        }
        if include_estimate:
            payload["total_is_estimate"] = state.total_is_estimate
        payload["task_event"] = TaskEvent.from_mapping(
            f"{self.component_id}:{slot_id}", payload, unit="bytes"
        ).to_dict()
        return payload

    def _slot_diagnostics(
        self, items_key: str, installed_key: str,
        *, summary: Optional[Mapping[str, object]] = None, **extra: object,
    ) -> Dict[str, object]:
        data = self.summary() if summary is None else summary  # type: ignore[attr-defined]
        items = data[items_key]
        return {
            "component_id": self.component_id,
            "supported": data["supported"],
            "platform": data["platform"],
            "installed": sum(bool(item[installed_key]) for item in items),  # type: ignore[union-attr]
            "active": sum(bool(item["operation"]) for item in items),  # type: ignore[union-attr]
            **extra,
        }

    def _set_state(
        self, slot_id: str, state_name: str, *, progress: Optional[float] = None,
        downloaded_bytes: Optional[int] = None, total_bytes: Optional[int] = None,
        total_is_estimate: bool = False, message: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        with self._lock:
            state = self._states[slot_id]
            state.state = state_name
            state.progress = progress
            state.downloaded_bytes = downloaded_bytes or 0
            state.total_bytes = total_bytes or 0
            state.total_is_estimate = total_is_estimate
            state.download_speed_bps = 0.0
            state.eta_seconds = None
            state.download_samples = []
            if self._keep_none_messages:
                if message is not None:
                    state.message = message
                if error is not None:
                    state.error = error
            else:
                state.message = "" if message is None else message
                state.error = "" if error is None else error

    def _begin_download_progress(
        self, slot_id: str, downloaded: int, total: int, *, total_is_estimate: bool = False
    ) -> None:
        with self._lock:
            begin_download_progress(
                self._states[slot_id], downloaded, total, self._clock(),
                total_is_estimate=total_is_estimate,
            )

    def _set_download_progress(
        self, slot_id: str, downloaded: int, total: int, *,
        total_is_estimate: bool = False, rolling_window: bool = True,
    ) -> None:
        with self._lock:
            record_download_progress(
                self._states[slot_id], downloaded, total, self._clock(),
                window_seconds=self._default_speed_window if rolling_window else None,
                total_is_estimate=total_is_estimate,
            )

    def _update_uv_download_progress(
        self, slot_id: str, log_path: Path, *, start_offset: int = 0
    ) -> None:
        totals = uv_download_totals(read_log_tail(log_path, start_offset))
        if totals is None:
            return
        completed, total = totals
        with self._lock:
            has_samples = bool(self._states[slot_id].download_samples)
        if not has_samples:
            self._begin_download_progress(slot_id, 0, total)
        self._set_download_progress(
            slot_id, completed, total, rolling_window=self._uv_rolling_window
        )

    def _cancel(self, slot_id: str) -> None:
        if not request_cancel(self._states[slot_id], self._lock, self._active_states):
            raise self._error_type(self._cancel_error_message)

    def _raise_if_cancelled(self, slot_id: str) -> None:
        check_cancelled(self._states[slot_id], self._cancel_error_type)

    def _current_manifest_path(self) -> Path:
        return resolve_manifest_path(self._manifest_path)
