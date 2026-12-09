"""Local stdlib-only client for MinerU precision (v4) and agent (v1) API workflows."""

from __future__ import annotations

import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

from ..errors import UserFacingError
from ..import_resume import (
    COMPLETED_UNIT_STATUSES, ResumeManifestError, atomic_write_json, load_json_object,
    manifest_matches, options_fingerprint, quarantine_corrupt_manifest,
    refresh_manifest_progress, sha256_file,
)

DEFAULT_MINERU_CONFIG_PATH = Path("config/mineru_api.local.json")
DEFAULT_MINERU_STATE_DIR = Path("corpus/processed/mineru/tasks")
DEFAULT_MINERU_RESULT_DIR = Path("corpus/processed/mineru/results")
DEFAULT_MINERU_MANIFEST_DIR = Path("corpus/processed/mineru/manifests")
DEFAULT_MINERU_AGENT_INPUT_DIR = Path("corpus/processed/mineru/agent_inputs")
DEFAULT_MINERU_AGENT_RESULT_DIR = Path("corpus/processed/mineru/agent_results")
DEFAULT_MINERU_API_BASE = "https://mineru.net"
AGENT_MAX_BYTES = 10 * 1024 * 1024
AGENT_MAX_PAGES = 20
MINERU_CONFIG_FIELDS = ("token", "access_key_id", "secret_access_key", "api_base", "expires_at")

_TOKEN_FIELDS = ("token", "api_token", "bearer_token")
_FALLBACK_HTTP_CODES = frozenset({400, 401, 403, 404, 405, 413, 415, 422})
_BATCH_MISSING_MARKERS = (
    "batch not found", "batch does not exist", "invalid batch",
    "task not found", "批次不存在", "任务不存在", "任务已过期",
)
_STALE_SEGMENT_KEYS = (
    "batch_id", "state_file", "result_dir", "resumed_existing_batch", "error", "last_error",
)


class MinerUError(UserFacingError):
    def __init__(
        self, message: str, *, retry_with_new_task: bool = False,
        allow_parser_fallback: bool = False,
    ) -> None:
        super().__init__(message)
        self.retry_with_new_task = bool(retry_with_new_task)
        self.allow_parser_fallback = bool(allow_parser_fallback)


@dataclass
class MinerUConfig:
    token: str
    api_base: str = DEFAULT_MINERU_API_BASE
    use_env_proxy: bool = False


def resolve_mineru_config_path(root: Optional[Path] = None) -> Path:
    """Return the app-specific config path, honoring the desktop override."""
    override = os.environ.get("ME_FINDER_MINERU_CONFIG", "").strip()
    if override:
        return Path(override)
    return Path(root) / DEFAULT_MINERU_CONFIG_PATH if root is not None else DEFAULT_MINERU_CONFIG_PATH


def _normalize_api_base(api_base: str) -> str:
    parsed = urlparse(api_base.strip().rstrip("/"))
    path = re.sub(r"/api/v4(?:/(?:extract/task|file-urls/batch))?$", "", parsed.path)
    return parsed._replace(path=path).geturl()


def _validate_http_base(api_base: str) -> str:
    base = _normalize_api_base(api_base)
    parsed = urlparse(base)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise MinerUError("API 地址必须是以 http:// 或 https:// 开头的网址。")
    return base


def _parse_bearer_token(value: object) -> str:
    if not isinstance(value, str):
        raise MinerUError("MinerU Token 格式无效。")
    token = value.strip()
    if auth := re.match(r"(?is)^authorization\s*:\s*(.*)$", token):
        token = auth.group(1).strip()
    if bearer := re.match(r"(?is)^bearer\s+(.+)$", token):
        token = bearer.group(1).strip()
    if not token or token.casefold() == "bearer" or token.startswith("PASTE_"):
        raise MinerUError("请填写 MinerU API 管理页面创建的 Token。")
    if any(ch.isspace() for ch in token):
        raise MinerUError("MinerU Token 中不能包含空格或换行。")
    if len(token) > 2048:
        raise MinerUError("token is too long.")
    return token


def _validated_token(value: object) -> str:
    try:
        return _parse_bearer_token(value)
    except MinerUError:
        return ""


def normalize_mineru_token(value: object) -> str:
    """Return one validated raw MinerU token without a Bearer prefix."""
    token = _validated_token(value)
    if not token:
        raise MinerUError("请填写 MinerU API 管理页面创建的 Token。")
    return token


def _configured_token(data: Dict[str, object]) -> str:
    return next((t for f in _TOKEN_FIELDS if (t := _validated_token(data.get(f)))), "")


def _require_pdf(pdf_path: Path) -> Path:
    path = Path(pdf_path)
    if not path.exists():
        raise MinerUError(f"PDF not found: {path}")
    return path


def _import_fitz(purpose: str):
    try:
        import fitz  # type: ignore
    except Exception as exc:
        raise MinerUError(f"PyMuPDF is required to {purpose} for the Agent API.") from exc
    return fitz


def read_mineru_config_data(path: Path = DEFAULT_MINERU_CONFIG_PATH) -> Dict[str, object]:
    """Read the local MinerU config without exposing it to the web UI."""
    path = Path(path)
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise MinerUError("MinerU config must contain a JSON object.")
    if data.get("api_base"):
        data["api_base"] = _normalize_api_base(str(data["api_base"]))
    return data


