from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from app.core.config import get_settings
from app.services.exporter import write_exports
from app.services.storage import export_path, job_root


@dataclass(frozen=True)
class DetectionBox:
    cls: int
    conf: float
    xyxy: tuple[int, int, int, int]


class StatementExtractor:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._table_model: Any | None = None
        self._structure_model: Any | None = None
        self._ocr: Any | None = None

    @property
    def table_model(self) -> Any:
        if self._table_model is None:
            from ultralytics import YOLO

            self._table_model = YOLO(str(self.settings.stage1_model_path))
        return self._table_model

    @property
    def structure_model(self) -> Any:
        if self._structure_model is None:
            from ultralytics import YOLO

            self._structure_model = YOLO(str(self.settings.stage2_model_path))
        return self._structure_model

    @property
    def ocr(self) -> Any:
        if self._ocr is None:
            if self.settings.ocr_backend == "tesseract":
                import pytesseract

                self._ocr = pytesseract
                return self._ocr

            from paddleocr import PaddleOCR

            self._ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
        return self._ocr

    def extract(self, job_id: str, source_path: Path) -> dict[str, Any]:
        pages = self._document_pages(job_id, source_path)
        rows: list[dict[str, str]] = []

        for page_index, page_path in enumerate(pages, start=1):
            page_image = Image.open(page_path).convert("RGB")
            table_boxes = self._predict(page_image, self.table_model, conf=0.35, max_det=3)

            for table_index, table_box in enumerate(table_boxes, start=1):
                table_image = page_image.crop(table_box.xyxy)
                structure_boxes = self._predict(table_image, self.structure_model, conf=0.05, max_det=300)
                rows.extend(self._extract_table_rows(page_index, table_index, table_image, structure_boxes))

        csv_file = export_path(job_id, "csv")
        xlsx_file = export_path(job_id, "xlsx")
        row_count, csv_file, xlsx_file = write_exports(rows, csv_file, xlsx_file)
        return {
            "page_count": len(pages),
            "row_count": row_count,
            "csv_path": str(csv_file),
            "xlsx_path": str(xlsx_file),
        }

    def _document_pages(self, job_id: str, source_path: Path) -> list[Path]:
        pages_dir = job_root(job_id) / "pages"
        pages_dir.mkdir(parents=True, exist_ok=True)

        if source_path.suffix.lower() == ".pdf":
            from pdf2image import convert_from_path

            images = convert_from_path(source_path, dpi=250, fmt="png")
            page_paths: list[Path] = []
            for index, image in enumerate(images, start=1):
                path = pages_dir / f"page-{index:04d}.png"
                image.save(path)
                page_paths.append(path)
            return page_paths

        path = pages_dir / "page-0001.png"
        Image.open(source_path).convert("RGB").save(path)
        return [path]

    def _predict(self, image: Image.Image, model: Any, conf: float, max_det: int) -> list[DetectionBox]:
        result = model.predict(image, conf=conf, max_det=max_det, verbose=False)[0]
        boxes: list[DetectionBox] = []

        for box in result.boxes:
            cls = int(box.cls.item())
            score = float(box.conf.item())
            x1, y1, x2, y2 = [int(round(value)) for value in box.xyxy[0].tolist()]
            if x2 > x1 and y2 > y1:
                boxes.append(DetectionBox(cls=cls, conf=score, xyxy=(x1, y1, x2, y2)))

        return sorted(boxes, key=lambda item: (item.xyxy[1], item.xyxy[0]))

    def _extract_table_rows(
        self,
        page_index: int,
        table_index: int,
        table_image: Image.Image,
        boxes: list[DetectionBox],
    ) -> list[dict[str, str]]:
        width, height = table_image.size
        columns = self._dedupe_boxes(sorted([box.xyxy for box in boxes if box.cls == 0], key=lambda box: box[0]), axis="x")
        rows = self._dedupe_boxes(sorted([box.xyxy for box in boxes if box.cls == 1], key=lambda box: box[1]), axis="y")

        if not rows:
            return []
        if not columns:
            columns = [(0, 0, width, height)]

        extracted: list[dict[str, str]] = []
        for row_number, row_box in enumerate(rows, start=1):
            row_data: dict[str, str] = {
                "page": str(page_index),
                "table": str(table_index),
                "row": str(row_number),
            }
            for column_number, column_box in enumerate(columns, start=1):
                cell = self._intersection(row_box, column_box)
                row_data[f"column_{column_number}"] = self._ocr_cell(table_image, cell) if cell else ""
            extracted.append(row_data)

        return extracted

    def _ocr_cell(self, image: Image.Image, box: tuple[int, int, int, int]) -> str:
        cropped = image.crop(box)
        if self.settings.ocr_backend == "tesseract":
            return " ".join(self.ocr.image_to_string(cropped).split())

        result = self.ocr.ocr(np.array(cropped), cls=True)
        texts: list[str] = []
        for line_group in result or []:
            for line in line_group or []:
                if len(line) >= 2 and line[1]:
                    texts.append(str(line[1][0]).strip())
        return " ".join(text for text in texts if text)

    @staticmethod
    def _dedupe_boxes(
        boxes: list[tuple[int, int, int, int]],
        axis: str,
        overlap_threshold: float = 0.72,
    ) -> list[tuple[int, int, int, int]]:
        deduped: list[tuple[int, int, int, int]] = []
        for box in boxes:
            start = box[0] if axis == "x" else box[1]
            end = box[2] if axis == "x" else box[3]
            span = max(end - start, 1)

            duplicate = False
            for existing in deduped:
                existing_start = existing[0] if axis == "x" else existing[1]
                existing_end = existing[2] if axis == "x" else existing[3]
                overlap = max(0, min(end, existing_end) - max(start, existing_start))
                if overlap / min(span, max(existing_end - existing_start, 1)) >= overlap_threshold:
                    duplicate = True
                    break

            if not duplicate:
                deduped.append(box)

        return deduped

    @staticmethod
    def _intersection(
        row_box: tuple[int, int, int, int],
        column_box: tuple[int, int, int, int],
    ) -> tuple[int, int, int, int] | None:
        x1 = max(row_box[0], column_box[0])
        y1 = max(row_box[1], column_box[1])
        x2 = min(row_box[2], column_box[2])
        y2 = min(row_box[3], column_box[3])
        if x2 <= x1 or y2 <= y1:
            return None
        return x1, y1, x2, y2


extractor = StatementExtractor()
