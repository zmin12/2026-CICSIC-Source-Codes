import hashlib
import io
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError
from cryptography.fernet import Fernet, InvalidToken


ALLOWED_FORMATS = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
    "WEBP": ("webp", "image/webp"),
}


class LocalOCRStorage:
    def __init__(
        self,
        base_dir: str | Path,
        max_bytes: int,
        max_pixels: int = 20_000_000,
        encryption_key: str | None = None,
        require_encryption: bool = False,
    ):
        self.base_dir = Path(base_dir).resolve()
        self.max_bytes = max_bytes
        self.max_pixels = max_pixels
        self.require_encryption = require_encryption
        try:
            self.cipher = (
                Fernet(encryption_key.encode("utf-8")) if encryption_key else None
            )
        except (ValueError, TypeError):
            raise RuntimeError("OCR_STORAGE_KEY不是有效的Fernet密钥")

    def validate(self, content: bytes):
        if not content:
            raise HTTPException(status_code=422, detail="图片不能为空")
        if len(content) > self.max_bytes:
            raise HTTPException(status_code=413, detail="图片超过大小限制")
        try:
            with Image.open(io.BytesIO(content)) as image:
                width, height = image.size
                if width * height > self.max_pixels:
                    raise HTTPException(
                        status_code=413,
                        detail="图片像素尺寸超过限制",
                    )
                image.verify()
                image_format = image.format
        except HTTPException:
            raise
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
            raise HTTPException(status_code=422, detail="文件不是有效图片")
        if image_format not in ALLOWED_FORMATS:
            raise HTTPException(status_code=415, detail="只支持JPEG、PNG和WEBP")
        extension, content_type = ALLOWED_FORMATS[image_format]
        return extension, content_type

    def save(self, content: bytes):
        extension, content_type = self.validate(content)
        if self.require_encryption and self.cipher is None:
            raise HTTPException(
                status_code=503,
                detail="OCR图片加密密钥未配置，已拒绝保存敏感图片",
            )
        now = datetime.now()
        suffix = f".{extension}.enc" if self.cipher else f".{extension}"
        relative = Path(str(now.year), f"{now.month:02d}", f"{uuid.uuid4().hex}{suffix}")
        target = (self.base_dir / relative).resolve()
        if not target.is_relative_to(self.base_dir):
            raise RuntimeError("非法存储路径")
        target.parent.mkdir(parents=True, exist_ok=True)
        stored_content = self.cipher.encrypt(content) if self.cipher else content
        target.write_bytes(stored_content)
        return {
            "file_key": relative.as_posix(),
            "path": target,
            "content_type": content_type,
            "size": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }

    def path_for(self, file_key: str) -> Path:
        path = (self.base_dir / file_key).resolve()
        if not path.is_relative_to(self.base_dir):
            raise RuntimeError("非法存储路径")
        return path

    def read(self, file_key: str) -> bytes:
        path = self.path_for(file_key)
        if not path.exists() or not path.is_file():
            raise HTTPException(status_code=404, detail="OCR原图不存在")
        stored = path.read_bytes()
        if not file_key.endswith(".enc"):
            return stored
        if self.cipher is None:
            raise HTTPException(status_code=503, detail="OCR图片解密密钥不可用")
        try:
            return self.cipher.decrypt(stored)
        except InvalidToken as exc:
            raise HTTPException(status_code=503, detail="OCR图片解密失败") from exc

    @contextmanager
    def materialize(self, file_key: str):
        path = self.path_for(file_key)
        if not file_key.endswith(".enc"):
            yield path
            return
        if self.cipher is None:
            raise HTTPException(status_code=503, detail="OCR图片解密密钥不可用")
        try:
            content = self.cipher.decrypt(path.read_bytes())
        except InvalidToken as exc:
            raise HTTPException(status_code=503, detail="OCR图片解密失败") from exc
        original_suffix = Path(file_key[:-4]).suffix
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                suffix=original_suffix, delete=False
            ) as temp_file:
                temp_file.write(content)
                temp_path = Path(temp_file.name)
            yield temp_path
        finally:
            if temp_path and temp_path.exists():
                temp_path.unlink()

    def delete(self, file_key: str):
        path = self.path_for(file_key)
        if path.exists() and path.is_file():
            path.unlink()