def _expiry_summary(expires_at: str, today: Optional[date] = None) -> Dict[str, object]:
    value = str(expires_at or "").strip()
    if not value:
        return {"expiry_status": "unset", "expires_days_remaining": None, "expiry_label": "未设置到期时间"}
    try:
        expiry_date = date.fromisoformat(value)
    except ValueError:
        return {"expiry_status": "invalid", "expires_days_remaining": None, "expiry_label": "到期时间格式无效"}
    days = (expiry_date - (today or date.today())).days
    if days > 0:
        status, label = "valid", f"{value}（剩余 {days} 天）"
    elif days == 0:
        status, label = "expires_today", f"{value}（今天到期）"
    else:
        status, label = "expired", f"{value}（已过期 {abs(days)} 天）"
    return {"expiry_status": status, "expires_days_remaining": days, "expiry_label": label}


def mineru_config_summary(path: Path = DEFAULT_MINERU_CONFIG_PATH) -> Dict[str, object]:
    """Return only safe-to-display status information for the local config."""
    data = read_mineru_config_data(path)
    has_token = bool(_configured_token(data))
    has_secret = lambda k: bool((t := str(data.get(k) or "").strip()) and not t.startswith("PASTE_"))
    has_ak, has_sk = has_secret("access_key_id"), has_secret("secret_access_key")
    expires_at = str(data.get("expires_at") or "").strip()
    return {
        "configured": has_token, "has_token": has_token,
        "has_access_key_id": has_ak, "has_secret_access_key": has_sk,
        "has_legacy_access_keys": has_ak or has_sk, "token_required": not has_token,
        "api_base": str(data.get("api_base") or DEFAULT_MINERU_API_BASE).rstrip("/"),
        "expires_at": expires_at, **_expiry_summary(expires_at),
    }


def save_mineru_config(
    updates: Dict[str, object], path: Path = DEFAULT_MINERU_CONFIG_PATH
) -> Dict[str, object]:
    """Merge user-entered credentials into the local config atomically."""
    if not isinstance(updates, dict):
        raise MinerUError("MinerU config update must be a JSON object.")
    data = read_mineru_config_data(path)
    token_update = updates.get("token")
    if "token" in updates and (not isinstance(token_update, str) or token_update.strip()):
        data["token"] = _parse_bearer_token(token_update)
    for field in ("access_key_id", "secret_access_key"):
        raw = str(updates.get(field) or "").strip()
        if field in updates and raw:
            if len(raw) > 2048:
                raise MinerUError(f"{field} is too long.")
            data[field] = raw
    normalized_base = _normalize_api_base(str(updates.get("api_base") or ""))
    if normalized_base:
        data["api_base"] = _validate_http_base(normalized_base)
    elif "api_base" not in data:
        data["api_base"] = DEFAULT_MINERU_API_BASE
    if "expires_at" in updates:
        expires_at = str(updates.get("expires_at") or "").strip()
        if expires_at and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", expires_at):
            raise MinerUError("到期日期请使用 YYYY-MM-DD 格式。")
        data["expires_at"] = expires_at
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f".{path.name}.tmp")
    temp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        temp_path.chmod(0o600)
    except OSError:
        pass
    temp_path.replace(path)
    return mineru_config_summary(path)


def clear_legacy_mineru_token(path: Path = DEFAULT_MINERU_CONFIG_PATH) -> None:
    """Remove obsolete single-account Token copies after account migration."""
    path = Path(path)
    if not path.is_file():
        return
    data = read_mineru_config_data(path)
    removed = [field for field in _TOKEN_FIELDS if field in data]
    for field in removed:
        data.pop(field)
    if removed:
        atomic_write_json(path, data)


def load_mineru_config(path: Path = DEFAULT_MINERU_CONFIG_PATH) -> MinerUConfig:
    """Load and validate the local MinerU Bearer token configuration."""
    path = Path(path)
    if not path.exists():
        raise MinerUError(f"MinerU config not found: {path}", allow_parser_fallback=True)
    data = read_mineru_config_data(path)
    token = _configured_token(data)
    if not token:
        raise MinerUError(
            "尚未配置有效的 MinerU Token。请在“设置 → 解析接口 → MinerU 云解析”中粘贴 "
            "API 管理页面创建的 Token；Access Key ID / Secret Access Key 不能替代该 Token。",
            allow_parser_fallback=True,
        )
    api_base = str(data.get("api_base") or DEFAULT_MINERU_API_BASE).rstrip("/")
    return MinerUConfig(token=token, api_base=api_base, use_env_proxy=bool(data.get("use_env_proxy")))


