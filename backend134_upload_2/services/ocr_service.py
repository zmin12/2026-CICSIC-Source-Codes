import logging
from datetime import time as time_type, timedelta
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from core.clock import local_now
from core.config import settings
from models.ocr import OCRDraft
from services.medicine_service import MedicineService
from services.ocr_extractor import PrescriptionDraftExtractor
from services.ocr_provider import OCRProviderUnavailable, build_ocr_provider
from services.ocr_storage import LocalOCRStorage
from services.relationship_service import RelationshipService
from services.task_cache_service import TaskCacheService


logger = logging.getLogger(__name__)


class OCRService:
    def __init__(self, provider=None, storage=None, extractor=None):
        self.provider = provider or build_ocr_provider(settings.ocr_provider)
        self.storage = storage or LocalOCRStorage(
            settings.ocr_upload_dir,
            settings.ocr_max_file_bytes,
            max_pixels=settings.ocr_max_pixels,
            encryption_key=settings.ocr_storage_key,
            require_encryption=settings.ocr_require_encryption,
        )
        self.extractor = extractor or PrescriptionDraftExtractor()

    @staticmethod
    def _target_elder(db, current_user: dict, elder_id: int | None):
        target = elder_id if elder_id is not None else current_user["id"]
        if not RelationshipService.has_permission(
            db,
            current_user,
            target,
            "view_ocr",
        ):
            raise HTTPException(status_code=403, detail="无权为该老人上传处方")
        return target

    @staticmethod
    def _check_access(db, draft, current_user):
        if current_user["id"] == draft.elder_id:
            return
        if (
            current_user["id"] == draft.created_by
            and RelationshipService.has_permission(
                db,
                current_user,
                draft.elder_id,
                "view_ocr",
            )
        ):
            return
        raise HTTPException(status_code=403, detail="无权访问该OCR草稿")

    def create(
        self,
        db,
        current_user,
        elder_id,
        original_filename,
        content,
        consent,
    ):
        if not consent:
            raise HTTPException(
                status_code=422,
                detail="必须单独同意处理处方中的医疗健康信息",
            )
        target_elder = self._target_elder(db, current_user, elder_id)
        stored = self.storage.save(content)
        draft = OCRDraft(
            created_by=current_user["id"],
            elder_id=target_elder,
            original_filename=Path(original_filename or "upload").name[:255],
            content_type=stored["content_type"],
            file_key=stored["file_key"],
            file_sha256=stored["sha256"],
            file_size=stored["size"],
            provider=self.provider.name,
            status="processing",
            consent_at=local_now(),
        )
        try:
            db.add(draft)
            db.commit()
            db.refresh(draft)
        except Exception:
            db.rollback()
            self.storage.delete(stored["file_key"])
            raise
        return self.process(db, draft, current_user)

    def process(self, db, draft, current_user):
        self._check_access(db, draft, current_user)
        draft.status = "processing"
        draft.error_message = None
        draft.updated_at = local_now()
        db.commit()
        try:
            with self.storage.materialize(draft.file_key) as image_path:
                result = self.provider.extract(image_path)
            extracted, confidence, warnings = self.extractor.extract(
                result.raw_text, result.average_confidence
            )
            draft.raw_text = result.raw_text
            draft.lines_json = result.lines
            draft.extracted_json = extracted
            draft.confidence_json = confidence
            draft.warnings_json = warnings
            draft.status = "ocr_draft"
        except OCRProviderUnavailable as exc:
            draft.status = "failed"
            draft.error_message = str(exc)
        except Exception:
            logger.exception("OCR provider failed for draft_id=%s", draft.id)
            draft.status = "failed"
            draft.error_message = "OCR处理失败，请检查图片或稍后重试"
        draft.updated_at = local_now()
        db.commit()
        db.refresh(draft)
        return draft

    def retry(self, db, draft_id, current_user):
        draft = self.get(db, draft_id, current_user)
        stale_before = local_now() - timedelta(
            seconds=settings.ocr_processing_timeout_seconds
        )
        retryable = draft.status == "failed" or (
            draft.status == "processing" and draft.updated_at <= stale_before
        )
        if not retryable:
            raise HTTPException(
                status_code=409,
                detail="只有失败或处理超时的OCR草稿可以重试",
            )
        return self.process(db, draft, current_user)

    @staticmethod
    def get(db, draft_id, current_user):
        draft = db.get(OCRDraft, draft_id)
        if not draft:
            raise HTTPException(status_code=404, detail="OCR草稿不存在")
        OCRService._check_access(db, draft, current_user)
        return draft

    @staticmethod
    def get_locked(db, draft_id, current_user):
        draft = (
            db.query(OCRDraft)
            .filter(OCRDraft.id == draft_id)
            .with_for_update()
            .first()
        )
        if not draft:
            raise HTTPException(status_code=404, detail="OCR草稿不存在")
        OCRService._check_access(db, draft, current_user)
        return draft

    @staticmethod
    def list(db, current_user):
        candidates = (
            db.query(OCRDraft)
            .filter(
                or_(
                    OCRDraft.created_by == current_user["id"],
                    OCRDraft.elder_id == current_user["id"],
                )
            )
            .order_by(OCRDraft.created_at.desc())
            .all()
        )
        allowed = []
        for draft in candidates:
            try:
                OCRService._check_access(db, draft, current_user)
                allowed.append(draft)
            except HTTPException as exc:
                if exc.status_code != 403:
                    raise
        return allowed

    @classmethod
    def correct(cls, db, draft_id, data, current_user):
        draft = cls.get_locked(db, draft_id, current_user)
        if draft.status not in {"ocr_draft", "user_corrected"}:
            raise HTTPException(status_code=409, detail="当前状态不能修改识别结果")
        corrected = dict(draft.extracted_json or {})
        corrected.update(data.model_dump(exclude_unset=True, mode="json"))
        draft.extracted_json = corrected
        draft.status = "user_corrected"
        draft.updated_at = local_now()
        db.commit()
        db.refresh(draft)
        return draft

    @classmethod
    def confirm(cls, db, draft_id, data, current_user):
        draft = cls.get_locked(db, draft_id, current_user)
        if draft.status not in {"ocr_draft", "user_corrected"}:
            raise HTTPException(status_code=409, detail="当前状态不能确认")
        if not data.acknowledge_source_checked:
            raise HTTPException(status_code=422, detail="必须确认已对照原始图片")
        if not data.acknowledge_not_medical_advice:
            raise HTTPException(status_code=422, detail="必须确认OCR不构成医疗建议")
        extracted = draft.extracted_json or {}
        if extracted.get("multiple_medicines_detected"):
            raise HTTPException(
                status_code=422,
                detail="一张图片只能确认一个药品，请裁剪后分别上传",
            )
        if not extracted.get("medicine_name"):
            raise HTTPException(status_code=422, detail="药品名称尚未确认")
        times = extracted.get("times") or []
        if not times:
            raise HTTPException(status_code=422, detail="必须先校正并确认明确服药时间")
        frequency = extracted.get("frequency_per_day")
        if frequency is not None and frequency != len(set(times)):
            raise HTTPException(
                status_code=422,
                detail="每日频次与服药时间数量不一致，请先校正草稿",
            )
        draft.status = "user_confirmed"
        draft.confirmed_at = local_now()
        draft.updated_at = local_now()
        db.commit()
        db.refresh(draft)
        return draft

    @classmethod
    def create_plan(cls, db, draft_id, plan_data, current_user):
        draft = cls.get_locked(db, draft_id, current_user)
        if draft.status != "user_confirmed":
            raise HTTPException(status_code=409, detail="OCR草稿尚未由用户确认")
        if draft.plan_id:
            raise HTTPException(status_code=409, detail="该草稿已经创建用药计划")
        extracted = draft.extracted_json or {}
        if extracted.get("multiple_medicines_detected"):
            raise HTTPException(status_code=422, detail="多药图片不能直接创建计划")
        try:
            confirmed_times = sorted(
                {
                    time_type.fromisoformat(value)
                    for value in extracted.get("times", [])
                }
            )
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail="已确认服药时间格式无效")
        if not confirmed_times:
            raise HTTPException(status_code=422, detail="已确认草稿缺少服药时间")

        submitted_times = MedicineService._normalize_times(
            plan_data.time, plan_data.times
        )
        if submitted_times != confirmed_times:
            raise HTTPException(
                status_code=409,
                detail="建计划内容与已确认时间不一致，请先校正并重新确认草稿",
            )
        for field in ("medicine_name", "dosage", "unit", "instructions"):
            submitted = getattr(plan_data, field)
            confirmed = extracted.get(field)
            if submitted is not None and submitted != confirmed:
                raise HTTPException(
                    status_code=409,
                    detail=f"{field} 与已确认草稿不一致，请先校正草稿",
                )

        normalized_data = plan_data.model_copy(
            update={
                "elder_id": draft.elder_id,
                "medicine_name": extracted["medicine_name"],
                "time": None,
                "times": confirmed_times,
                "dosage": extracted.get("dosage"),
                "unit": extracted.get("unit"),
                "instructions": extracted.get("instructions"),
            }
        )
        try:
            result = MedicineService().add_plan(
                db,
                normalized_data,
                current_user,
                commit=False,
                source_ocr_draft_id=draft.id,
            )
            draft.plan_id = result["id"]
            draft.status = "plan_created"
            draft.updated_at = local_now()
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="该OCR草稿已经创建用药计划",
            )
        except Exception:
            db.rollback()
            raise
        TaskCacheService.invalidate(draft.elder_id)
        return draft, result

    def delete(self, db, draft_id, current_user):
        draft = self.get_locked(db, draft_id, current_user)
        file_key = draft.file_key
        previous_status = draft.status
        draft.status = "deleting"
        draft.updated_at = local_now()
        db.commit()
        try:
            self.storage.delete(file_key)
        except Exception:
            logger.exception("Failed to delete OCR file for draft_id=%s", draft.id)
            draft.status = previous_status
            draft.error_message = "原图删除失败，请稍后重试"
            draft.updated_at = local_now()
            db.commit()
            raise HTTPException(status_code=503, detail="原图删除失败，请稍后重试")
        db.delete(draft)
        db.commit()

    def get_image(self, db, draft_id, current_user):
        draft = self.get(db, draft_id, current_user)
        return self.storage.read(draft.file_key), draft.content_type

    @staticmethod
    def serialize(draft):
        return {
            "id": draft.id,
            "created_by": draft.created_by,
            "elder_id": draft.elder_id,
            "original_filename": draft.original_filename,
            "content_type": draft.content_type,
            "file_size": draft.file_size,
            "file_sha256": draft.file_sha256,
            "provider": draft.provider,
            "status": draft.status,
            "raw_text": draft.raw_text,
            "lines": draft.lines_json or [],
            "extracted": draft.extracted_json or {},
            "confidence": draft.confidence_json or {},
            "warnings": draft.warnings_json or [],
            "error_message": draft.error_message,
            "plan_id": draft.plan_id,
            "consent_at": draft.consent_at.isoformat(),
            "confirmed_at": (
                draft.confirmed_at.isoformat() if draft.confirmed_at else None
            ),
            "created_at": draft.created_at.isoformat(),
            "updated_at": draft.updated_at.isoformat(),
        }
