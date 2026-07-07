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

            self._ocr = PaddleOCR(use_angle_cls=False, lang="en", show_log=False, use_gpu=False)
        return self._ocr

    def extract(self, job_id: str) -> dict[str, Any]:
        pages_with_year = self._document_pages(job_id)
        rows: list[dict[str, str]] = []

        for page_index, (page_path, year) in enumerate(pages_with_year, start=1):
            page_image = Image.open(page_path).convert("RGB")
            table_boxes = self._predict(page_image, self.table_model, conf=0.35, max_det=3)

            for table_index, table_box in enumerate(table_boxes, start=1):
                table_image = page_image.crop(table_box.xyxy)
                extracted_rows = self._extract_table_rows(table_image, [])
                for r_data in extracted_rows:
                    r_data["Year"] = year
                rows.extend(extracted_rows)

        csv_file = export_path(job_id, "csv")
        xlsx_file = export_path(job_id, "xlsx")
        row_count, csv_file, xlsx_file = write_exports(rows, csv_file, xlsx_file)
        return {
            "page_count": len(pages_with_year),
            "row_count": row_count,
            "csv_path": str(csv_file),
            "xlsx_path": str(xlsx_file),
        }

    def _detect_year(self, image: Image.Image) -> str:
        if self.settings.ocr_backend == "tesseract":
            return "Unknown"
        import numpy as np
        import re
        
        w, h = image.size
        top_crop = image.crop((0, 0, w, int(h * 0.25)))
        result = self.ocr.ocr(np.array(top_crop), cls=False)
        
        year_pattern = re.compile(r"\b(201\d|202\d|203\d)\b")
        for line_group in result or []:
            for line in line_group or []:
                text = str(line[1][0]).strip()
                match = year_pattern.search(text)
                if match:
                    return match.group(1)
                    
        return "Unknown"

    def _document_pages(self, job_id: str) -> list[tuple[Path, str]]:
        pages_dir = job_root(job_id) / "pages"
        pages_dir.mkdir(parents=True, exist_ok=True)
        
        original_dir = job_root(job_id) / "original"
        if not original_dir.exists():
            return []
            
        source_paths = sorted([p for p in original_dir.iterdir() if p.is_file()])

        page_paths: list[tuple[Path, str]] = []
        global_page_index = 1

        for source_path in source_paths:
            year = "Unknown"
            if source_path.suffix.lower() == ".pdf":
                from pdf2image import convert_from_path

                images = convert_from_path(source_path, dpi=250, fmt="png")
                for i, image in enumerate(images):
                    if i == 0:
                        year = self._detect_year(image)
                    path = pages_dir / f"page-{global_page_index:04d}.png"
                    image.save(path)
                    page_paths.append((path, year))
                    global_page_index += 1
            else:
                image = Image.open(source_path).convert("RGB")
                year = self._detect_year(image)
                path = pages_dir / f"page-{global_page_index:04d}.png"
                image.save(path)
                page_paths.append((path, year))
                global_page_index += 1

        return page_paths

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
        table_image: Image.Image,
        boxes: list[DetectionBox],
    ) -> list[dict[str, str]]:
        # Run PaddleOCR on the entire table image
        if self.settings.ocr_backend == "tesseract":
            return []
            
        import numpy as np
        import re
        
        result = self.ocr.ocr(np.array(table_image), cls=True)
        
        ocr_boxes = []
        for line_group in result or []:
            for line in line_group or []:
                box = line[0]
                text = str(line[1][0]).strip()
                if text:
                    xs = [p[0] for p in box]
                    ys = [p[1] for p in box]
                    ocr_boxes.append({
                        "text": text,
                        "x1": min(xs), "y1": min(ys),
                        "x2": max(xs), "y2": max(ys),
                        "xc": (min(xs) + max(xs)) / 2,
                        "yc": (min(ys) + max(ys)) / 2
                    })

        if not ocr_boxes:
            return []

        # Sort all boxes top-to-bottom
        ocr_boxes.sort(key=lambda b: b["y1"])

        # 1. Define Standard Column Proportions (X-axis)
        width = table_image.size[0]
        col_bounds = [
            ("Tanggal", 0, width * 0.16),
            ("Keterangan", width * 0.16, width * 0.48),
            ("CBG", width * 0.48, width * 0.58),
            ("Mutasi", width * 0.58, width * 0.77),
            ("Saldo", width * 0.77, width)
        ]

        # 2. Identify Row Anchors (Tanggal)
        # Find all boxes that fall in the Tanggal column and look like a date or marker
        date_pattern = re.compile(r"^\d{2}/\d{2}")
        date_boxes = []
        for obox in ocr_boxes:
            # Check if it falls primarily in the Tanggal column
            if col_bounds[0][1] <= obox["xc"] <= col_bounds[0][2]:
                # In BCA statements, the first item is sometimes "SALDO AWAL" directly in the date column,
                # or an actual date like "31/01"
                if date_pattern.search(obox["text"]) or "SALDO AWAL" in obox["text"].upper():
                    date_boxes.append(obox)
                    
        if not date_boxes:
            return []

        # The first date marks the start of the data rows (below the headers)
        first_date_y1 = date_boxes[0]["y1"]

        # 3. Group OCR Boxes into Rows
        rows = []
        current_row = []
        current_date_idx = 0
        
        for obox in ocr_boxes:
            # Skip any boxes above the first date (these are headers)
            if obox["y2"] < first_date_y1 - 5:
                continue
                
            # If there is a next date anchor, check if we've passed it
            if current_date_idx + 1 < len(date_boxes):
                next_date_y1 = date_boxes[current_date_idx + 1]["y1"]
                # Use center-Y to handle slight misalignments
                if obox["yc"] >= next_date_y1:
                    if current_row:
                        rows.append(current_row)
                    current_row = []
                    current_date_idx += 1
                    
            current_row.append(obox)
            
        if current_row:
            rows.append(current_row)

        # 4. Map text to columns
        target_columns = [c[0] for c in col_bounds]
        extracted: list[dict[str, str]] = []
        
        for r_idx, r in enumerate(rows):
            row_data = {col: [] for col in target_columns}
            
            for obox in r:
                # Find the column that contains the center X of the text
                assigned = False
                for col_name, start_x, end_x in col_bounds:
                    if start_x <= obox["xc"] <= end_x:
                        row_data[col_name].append((obox["x1"], obox["text"]))
                        assigned = True
                        break
                
                # Fallback if somehow out of bounds
                if not assigned:
                    closest = min(col_bounds, key=lambda c: min(abs(obox["xc"] - c[1]), abs(obox["xc"] - c[2])))
                    row_data[closest[0]].append((obox["x1"], obox["text"]))
            
            final_row = {}
            for col in target_columns:
                # Sort text snippets left-to-right within the cell
                final_row[col] = " ".join([t[1] for t in sorted(row_data[col], key=lambda x: x[0])])
                
            if any(final_row.values()):
                extracted.append(final_row)

        return extracted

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
