from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class OCRProviderUnavailable(RuntimeError):
    pass


@dataclass
class OCRResult:
    raw_text: str
    lines: list[dict]
    average_confidence: float | None


class OCRProvider(Protocol):
    name: str

    def extract(self, image_path: Path) -> OCRResult:
        ...


class CnOCRProvider:
    name = "cnocr"

    def __init__(self):
        self._engine = None

    def _get_engine(self):
        if self._engine is None:
            try:
                from cnocr import CnOcr
            except ImportError as exc:
                raise OCRProviderUnavailable(
                    "CnOCR未安装，请安装 requirements-ocr.txt"
                ) from exc
            self._engine = CnOcr()
        return self._engine

    def extract(self, image_path: Path) -> OCRResult:
        output = self._get_engine().ocr(str(image_path))
        lines = []
        scores = []
        for item in output or []:
            if isinstance(item, dict):
                text = str(item.get("text", "")).strip()
                score = item.get("score")
                position = item.get("position")
                if hasattr(position, "tolist"):
                    position = position.tolist()
            else:
                text = str(item).strip()
                score = None
                position = None
            if not text:
                continue
            normalized_score = float(score) if score is not None else None
            if normalized_score is not None:
                scores.append(normalized_score)
            lines.append(
                {
                    "text": text,
                    "confidence": normalized_score,
                    "position": position,
                }
            )
        raw_text = "\n".join(item["text"] for item in lines)
        average = sum(scores) / len(scores) if scores else None
        return OCRResult(raw_text, lines, average)


def build_ocr_provider(name: str):
    if name == "cnocr":
        return CnOCRProvider()
    raise OCRProviderUnavailable(f"不支持的OCR Provider: {name}")
