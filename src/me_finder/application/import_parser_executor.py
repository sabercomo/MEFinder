"""Parser-route execution for durable document import jobs."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, Mapping, Optional, Protocol

from ..errors import UserFacingError
from ..parsers.mineru_api import MinerUError
from ..parsers.paddleocr_local import PADDLE_PROVIDER_ID, PADDLE_PROVIDER_NAME
from ..parsers.local_ocr_settings import (
    LocalOCRCancelled,
    LocalOCRError,
    local_ocr_available,
)
from ..parsers.vision_api import (
    VisionAPIError,
    resolve_vision_config_path,
    vision_config_summary,
)
from .import_job_store import ImportJobCancelled, Job


Parser = Callable[..., object]


class ImportParserJobPort(Protocol):
    """Job-state operations required while executing one parser route."""

    def job_status(self, job_id: str) -> Optional[Job]:
        ...

    def update_import_job(self, job_id: str, **updates: object) -> None:
        ...

    def progress_import_job(
        self,
        job_id: str,
        update: Dict[str, object],
    ) -> None:
        ...

    def switch_import_job_route(
        self,
        job_id: str,
        *,
        parse_route: str,
        force_mineru: bool,
        vision_provider_id: Optional[str],
        provider_name: Optional[str],
        vision_model: Optional[str] = None,
    ) -> None:
        ...


class ImportParserExecutor:
    """Run the selected parser and apply the configured fallback policy."""

    def __init__(
        self,
        root: Path,
        *,
        parse_with_mineru: Parser,
        parse_with_provider: Parser,
        parse_with_local_ocr: Optional[Parser] = None,
        local_ocr_is_available: Callable[[Path], bool] = local_ocr_available,
    ) -> None:
        self._root = Path(root)
        self._parse_with_mineru = parse_with_mineru
        self._parse_with_provider = parse_with_provider
        self._parse_with_local_ocr = parse_with_local_ocr
        self._local_ocr_is_available = local_ocr_is_available

    def execute(
        self,
        job_id: str,
        target: Path,
        source_file_id: str,
        profile: Mapping[str, object],
        is_pdf: bool,
        force_mineru: bool = False,
        vision_provider_id: Optional[str] = None,
        *,
        jobs: ImportParserJobPort,
        vision_model: Optional[str] = None,
    ) -> bool:
        """Return true after parsing, or false after recording a parser failure."""

        use_paddle = bool(is_pdf and vision_provider_id == PADDLE_PROVIDER_ID)
        use_vision = bool(is_pdf and vision_provider_id and not use_paddle)
        try:
            if use_paddle:
                jobs.update_import_job(
                    job_id, phase="local_ocr_processing", parse_route="local_ocr",
                    provider_id=PADDLE_PROVIDER_ID, provider_name=PADDLE_PROVIDER_NAME,
                    message="正在使用本地 PaddleOCR 解析 PDF…",
                )
                self._parse_with_provider(
                    self._root, target, source_file_id, PADDLE_PROVIDER_ID,
                    on_progress=lambda update: jobs.progress_import_job(job_id, update),
                    cancel_requested=lambda: (jobs.job_status(job_id) or {}).get("status") == "cancelling",
                )
                return True
            use_local_ocr = bool(
                is_pdf
                and not use_vision
                and not force_mineru
                and str(profile.get("detected_pdf_type")) != "native_text"
                and self._parse_with_local_ocr is not None
                and self._local_ocr_is_available(self._root)
            )
            local_only = bool(
                is_pdf and not vision_provider_id and not force_mineru and profile.get("native_text_needs_local_ocr")
            )
            if local_only and not use_local_ocr:
                raise UserFacingError("清理后 PDF 正文仍有乱码，请启用本地 OCR 后重试。")
            use_mineru = is_pdf and not use_vision and (
                force_mineru
                or str(profile.get("detected_pdf_type")) != "native_text"
            )
            use_local_mineru = bool(
                use_mineru
                and (
                    profile.get("mineru_local") is True
                    or profile.get("mineru_local_retry") is True
                )
            )
            if use_vision:
                job = jobs.job_status(job_id)
                provider_name = str(
                    (job or {}).get("provider_name") or "自定义 API"
                )
                jobs.update_import_job(
                    job_id,
                    phase="vision_processing",
                    message=f"正在使用 {provider_name} 逐页解析 PDF…",
                    parse_route="vision",
                )
                self._parse_with_provider(
                    self._root,
                    target,
                    source_file_id,
                    str(vision_provider_id),
                    **({"model_override": vision_model} if vision_model is not None else {}),
                    on_progress=lambda update: jobs.progress_import_job(
                        job_id,
                        update,
                    ),
                )
            elif use_local_ocr:
                succeeded = self._execute_local_ocr(
                    job_id,
                    target,
                    source_file_id,
                    allow_mineru_fallback=not local_only,
                    jobs=jobs,
                )
                if not succeeded:
                    return False
            elif use_mineru:
                succeeded = self._execute_mineru(
                    job_id,
                    target,
                    source_file_id,
                    force_mineru=force_mineru,
                    use_local_mineru=use_local_mineru,
                    jobs=jobs,
                )
                if not succeeded:
                    return False
            else:
                jobs.update_import_job(
                    job_id,
                    phase="text_parsing",
                    message="原生文本，使用快速解析，正在建立索引…",
                    parse_route="native",
                )
            return True
        except ImportJobCancelled:
            raise
        except LocalOCRCancelled as exc:
            raise ImportJobCancelled(str(exc)) from exc
        except Exception as exc:
            if use_vision:
                self._record_vision_failure(
                    job_id,
                    vision_provider_id=vision_provider_id,
                    exc=exc,
                    jobs=jobs,
                )
                return False
            jobs.update_import_job(
                job_id,
                status="failed",
                phase="failed",
                message=str(exc),
                vision_failed=False,
                mineru_failed=False,
                mineru_interrupted=False,
                can_retry_with_provider=False,
                retry_provider_id=None,
                retry_provider_name=None,
                needs_provider_config=False,
            )
            return False

    def _execute_local_ocr(
        self,
        job_id: str,
        target: Path,
        source_file_id: str,
        *,
        allow_mineru_fallback: bool = True,
        jobs: ImportParserJobPort,
    ) -> bool:
        jobs.update_import_job(
            job_id,
            phase="local_ocr_processing",
            message="正在使用本地 OCR 识别页图…",
            parse_route="local_ocr",
        )
        assert self._parse_with_local_ocr is not None
        try:
            self._parse_with_local_ocr(
                self._root,
                target,
                source_file_id,
                on_progress=lambda update: jobs.progress_import_job(
                    job_id,
                    update,
                ),
                cancel_requested=lambda: str(
                    (jobs.job_status(job_id) or {}).get("status") or ""
                )
                == "cancelling",
            )
            return True
        except LocalOCRCancelled as exc:
            raise ImportJobCancelled(str(exc)) from exc
        except LocalOCRError as exc:
            local_error = str(exc)
        if not allow_mineru_fallback:
            jobs.update_import_job(
                job_id, status="failed", phase="failed", message=f"本地 OCR 失败：{local_error}",
                local_ocr_failed=True, local_ocr_error=local_error,
            )
            return False
        succeeded = self._execute_mineru(
            job_id,
            target,
            source_file_id,
            force_mineru=False,
            use_local_mineru=False,
            jobs=jobs,
        )
        if succeeded:
            jobs.update_import_job(
                job_id,
                local_ocr_failed=True,
                fallback_used=True,
                local_ocr_error=local_error,
            )
            return True
        job = jobs.job_status(job_id) or {}
        jobs.update_import_job(
            job_id,
            message=(
                f"本地 OCR 失败：{local_error}；"
                f"{job.get('message') or '后续解析也未完成。'}"
            ),
            local_ocr_failed=True,
            local_ocr_error=local_error,
        )
        return False

    def _execute_mineru(
        self,
        job_id: str,
        target: Path,
        source_file_id: str,
        *,
        force_mineru: bool,
        use_local_mineru: bool,
        jobs: ImportParserJobPort,
    ) -> bool:
        message = (
            "正在将 PDF 提交到本地 MinerU…"
            if use_local_mineru
            else
            "已选择 MinerU 在线解析，正在上传 PDF…"
            if force_mineru
            else "文本层不可靠，正在自动提交 MinerU…"
        )
        jobs.update_import_job(
            job_id,
            phase="mineru_submitting",
            message=message,
            parse_route="mineru",
            provider_id="mineru-local" if use_local_mineru else None,
            provider_name="本地 MinerU" if use_local_mineru else None,
        )
        try:
            options = {
                "on_progress": lambda update: jobs.progress_import_job(
                    job_id,
                    update,
                )
            }
            if use_local_mineru:
                options["use_local"] = True
            self._parse_with_mineru(
                self._root, target, source_file_id, **options
            )
        except ImportJobCancelled:
            raise
        except Exception as exc:
            if use_local_mineru:
                return self._handle_local_mineru_failure(
                    job_id,
                    exc=exc,
                    jobs=jobs,
                )
            return self._handle_mineru_failure(
                job_id,
                target,
                source_file_id,
                exc=exc,
                jobs=jobs,
            )
        return True

    def _handle_local_mineru_failure(
        self,
        job_id: str,
        *,
        exc: Exception,
        jobs: ImportParserJobPort,
    ) -> bool:
        try:
            summary = vision_config_summary(
                resolve_vision_config_path(self._root)
            )
        except VisionAPIError:
            summary = {"providers": []}
        providers = self._configured_providers(summary)
        fallback = providers[0] if providers else None
        jobs.update_import_job(
            job_id,
            status="failed",
            phase="failed",
            message=f"本地 MinerU 解析失败：{exc}",
            provider_id="mineru-local",
            provider_name="本地 MinerU",
            mineru_failed=True,
            mineru_interrupted=False,
            can_retry_with_provider=bool(fallback),
            retry_provider_id=(fallback.get("id") if fallback else None),
            retry_provider_name=(fallback.get("name") if fallback else None),
            needs_provider_config=not bool(fallback),
            original_error=str(exc),
        )
        return False

    def _handle_mineru_failure(
        self,
        job_id: str,
        target: Path,
        source_file_id: str,
        *,
        exc: Exception,
        jobs: ImportParserJobPort,
    ) -> bool:
        transient = not isinstance(exc, MinerUError) or not exc.allow_parser_fallback
        try:
            summary = vision_config_summary(
                resolve_vision_config_path(self._root)
            )
        except VisionAPIError:
            summary = {
                "providers": [],
                "default_provider_id": None,
                "auto_fallback_from_mineru": False,
            }
        providers = self._configured_providers(summary)
        fallback = providers[0] if providers else None
        pinned_model = None
        explicit = bool(summary.get("fallback_binding_provider_id"))
        if explicit:
            pinned_model = str(summary.get("fallback_model") or "") or None
            pinned = next((p for p in summary.get("providers", [])
                           if p.get("id") == summary.get("fallback_provider_id") and p.get("enabled")), None)
            if summary.get("auto_fallback_from_mineru") and pinned and pinned_model:
                providers = [pinned]
                fallback = pinned
            else:
                pinned_model = None
        auto_fallback = bool(
            summary.get("auto_fallback_from_mineru") and fallback
            and (not explicit or pinned_model)
        )
        if not auto_fallback:
            if transient:
                jobs.update_import_job(
                    job_id,
                    status="failed",
                    phase="failed",
                    can_resume=True,
                    message=(
                        f"MinerU 任务暂时中断：{exc}。"
                        "断点已保存，点「继续导入」复用断点、"
                        "不额外计费；不会自动改用其他付费接口，"
                        "如已配置可手动改用"
                        "（放弃断点、从头解析）。"
                    ),
                    mineru_interrupted=True,
                    mineru_failed=False,
                    can_retry_with_provider=bool(fallback),
                    retry_provider_id=(fallback.get("id") if fallback else None),
                    retry_provider_name=(
                        fallback.get("name") if fallback else None
                    ),
                    needs_provider_config=False,
                    original_error=str(exc),
                )
                return False
            message = f"MinerU 解析失败：{exc}"
            if fallback:
                fallback_display_name = fallback.get("name") or "自定义 API"
                message += (
                    f"。可手动改用 {fallback_display_name}；"
                    "也可在设置中开启失败后自动切换。"
                )
            else:
                message += "。可在「设置 → 解析接口」配置自定义 API 后自行切换。"
            jobs.update_import_job(
                job_id,
                status="failed",
                phase="failed",
                message=message,
                can_resume=False,
                mineru_failed=True,
                can_retry_with_provider=bool(fallback),
                retry_provider_id=(fallback.get("id") if fallback else None),
                retry_provider_name=(fallback.get("name") if fallback else None),
                needs_provider_config=not bool(fallback),
                mineru_interrupted=False,
                original_error=str(exc),
            )
            return False

        for position, fallback in enumerate(providers):
            fallback_id = str(fallback.get("id"))
            fallback_name = str(fallback.get("name") or "自定义 API")
            switch_reason = "任务暂时中断" if transient else "解析失败"
            jobs.switch_import_job_route(
                job_id,
                parse_route="vision",
                force_mineru=False,
                vision_provider_id=fallback_id,
                provider_name=fallback_name,
                **({"vision_model": pinned_model} if pinned_model is not None else {}),
            )
            jobs.update_import_job(
                job_id,
                phase="vision_processing",
                message=(
                    f"MinerU {switch_reason}，已按设置自动切换到 "
                    f"{fallback_name}…"
                ),
                parse_route="vision",
                provider_id=fallback_id,
                provider_name=fallback_name,
                mineru_failed=True,
                mineru_interrupted=False,
                fallback_used=True,
                original_error=str(exc),
            )
            try:
                self._parse_with_provider(
                    self._root,
                    target,
                    source_file_id,
                    fallback_id,
                    **({"model_override": pinned_model} if pinned_model is not None else {}),
                    on_progress=lambda update: jobs.progress_import_job(
                        job_id,
                        update,
                    ),
                )
            except ImportJobCancelled:
                raise
            except Exception as fallback_exc:
                if position + 1 < len(providers) and not getattr(fallback_exc, "stop_document", False):
                    continue
                jobs.update_import_job(
                    job_id,
                    status="failed",
                    phase="failed",
                    message=(
                        f"MinerU {switch_reason}；自动切换到 "
                        f"{fallback_name} 后仍失败：{fallback_exc}"
                    ),
                    fallback_error=str(fallback_exc),
                    vision_failed=True,
                    can_retry_with_provider=True,
                    retry_provider_id=fallback_id,
                    retry_provider_name=fallback_name,
                    needs_provider_config=False,
                )
                return False
            return True
        return False

    def _record_vision_failure(
        self,
        job_id: str,
        *,
        vision_provider_id: Optional[str],
        exc: Exception,
        jobs: ImportParserJobPort,
    ) -> None:
        try:
            summary = vision_config_summary(
                resolve_vision_config_path(self._root)
            )
        except (OSError, ValueError, VisionAPIError):
            summary = {"providers": []}
        providers = self._configured_providers(summary)
        current_provider_id = str(vision_provider_id or "")
        retry_provider = next(
            (
                item
                for item in providers
                if str(item.get("id") or "") != current_provider_id
            ),
            providers[0] if providers else None,
        )
        jobs.update_import_job(
            job_id,
            status="failed",
            phase="failed",
            message=str(exc),
            vision_failed=True,
            mineru_failed=False,
            mineru_interrupted=False,
            can_retry_with_provider=bool(retry_provider),
            retry_provider_id=(
                retry_provider.get("id") if retry_provider else None
            ),
            retry_provider_name=(
                retry_provider.get("name") if retry_provider else None
            ),
            needs_provider_config=not bool(retry_provider),
            original_error=str(exc),
        )

    @staticmethod
    def _configured_providers(
        summary: Mapping[str, object],
    ) -> list[Mapping[str, object]]:
        preferred = str(
            summary.get("selected_provider_id")
            or summary.get("default_provider_id")
            or ""
        ).strip()
        configured = [
            item
            for item in summary.get("providers", [])
            if isinstance(item, dict)
            and item.get("enabled")
            and item.get("configured")
        ]
        if not preferred:
            return configured
        return sorted(
            configured,
            key=lambda item: str(item.get("id") or "") != preferred,
        )