class _SafeAuthorizationRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Never forward an Authorization header to a different origin."""

    @staticmethod
    def _origin(url: str) -> Tuple[str, str, Optional[int]]:
        parsed = urlparse(url)
        scheme = parsed.scheme.casefold()
        default_port = 443 if scheme == "https" else 80 if scheme == "http" else None
        return scheme, (parsed.hostname or "").casefold(), parsed.port or default_port

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None and self._origin(req.full_url) != self._origin(newurl):
            redirected.remove_header("Authorization")
        return redirected


class _BaseMinerUHTTPClient:
    """Shared stdlib opener, PUT upload, atomic streaming download, and JSON request."""

    _download_error_prefix = "Download failed"
    _label = "MinerU"

    def __init__(self, *, use_env_proxy: bool, safe_auth_redirect: bool = False) -> None:
        handlers: list[urllib.request.BaseHandler] = []
        if not use_env_proxy:
            handlers.append(urllib.request.ProxyHandler({}))
        if safe_auth_redirect:
            handlers.append(_SafeAuthorizationRedirectHandler())
        self.opener = urllib.request.build_opener(*handlers)

    def _put_file(self, upload_url: str, path: Path) -> int:
        file_path = Path(path)
        with file_path.open("rb") as data:
            headers = {"Content-Type": "", "Content-Length": str(file_path.stat().st_size)}
            req = urllib.request.Request(upload_url, data=data, headers=headers, method="PUT")
            with self.opener.open(req, timeout=180) as response:
                return int(response.status)

    def download_url(self, url: str, output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        partial = output_path.with_name(output_path.name + ".partial")
        try:
            with self.opener.open(urllib.request.Request(url, method="GET"), timeout=300) as resp, partial.open("wb") as out:
                while chunk := resp.read(1024 * 1024):
                    out.write(chunk)
                out.flush()
                os.fsync(out.fileno())
            partial.replace(output_path)
        except urllib.error.HTTPError as exc:
            raise MinerUError(f"{self._download_error_prefix}: HTTP {exc.code}") from exc

    def _open_json(
        self, url: str, method: str, payload: Optional[Dict[str, object]], headers: Dict[str, str]
    ) -> Dict[str, object]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        req_headers = {**headers, "Content-Type": "application/json"} if payload is not None else headers
        with self.opener.open(urllib.request.Request(url, data=body, headers=req_headers, method=method), timeout=120) as resp:
            raw = resp.read().decode("utf-8")
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise MinerUError(f"{self._label} returned non-JSON response: {raw[:200]}") from exc


class MinerUClient(_BaseMinerUHTTPClient):
    """Authenticated HTTP client for MinerU precision v4 API."""

    def __init__(self, config: MinerUConfig) -> None:
        self.config = config
        super().__init__(use_env_proxy=config.use_env_proxy, safe_auth_redirect=True)

    def apply_upload_urls(
        self, files: List[Dict[str, object]], model_version: str = "vlm",
        language: str = "ch", enable_table: bool = True, enable_formula: bool = True,
    ) -> Dict[str, object]:
        return self._json_request("POST", "/api/v4/file-urls/batch", {
            "files": files, "model_version": model_version, "language": language,
            "enable_table": enable_table, "enable_formula": enable_formula,
        })

    def upload_file(self, upload_url: str, path: Path) -> int:
        try:
            return self._put_file(upload_url, path)
        except urllib.error.HTTPError as exc:
            raise MinerUError(
                f"Upload failed: HTTP {exc.code}", allow_parser_fallback=exc.code in _FALLBACK_HTTP_CODES
            ) from exc

    def batch_status(self, batch_id: str) -> Dict[str, object]:
        return self._json_request("GET", f"/api/v4/extract-results/batch/{batch_id}", None)

    def _json_request(
        self, method: str, endpoint: str, payload: Optional[Dict[str, object]]
    ) -> Dict[str, object]:
        is_batch_poll = method == "GET" and "/extract-results/batch/" in endpoint
        headers = {"Accept": "application/json", "Authorization": f"Bearer {self.config.token}"}
        try:
            data = self._open_json(self.config.api_base + endpoint, method, payload, headers)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            if exc.code == 401:
                msg_code = ""
                try:
                    err_data = json.loads(detail)
                    if isinstance(err_data, dict):
                        msg_code = str(err_data.get("msgCode") or err_data.get("code") or "").strip()
                except json.JSONDecodeError:
                    pass
                suffix = f"，错误码 {msg_code}" if re.fullmatch(r"[A-Za-z0-9._-]{1,64}", msg_code) else ""
                msg = (
                    f"MinerU 鉴权失败（HTTP 401{suffix}）：Token 无效或已过期。"
                    "请在“设置 → 解析接口 → MinerU 云解析”中粘贴 API 管理页面创建的 Token；"
                    "Access Key ID / Secret Access Key 不能替代 Token。"
                )
            elif exc.code == 403:
                msg = "MinerU 拒绝访问（HTTP 403）：请检查 Token 权限、状态和额度。"
            else:
                msg = f"MinerU 请求失败（HTTP {exc.code}）。"
            raise MinerUError(
                msg, retry_with_new_task=is_batch_poll and exc.code in {404, 410},
                allow_parser_fallback=exc.code in _FALLBACK_HTTP_CODES,
            ) from exc
        except (OSError, http.client.HTTPException) as exc:
            reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
            raise MinerUError(f"MinerU network error: {reason}", allow_parser_fallback=False) from exc
        if data.get("code") != 0:
            message = str(data.get("msg") or "")
            missing = is_batch_poll and any(m in message.casefold() for m in _BATCH_MISSING_MARKERS)
            raise MinerUError(
                f"MinerU error {data.get('code')}: {message}",
                retry_with_new_task=missing, allow_parser_fallback=True,
            )
        return data


class MinerUAgentClient(_BaseMinerUHTTPClient):
    """Unauthenticated HTTP client for MinerU Agent v1 API."""

    _download_error_prefix = "Agent download failed"
    _label = "MinerU Agent"

    def __init__(self, api_base: str = DEFAULT_MINERU_API_BASE, use_env_proxy: bool = False) -> None:
        self.api_base = api_base.rstrip("/")
        super().__init__(use_env_proxy=use_env_proxy)

    def create_file_task(
        self, *, file_name: str, language: str = "ch", page_range: Optional[str] = None,
        is_ocr: bool = True, enable_table: bool = True, enable_formula: bool = True,
    ) -> Dict[str, object]:
        payload: Dict[str, object] = {
            "file_name": file_name, "language": language, "is_ocr": is_ocr,
            "enable_table": enable_table, "enable_formula": enable_formula,
        }
        if page_range:
            payload["page_range"] = page_range
        return self._json_request("POST", "/api/v1/agent/parse/file", payload)

    def upload_file(self, upload_url: str, path: Path) -> int:
        try:
            return self._put_file(upload_url, path)
        except urllib.error.HTTPError as exc:
            raise MinerUError(f"Agent upload failed: HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')}") from exc

    def task_status(self, task_id: str) -> Dict[str, object]:
        return self._json_request("GET", f"/api/v1/agent/parse/{task_id}", None)

    def _json_request(
        self, method: str, endpoint: str, payload: Optional[Dict[str, object]]
    ) -> Dict[str, object]:
        try:
            data = self._open_json(self.api_base + endpoint, method, payload, {"Accept": "application/json"})
        except urllib.error.HTTPError as exc:
            raise MinerUError(f"MinerU Agent HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')}") from exc
        except urllib.error.URLError as exc:
            raise MinerUError(f"MinerU Agent network error: {exc.reason}") from exc
        if data.get("code") != 0:
            raise MinerUError(f"MinerU Agent error {data.get('code')}: {data.get('msg')}")
        return data


def test_mineru_connection(config_path: Path = DEFAULT_MINERU_CONFIG_PATH) -> Dict[str, object]:
    """Verify MinerU network reachability and Token validity via a dry upload-URL call."""
    if not mineru_config_summary(Path(config_path)).get("configured"):
        raise MinerUError(
            "尚未配置有效的 MinerU Token。请先在上方填写 Token 并点“保存 API 配置”，然后再测试连接。",
            allow_parser_fallback=True,
        )
    config = load_mineru_config(config_path)
    return test_mineru_credential(config.token, api_base=config.api_base)


def test_mineru_credential(
    token: object, *, api_base: str = DEFAULT_MINERU_API_BASE
) -> Dict[str, object]:
    """Test one resolved account Token without writing it to a temp config."""
    config = MinerUConfig(
        token=normalize_mineru_token(token),
        api_base=_validate_http_base(str(api_base or DEFAULT_MINERU_API_BASE)),
    )
    started = time.perf_counter()
    response = MinerUClient(config).apply_upload_urls([{"name": "mefinder-connection-test.pdf", "is_ocr": True}])
    latency_ms = int(round((time.perf_counter() - started) * 1000))
    if not ((response.get("data") or {}).get("file_urls") or []):
        raise MinerUError("MinerU 未返回上传地址，无法确认连接。请稍后重试或检查 API 地址。", allow_parser_fallback=True)
    return {"ok": True, "latency_ms": latency_ms, "api_base": config.api_base}


def submit_local_pdf(
    pdf_path: Path, *, config_path: Path = DEFAULT_MINERU_CONFIG_PATH,
    state_dir: Path = DEFAULT_MINERU_STATE_DIR, data_id: Optional[str] = None,
    page_ranges: Optional[str] = None, model_version: str = "vlm", language: str = "ch",
    is_ocr: bool = True, enable_table: bool = True, enable_formula: bool = True,
    file_hash: Optional[str] = None, parse_options_fingerprint: Optional[str] = None,
) -> Dict[str, object]:
    """Request a pre-signed upload URL, upload ``pdf_path``, and save batch state."""
    pdf_path = _require_pdf(pdf_path)
    client = MinerUClient(load_mineru_config(config_path))
    file_spec: Dict[str, object] = {
        "name": pdf_path.name, "data_id": data_id or safe_data_id(pdf_path.stem), "is_ocr": is_ocr,
    }
    if page_ranges:
        file_spec["page_ranges"] = page_ranges
    data = client.apply_upload_urls(
        [file_spec], model_version=model_version, language=language,
        enable_table=enable_table, enable_formula=enable_formula,
    )["data"]
    batch_id, urls = str(data["batch_id"]), data.get("file_urls") or []
    if not urls:
        raise MinerUError("MinerU did not return an upload URL.", allow_parser_fallback=True)
    state: Dict[str, object] = {
        "batch_id": batch_id, "pdf_path": str(pdf_path), "file_name": pdf_path.name,
        "data_id": file_spec["data_id"], "page_ranges": page_ranges,
        "model_version": model_version, "language": language, "is_ocr": is_ocr,
        "upload_status": client.upload_file(extract_upload_url(urls[0]), pdf_path),
        "submitted_at": int(time.time()),
    }
    if file_hash:
        state["file_hash"] = str(file_hash)
    if parse_options_fingerprint:
        state["parse_options_fingerprint"] = str(parse_options_fingerprint)
    save_state(batch_id, state, Path(state_dir))
    return state


def submit_local_pdf_segments(
    pdf_path: Path, *, config_path: Path = DEFAULT_MINERU_CONFIG_PATH,
    state_dir: Path = DEFAULT_MINERU_STATE_DIR, manifest_dir: Path = DEFAULT_MINERU_MANIFEST_DIR,
    result_dir: Path = DEFAULT_MINERU_RESULT_DIR, data_id_prefix: Optional[str] = None,
    segment_size: int = 200, start_page: int = 1, end_page: Optional[int] = None,
    model_version: str = "vlm", language: str = "ch", is_ocr: bool = True,
    enable_table: bool = True, enable_formula: bool = True,
) -> Dict[str, object]:
    """Submit a PDF in resumable precision-API page segments and persist checkpoints."""
    pdf_path = _require_pdf(pdf_path)
    if not 1 <= segment_size <= 200:
        raise MinerUError("segment_size must be between 1 and 200 for MinerU precision API.")
    total_pages = get_pdf_page_count(pdf_path)
    end_page = int(end_page or total_pages)
    if start_page < 1 or end_page < start_page or end_page > total_pages:
        raise MinerUError(f"Invalid page span {start_page}-{end_page}; PDF has {total_pages} pages.")
    prefix = safe_data_id(data_id_prefix or pdf_path.stem)
    width = max(3, len(str(total_pages)))
    manifest_root, state_root, result_root = Path(manifest_dir), Path(state_dir), Path(result_dir)
    parse_options = {
        "api_base": str(read_mineru_config_data(config_path).get("api_base") or DEFAULT_MINERU_API_BASE).rstrip("/"),
        "segment_size": segment_size, "requested_page_start": start_page, "requested_page_end": end_page,
        "model_version": model_version, "language": language, "is_ocr": is_ocr,
        "enable_table": enable_table, "enable_formula": enable_formula,
    }
    file_hash, opt_fp = sha256_file(pdf_path), options_fingerprint(parse_options)
    existing = load_segment_manifest(prefix, manifest_root, quarantine_corrupt=True)
    try:
        exact_resume = bool(
            existing and manifest_matches(existing, file_hash=file_hash, parser="mineru", parse_options_fingerprint=opt_fp)
        )
    except (TypeError, ValueError):
        exact_resume = False
    old_segments = {
        ident: item for item in ((existing or {}).get("segments") or [])
        if exact_resume and isinstance(item, dict) and (ident := _mineru_segment_identity(item)) is not None
    }
    planned: List[Dict[str, object]] = []
    for seg_start, seg_end in build_page_segments(start_page, end_page, segment_size):
        data_id = f"{prefix}-p{seg_start:0{width}d}-{seg_end:0{width}d}"
        prev = old_segments.get((data_id, seg_start, seg_end))
        seg_state: Dict[str, object] = dict(prev) if prev is not None else {"status": "pending", "attempts": 0}
        seg_state.update({
            "data_id": data_id, "page_ranges": f"{seg_start}-{seg_end}",
            "page_start": seg_start, "page_end": seg_end, "page_index_offset": seg_start - 1,
        })
        planned.append(seg_state)
    manifest: Dict[str, object] = {
        "api": "precision", "parser": "mineru", "pdf_path": str(pdf_path), "file_name": pdf_path.name,
        "file_hash": file_hash, "parse_options": parse_options, "parse_options_fingerprint": opt_fp,
        "data_id_prefix": prefix, "total_pages": total_pages, "segment_size": segment_size,
        "requested_page_start": start_page, "requested_page_end": end_page,
        "model_version": model_version, "language": language, "is_ocr": is_ocr,
        "enable_table": enable_table, "enable_formula": enable_formula,
        "submitted_at": existing.get("submitted_at") if exact_resume and existing else int(time.time()),
        "resume_count": _coerce_int(existing.get("resume_count"), 0) + 1 if exact_resume and existing else 0,
        "segments": planned,
    }
    # Preserve exact-match checkpoints on disk before starting any network calls.
    save_segment_manifest(prefix, manifest, manifest_root)
    for idx, seg_state in enumerate(planned):
        data_id = str(seg_state["data_id"])
        identity = (data_id, _coerce_int(seg_state.get("page_start")), _coerce_int(seg_state.get("page_end")))
        prev = old_segments.get(identity) if exact_resume else None
        if (
            exact_resume and isinstance(prev, dict) and not prev.get("batch_id")
            and str(prev.get("status") or "").lower() in {"pending", "submitting", "processing"}
            and (rec := _matching_segment_state(state_root, data_id=data_id, file_hash=file_hash, parse_options_fingerprint=opt_fp))
        ):
            prev = {**prev, "batch_id": rec["batch_id"], "state_file": str(state_path(str(rec["batch_id"]), state_root)), "status": "submitted"}
            old_segments[identity] = prev
            seg_state.update(prev)
        prev_status = str((prev or {}).get("status") or "").lower()
        prev_batch = str((prev or {}).get("batch_id") or "")
        can_resume = bool(exact_resume and isinstance(prev, dict) and prev_batch and prev_status != "failed")
        prev_result = Path(str(prev["result_dir"])) if isinstance(prev, dict) and prev.get("result_dir") else None
        reusable = next(
            (
                cand for cand in (result_root / data_id, prev_result)
                if cand is not None and _path_is_within(cand, result_root)
                and _valid_mineru_result_identity(cand, file_hash=file_hash, parse_options_fingerprint=opt_fp, data_id=data_id, batch_id=prev_batch)
            ),
            None,
        ) if exact_resume else None
        if can_resume and (prev_status not in COMPLETED_UNIT_STATUSES or reusable is None):
            seg_state.update({
                "status": "processing" if prev_status in COMPLETED_UNIT_STATUSES else str((prev or {}).get("status") or "submitted"),
                "resumed_existing_batch": True, "attempts": max(1, _coerce_int((prev or {}).get("attempts"), 1)),
            })
        elif reusable is not None:
            seg_state.update({
                "status": "skipped_existing_result", "result_dir": str(reusable),
                "attempts": max(1, _coerce_int((prev or {}).get("attempts"), 1)),
            })
            for key in ("error", "last_error", "resumed_existing_batch"):
                seg_state.pop(key, None)
        else:
            seg_state.update({"status": "submitting", "attempts": max(0, _coerce_int((prev or {}).get("attempts"), 0)) + 1})
            for key in _STALE_SEGMENT_KEYS:
                seg_state.pop(key, None)
        save_segment_manifest(prefix, manifest, manifest_root)
        if seg_state.get("status") != "submitting":
            continue
        try:
            state = submit_local_pdf(
                pdf_path, config_path=config_path, state_dir=state_dir,
                data_id=data_id, page_ranges=str(seg_state["page_ranges"]),
                model_version=model_version, language=language, is_ocr=is_ocr,
                enable_table=enable_table, enable_formula=enable_formula,
                file_hash=file_hash, parse_options_fingerprint=opt_fp,
            )
        except Exception as exc:
            seg_state.update({"status": "failed", "error": str(exc)})
            save_segment_manifest(prefix, manifest, manifest_root)
            has_checkpoint = any(
                isinstance(it, dict) and (
                    (str(it.get("batch_id") or "").strip() and str(it.get("status") or "").lower() != "failed")
                    or (str(it.get("result_dir") or "").strip() and str(it.get("status") or "").lower() in COMPLETED_UNIT_STATUSES)
                )
                for it in planned[: idx + 1]
            )
            is_mineru = isinstance(exc, MinerUError)
            raise MinerUError(
                str(exc), retry_with_new_task=bool(is_mineru and exc.retry_with_new_task),
                allow_parser_fallback=bool(is_mineru and exc.allow_parser_fallback and not has_checkpoint),
            ) from exc
        seg_state.update({
            "status": "submitted", "batch_id": state["batch_id"],
            "state_file": str(state_path(str(state["batch_id"]), state_root)),
        })
        seg_state.pop("error", None)
        save_segment_manifest(prefix, manifest, manifest_root)
    save_segment_manifest(prefix, manifest, manifest_root)
    return manifest


def _record_checked_status(key: str, result: Dict[str, object], state_dir: Path) -> Dict[str, object]:
    state = load_state(key, state_dir)
    state.update({"last_status": result.get("data", {}), "checked_at": int(time.time())})
    save_state(key, state, state_dir)
    return result


def get_batch_status(
    batch_id: str, *, config_path: Path = DEFAULT_MINERU_CONFIG_PATH,
    state_dir: Path = DEFAULT_MINERU_STATE_DIR,
) -> Dict[str, object]:
    """Fetch and persist the latest precision-API status for ``batch_id``."""
    return _record_checked_status(batch_id, MinerUClient(load_mineru_config(config_path)).batch_status(batch_id), Path(state_dir))


def download_done_results(
    batch_id: str, *, config_path: Path = DEFAULT_MINERU_CONFIG_PATH,
    state_dir: Path = DEFAULT_MINERU_STATE_DIR, result_dir: Path = DEFAULT_MINERU_RESULT_DIR,
) -> List[Path]:
    """Download, extract, validate, and mark all completed results in ``batch_id``."""
    client = MinerUClient(load_mineru_config(config_path))
    extract_results = client.batch_status(batch_id).get("data", {}).get("extract_result") or []
    if isinstance(extract_results, dict):
        extract_results = [extract_results]
    state, downloaded = load_state(batch_id, Path(state_dir)), []
    for item in extract_results:
        if item.get("state") != "done" or not item.get("full_zip_url"):
            continue
        label = safe_data_id(str(item.get("data_id") or item.get("file_name") or batch_id))
        out_dir = Path(result_dir) / label
        zip_path = out_dir / "mineru_result.zip"
        client.download_url(str(item["full_zip_url"]), zip_path)
        extract_zip(zip_path, out_dir)
        if not valid_mineru_result_dir(out_dir):
            raise MinerUError(f"MinerU result is missing a valid content_list.json: {out_dir}")
        atomic_write_json(out_dir / ".mefinder-result-complete.json", {
            "batch_id": batch_id, "data_id": label, "file_hash": state.get("file_hash"),
            "parse_options_fingerprint": state.get("parse_options_fingerprint"), "completed_at": int(time.time()),
        })
        downloaded.append(out_dir)
    if not downloaded:
        raise MinerUError("No completed MinerU result is available for download yet.")
    state["downloaded_result_dirs"] = [str(p) for p in downloaded]
    save_state(batch_id, state, Path(state_dir))
    return downloaded


def submit_agent_pdf(
    pdf_path: Path, *, state_dir: Path = DEFAULT_MINERU_STATE_DIR,
    input_dir: Path = DEFAULT_MINERU_AGENT_INPUT_DIR, data_id: Optional[str] = None,
    page_range: Optional[str] = None, language: str = "ch", is_ocr: bool = True,
    enable_table: bool = True, enable_formula: bool = True, api_base: str = DEFAULT_MINERU_API_BASE,
) -> Dict[str, object]:
    """Prepare and submit a PDF (up to 20 pages / 10 MB) to the Agent v1 API."""
    pdf_path = _require_pdf(pdf_path)
    data_id = data_id or safe_data_id(f"{pdf_path.stem}-{page_range or 'all'}")
    upload_path, prepared = prepare_agent_pdf_input(pdf_path, Path(input_dir), data_id, page_range)
    client, api_page_range = MinerUAgentClient(api_base=api_base), None if prepared["split_pdf"] else page_range
    response = client.create_file_task(
        file_name=upload_path.name, language=language, page_range=api_page_range,
        is_ocr=is_ocr, enable_table=enable_table, enable_formula=enable_formula,
    )
    task_data = response.get("data") or {}
    if not isinstance(task_data, dict):
        raise MinerUError(f"Unexpected MinerU Agent task response: {response!r}")
    task_id = str(task_data.get("task_id") or task_data.get("id") or "")
    if not task_id:
        raise MinerUError(f"MinerU Agent did not return a task_id: {response!r}")
    state: Dict[str, object] = {
        "api": "agent", "task_id": task_id, "source_pdf_path": str(pdf_path),
        "uploaded_pdf_path": str(upload_path), "uploaded_file_name": upload_path.name,
        "data_id": data_id, "page_range": page_range, "api_page_range": api_page_range,
        "prepared_input": prepared, "language": language, "is_ocr": is_ocr,
        "enable_table": enable_table, "enable_formula": enable_formula,
        "upload_status": client.upload_file(extract_upload_url(task_data), upload_path),
        "submitted_at": int(time.time()),
    }
    save_state(agent_state_key(task_id), state, Path(state_dir))
    return state


def get_agent_task_status(
    task_id: str, *, state_dir: Path = DEFAULT_MINERU_STATE_DIR, api_base: str = DEFAULT_MINERU_API_BASE
) -> Dict[str, object]:
    """Fetch and persist the latest Agent-API status for ``task_id``."""
    return _record_checked_status(agent_state_key(task_id), MinerUAgentClient(api_base=api_base).task_status(task_id), Path(state_dir))


def download_agent_result(
    task_id: str, *, state_dir: Path = DEFAULT_MINERU_STATE_DIR,
    result_dir: Path = DEFAULT_MINERU_AGENT_RESULT_DIR, api_base: str = DEFAULT_MINERU_API_BASE,
) -> Path:
    """Download the completed markdown result for an Agent-API ``task_id``."""
    client = MinerUAgentClient(api_base=api_base)
    result = client.task_status(task_id)
    data = result.get("data") or {}
    if not isinstance(data, dict):
        raise MinerUError(f"Unexpected MinerU Agent status response: {result!r}")
    markdown_url = find_agent_markdown_url(data)
    if not markdown_url:
        state_value = str(data.get("state") or data.get("status") or "").lower()
        raise MinerUError(f"No completed markdown result is available yet. Current state: {state_value or 'unknown'}")
    key = agent_state_key(task_id)
    state = load_state(key, Path(state_dir))
    out_dir = Path(result_dir) / safe_data_id(str(state.get("data_id") or data.get("task_id") or task_id))
    out_path = out_dir / "mineru_agent.md"
    client.download_url(markdown_url, out_path)
    atomic_write_json(out_dir / "agent_status.json", result)
    state.update({"downloaded_markdown": str(out_path), "last_status": data, "downloaded_at": int(time.time())})
    save_state(key, state, Path(state_dir))
    return out_path


def build_page_segments(start_page: int, end_page: int, segment_size: int = 200) -> List[Tuple[int, int]]:
    """Split ``start_page..end_page`` (inclusive) into contiguous chunks of ``segment_size``."""
    return [(cur, min(cur + segment_size - 1, end_page)) for cur in range(start_page, end_page + 1, segment_size)]


def prepare_agent_pdf_input(
    pdf_path: Path, input_dir: Path, data_id: str, page_range: Optional[str]
) -> tuple[Path, Dict[str, object]]:
    """Validate or slice ``pdf_path`` to fit Agent-API page and size limits."""
    if page_range:
        return split_pdf_for_agent(pdf_path, input_dir, data_id, parse_simple_page_range(page_range))
    page_count, size_bytes = get_pdf_page_count(pdf_path), pdf_path.stat().st_size
    if page_count > AGENT_MAX_PAGES:
        raise MinerUError(f"Agent API accepts at most {AGENT_MAX_PAGES} pages. Pass --page-range, for example --page-range 1-20.")
    if size_bytes > AGENT_MAX_BYTES:
        raise MinerUError(f"Agent API accepts files up to 10MB; this file is {size_bytes} bytes. Pass --page-range so the tool can create a smaller local PDF first.")
    return pdf_path, {"split_pdf": False, "original_page_start": 1, "original_page_end": page_count, "page_count": page_count, "size_bytes": size_bytes}


def split_pdf_for_agent(
    pdf_path: Path, input_dir: Path, data_id: str, page_span: tuple[int, int]
) -> tuple[Path, Dict[str, object]]:
    """Extract a 1-based inclusive ``page_span`` into a compressed local PDF."""
    start, end = page_span
    page_count = end - start + 1
    if page_count > AGENT_MAX_PAGES:
        raise MinerUError(f"Agent API accepts at most {AGENT_MAX_PAGES} pages; requested {page_count}.")
    fitz = _import_fitz("split a large PDF")
    input_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{safe_data_id(data_id)}-pages-{start:04d}-{end:04d}"
    output_path = input_dir / f"{stem}.pdf"
    if output_path.exists():
        output_path = input_dir / f"{stem}-{int(time.time())}.pdf"
    src, dst = fitz.open(str(pdf_path)), fitz.open()
    try:
        if end > len(src):
            raise MinerUError(f"Requested page range {start}-{end}, but the PDF has only {len(src)} pages.")
        dst.insert_pdf(src, from_page=start - 1, to_page=end - 1)
        dst.save(str(output_path), garbage=4, deflate=True)
    finally:
        dst.close()
        src.close()
    size_bytes = output_path.stat().st_size
    if size_bytes > AGENT_MAX_BYTES:
        raise MinerUError(f"The split PDF is still over 10MB ({size_bytes} bytes). Try a smaller --page-range, for example 1-10.")
    return output_path, {"split_pdf": True, "original_page_start": start, "original_page_end": end, "page_count": page_count, "size_bytes": size_bytes}


def get_pdf_page_count(pdf_path: Path) -> int:
    """Return total page count of ``pdf_path`` via PyMuPDF."""
    doc = _import_fitz("check PDF page count").open(str(pdf_path))
    try:
        return len(doc)
    finally:
        doc.close()


def parse_simple_page_range(value: Optional[str]) -> tuple[int, int]:
    """Parse ``"N"`` or ``"start-end"`` into a validated 1-based inclusive tuple."""
    if not value:
        raise MinerUError("Empty page range.")
    text = value.strip()
    if match := re.fullmatch(r"(\d+)\s*-\s*(\d+)", text):
        start, end = int(match.group(1)), int(match.group(2))
    elif re.fullmatch(r"\d+", text):
        start = end = int(text)
    else:
        raise MinerUError("Agent page range must be a simple range like 1-20.")
    if start < 1 or end < start:
        raise MinerUError(f"Invalid page range: {value}")
    return start, end


def find_agent_markdown_url(data: Dict[str, object]) -> Optional[str]:
    """Find the completed markdown download URL inside an Agent status payload."""
    for key in ("markdown_url", "md_url", "result_url", "download_url", "full_md_url"):
        if value := data.get(key):
            return str(value)
    result = data.get("result")
    return find_agent_markdown_url(result) if isinstance(result, dict) else None


def agent_state_key(task_id: str) -> str:
    return f"agent-{safe_data_id(task_id)}"


def _coerce_int(value: object, default: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _identity_matches(record: Dict[str, object], data_id: str, file_hash: str, opt_fp: str) -> bool:
    return (
        str(record.get("data_id") or "") == data_id
        and str(record.get("file_hash") or "") == file_hash
        and str(record.get("parse_options_fingerprint") or "") == opt_fp
    )


def _mineru_segment_identity(segment: Dict[str, object]) -> Optional[Tuple[str, int, int]]:
    data_id = str(segment.get("data_id") or "").strip()
    start, end = _coerce_int(segment.get("page_start"), -1), _coerce_int(segment.get("page_end"), -1)
    if start < 1 or end < start:
        if match := re.fullmatch(r"(\d+)\s*-\s*(\d+)", str(segment.get("page_ranges") or "").strip()):
            start, end = int(match.group(1)), int(match.group(2))
    return (data_id, start, end) if data_id and 1 <= start <= end else None


def _path_is_within(candidate: Path, root: Path) -> bool:
    try:
        resolved_candidate, resolved_root = Path(candidate).resolve(), Path(root).resolve()
    except (OSError, RuntimeError):
        return False
    return resolved_candidate == resolved_root or resolved_root in resolved_candidate.parents


def _matching_segment_state(
    state_dir: Path, *, data_id: str, file_hash: str, parse_options_fingerprint: str
) -> Optional[Dict[str, object]]:
    try:
        paths = list(Path(state_dir).glob("*.json"))
    except OSError:
        return None
    matches: List[Dict[str, object]] = []
    for path in paths:
        try:
            state = load_json_object(path)
        except ResumeManifestError:
            continue
        if state and state.get("batch_id") and _identity_matches(state, data_id, file_hash, parse_options_fingerprint):
            matches.append(state)
    return max(matches, key=lambda item: _coerce_int(item.get("submitted_at"), 0)) if matches else None


def segment_manifest_path(prefix: str, manifest_dir: Path) -> Path:
    return Path(manifest_dir) / f"segments-{safe_data_id(prefix)}.json"


def load_segment_manifest(
    prefix: str, manifest_dir: Path, *, quarantine_corrupt: bool = False
) -> Optional[Dict[str, object]]:
    """Load and validate a segment resume manifest, optionally quarantining corrupt files."""
    path = segment_manifest_path(prefix, manifest_dir)
    try:
        manifest = load_json_object(path)
        if manifest is None:
            return None
        raw_segments = manifest.get("segments")
        if raw_segments is not None and (
            not isinstance(raw_segments, list) or any(not isinstance(i, dict) for i in raw_segments)
        ):
            raise ResumeManifestError(f"断点清单的 segments 结构损坏：{path}")
        return manifest
    except ResumeManifestError:
        if not quarantine_corrupt:
            raise
        quarantine_corrupt_manifest(path)
        return None


def _valid_mineru_result_identity(
    result_dir: Path, *, file_hash: str, parse_options_fingerprint: str, data_id: str, batch_id: str = ""
) -> bool:
    if not valid_mineru_result_dir(result_dir):
        return False
    try:
        marker = load_json_object(Path(result_dir) / ".mefinder-result-complete.json")
    except ResumeManifestError:
        return False
    return bool(
        marker and _identity_matches(marker, data_id, file_hash, parse_options_fingerprint)
        and (not batch_id or str(marker.get("batch_id") or "") == batch_id)
    )


def valid_mineru_result_dir(result_dir: Path) -> bool:
    """Return True only when ``result_dir`` holds a valid JSON list ``content_list.json``."""
    result_dir = Path(result_dir)
    if not result_dir.is_dir():
        return False
    candidates = sorted(result_dir.glob("*_content_list.json"))
    if (direct := result_dir / "content_list.json").is_file():
        candidates.append(direct)
    for candidate in candidates:
        try:
            if isinstance(json.loads(candidate.read_text(encoding="utf-8-sig")), list):
                return True
        except (OSError, json.JSONDecodeError):
            continue
    return False


def save_segment_manifest(prefix: str, manifest: Dict[str, object], manifest_dir: Path) -> Path:
    path = segment_manifest_path(prefix, manifest_dir)
    manifest["manifest_path"] = str(path)
    refresh_manifest_progress(manifest)
    atomic_write_json(path, manifest)
    return path


def save_state(batch_id: str, state: Dict[str, object], state_dir: Path) -> None:
    atomic_write_json(state_path(batch_id, state_dir), state)


def load_state(batch_id: str, state_dir: Path) -> Dict[str, object]:
    path = state_path(batch_id, state_dir)
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {"batch_id": batch_id}


def state_path(task_id: str, state_dir: Path) -> Path:
    """Return a contained state path for a server-supplied task identifier."""
    value = str(task_id or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}", value):
        raise MinerUError("MinerU returned an unsafe task identifier.")
    return Path(state_dir) / f"{value}.json"


def extract_zip(zip_path: Path, output_dir: Path) -> None:
    """Extract ``zip_path`` into ``output_dir``, rejecting path traversal entries."""
    output_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            if not _path_is_within(output_dir / member.filename, output_dir):
                raise MinerUError(f"Unsafe zip member: {member.filename}")
            archive.extract(member, output_dir)


def extract_upload_url(value: object) -> str:
    """Extract an upload URL from either a string or dict response entry."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("file_url", "upload_url", "url"):
            if value.get(key):
                return str(value[key])
    raise MinerUError(f"Unexpected MinerU upload URL format: {value!r}")


def safe_data_id(value: str) -> str:
    """Sanitize a string into a safe ASCII identifier (max 120 chars)."""
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip("-._")
    return cleaned[:120] or f"mineru-{int(time.time())}"
