from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from core.config import settings
from core.deps import get_current_user, get_db
from schemas.medicine import MedicinePlanCreate
from schemas.ocr import OCRDraftConfirm, OCRDraftCorrection
from services.ocr_service import OCRService
from utils.response import success


class PrivateJSONResponse(JSONResponse):
    def __init__(
        self,
        content,
        status_code: int = status.HTTP_200_OK,
        headers=None,
        media_type=None,
        background=None,
    ):
        supplied_headers = headers
        headers = {"Cache-Control": "private, no-store"}
        headers.update(supplied_headers or {})
        super().__init__(
            content=content,
            status_code=status_code,
            headers=headers,
            media_type=media_type,
            background=background,
        )


router = APIRouter(
    prefix="/ocr",
    tags=["OCR用药草稿"],
    default_response_class=PrivateJSONResponse,
)
default_ocr_service = OCRService()


def get_ocr_service():
    return default_ocr_service


@router.post(
    "/drafts",
    status_code=status.HTTP_201_CREATED,
    summary="上传图片并创建 OCR 草稿",
)
async def upload_draft(
    file: UploadFile = File(...),
    consent: bool = Form(...),
    elder_id: int | None = Form(default=None),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    service: OCRService = Depends(get_ocr_service),
):
    content = await file.read(settings.ocr_max_file_bytes + 1)
    draft = service.create(
        db,
        user,
        elder_id,
        file.filename,
        content,
        consent,
    )
    return success(service.serialize(draft), "OCR草稿已创建")


@router.get("/drafts", summary="查询 OCR 草稿列表")
def list_drafts(
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    service: OCRService = Depends(get_ocr_service),
):
    return success(
        [service.serialize(draft) for draft in service.list(db, user)]
    )


@router.get("/drafts/{draft_id}", summary="查询 OCR 草稿详情")
def get_draft(
    draft_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    service: OCRService = Depends(get_ocr_service),
):
    return success(service.serialize(service.get(db, draft_id, user)))


@router.get(
    "/drafts/{draft_id}/image",
    summary="查看 OCR 草稿原图",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}, "image/png": {}, "image/webp": {}}}},
)
def get_draft_image(
    draft_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    service: OCRService = Depends(get_ocr_service),
):
    content, content_type = service.get_image(db, draft_id, user)
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/drafts/{draft_id}/retry",
    summary="重新识别 OCR 草稿",
)
def retry_draft(
    draft_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    service: OCRService = Depends(get_ocr_service),
):
    draft = service.retry(db, draft_id, user)
    return success(service.serialize(draft), "OCR已重新处理")


@router.put(
    "/drafts/{draft_id}",
    summary="校正 OCR 识别结果",
)
def correct_draft(
    draft_id: int,
    data: OCRDraftCorrection,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    service: OCRService = Depends(get_ocr_service),
):
    draft = service.correct(db, draft_id, data, user)
    return success(service.serialize(draft), "草稿已校正")


@router.post(
    "/drafts/{draft_id}/confirm",
    summary="确认 OCR 草稿内容",
)
def confirm_draft(
    draft_id: int,
    data: OCRDraftConfirm,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    service: OCRService = Depends(get_ocr_service),
):
    draft = service.confirm(db, draft_id, data, user)
    return success(service.serialize(draft), "OCR草稿已由用户确认")


@router.post(
    "/drafts/{draft_id}/plan",
    summary="根据 OCR 草稿创建用药计划",
)
def create_plan_from_draft(
    draft_id: int,
    data: MedicinePlanCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    service: OCRService = Depends(get_ocr_service),
):
    draft, plan = service.create_plan(db, draft_id, data, user)
    return success(
        {"draft": service.serialize(draft), "plan": plan},
        "已根据用户确认内容创建用药计划",
    )


@router.delete(
    "/drafts/{draft_id}",
    summary="删除 OCR 草稿和原图",
)
def delete_draft(
    draft_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    service: OCRService = Depends(get_ocr_service),
):
    service.delete(db, draft_id, user)
    return success(msg="OCR草稿和原始图片已删除")
