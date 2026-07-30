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
        pages_metadata = self._document_pages(job_id)
        rows: list[dict[str, str]] = []

        for page_index, (page_path, metadata) in enumerate(pages_metadata, start=1):
            page_image = Image.open(page_path).convert("RGB")
            table_boxes = self._predict(page_image, self.table_model, conf=0.35, max_det=3)

            for table_index, table_box in enumerate(table_boxes, start=1):
                table_image = page_image.crop(table_box.xyxy)
                
                # Use Stage 2 YOLOv12 Structure Detector to find rows (cls=1) and columns (cls=0)
                structure_boxes = self._predict(table_image, self.structure_model, conf=0.25, max_det=100)
                
                extracted_rows = self._extract_table_rows(table_image, structure_boxes, metadata["Bank"])
                for r_data in extracted_rows:
                    r_data["Year"] = metadata["Year"]
                    r_data["Bank"] = metadata["Bank"]
                rows.extend(extracted_rows)

        csv_file = export_path(job_id, "csv")
        xlsx_file = export_path(job_id, "xlsx")
        row_count, csv_file, xlsx_file = write_exports(rows, csv_file, xlsx_file)
        return {
            "page_count": len(pages_metadata),
            "row_count": row_count,
            "csv_path": str(csv_file),
            "xlsx_path": str(xlsx_file),
        }

    def _detect_metadata(self, image: Image.Image) -> dict[str, str]:
        if self.settings.ocr_backend == "tesseract":
            return {"Year": "Unknown", "Bank": "Unknown"}
        import numpy as np
        import re
        from collections import Counter
        
        w, h = image.size
        top_crop = image.crop((0, 0, w, int(h * 0.25)))
        result = self.ocr.ocr(np.array(top_crop), cls=False)
        
        year_pattern = re.compile(r"\b(201\d|202\d|203\d)\b")
        bank_pattern = re.compile(r"\b(BCA|MANDIRI|BRI|BNI|BSI|CIMB|PERMATA|DANAMON)\b", re.IGNORECASE)
        
        metadata = {"Year": "Unknown", "Bank": "Unknown"}
        bank_counts = Counter()
        
        for line_group in result or []:
            for line in line_group or []:
                text = str(line[1][0]).strip()
                if metadata["Year"] == "Unknown":
                    ymatch = year_pattern.search(text)
                    if ymatch:
                        metadata["Year"] = ymatch.group(1)
                
                for bmatch in bank_pattern.finditer(text):
                    bank_counts[bmatch.group(1).upper()] += 1
                        
        if bank_counts:
            metadata["Bank"] = bank_counts.most_common(1)[0][0]
            
        return metadata

    def _document_pages(self, job_id: str) -> list[tuple[Path, dict[str, str]]]:
        pages_dir = job_root(job_id) / "pages"
        pages_dir.mkdir(parents=True, exist_ok=True)
        
        original_dir = job_root(job_id) / "original"
        if not original_dir.exists():
            return []
            
        source_paths = sorted([p for p in original_dir.iterdir() if p.is_file()])

        page_paths: list[tuple[Path, dict[str, str]]] = []
        global_page_index = 1
        last_metadata = {"Year": "Unknown", "Bank": "Unknown"}

        for source_path in source_paths:
            metadata = {"Year": "Unknown", "Bank": "Unknown"}
            if source_path.suffix.lower() == ".pdf":
                from pdf2image import convert_from_path

                images = convert_from_path(source_path, dpi=250, fmt="png")
                for i, image in enumerate(images):
                    if i == 0:
                        metadata = self._detect_metadata(image)
                        if metadata["Year"] != "Unknown": last_metadata["Year"] = metadata["Year"]
                        if metadata["Bank"] != "Unknown": last_metadata["Bank"] = metadata["Bank"]
                    
                    # Ensure subsequent pages in PDF inherit metadata if unknown
                    current_meta = metadata.copy()
                    if current_meta["Year"] == "Unknown": current_meta["Year"] = last_metadata["Year"]
                    if current_meta["Bank"] == "Unknown": current_meta["Bank"] = last_metadata["Bank"]
                    
                    path = pages_dir / f"page-{global_page_index:04d}.png"
                    image.save(path)
                    page_paths.append((path, current_meta))
                    global_page_index += 1
            else:
                image = Image.open(source_path).convert("RGB")
                metadata = self._detect_metadata(image)
                if metadata["Year"] != "Unknown": last_metadata["Year"] = metadata["Year"]
                if metadata["Bank"] != "Unknown": last_metadata["Bank"] = metadata["Bank"]
                
                current_meta = metadata.copy()
                if current_meta["Year"] == "Unknown": current_meta["Year"] = last_metadata["Year"]
                if current_meta["Bank"] == "Unknown": current_meta["Bank"] = last_metadata["Bank"]

                path = pages_dir / f"page-{global_page_index:04d}.png"
                image.save(path)
                page_paths.append((path, current_meta))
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
        bank: str = "Unknown",
    ) -> list[dict[str, str]]:
        if self.settings.ocr_backend == "tesseract":
            return []
            
        import numpy as np
        
        # 1. Parse Structure Detector Boxes
        # User confirmed: 0 = column, 1 = row
        col_boxes = [b for b in boxes if b.cls == 0]
        row_boxes = [b for b in boxes if b.cls == 1]
        
        if not row_boxes:
            # Fallback if structure model failed to find ANY rows
            return []
        # Sort columns by confidence descending for proper NMS
        col_boxes.sort(key=lambda b: b.conf, reverse=True)
        
        # Deduplicate column boxes using 1D NMS on the X-axis
        filtered_col_boxes = []
        for box in col_boxes:
            x1, _, x2, _ = box.xyxy
            box_width = x2 - x1
            keep = True
            for f_box in filtered_col_boxes:
                fx1, _, fx2, _ = f_box.xyxy
                f_box_width = fx2 - fx1
                
                intersection = max(0, min(x2, fx2) - max(x1, fx1))
                union = box_width + f_box_width - intersection
                
                iou = intersection / union if union > 0 else 0
                contain_current = intersection / box_width if box_width > 0 else 0
                contain_kept = intersection / f_box_width if f_box_width > 0 else 0
                
                # Discard if highly overlapping or one is mostly contained inside the other
                if iou > 0.3 or contain_current > 0.6 or contain_kept > 0.6:
                    keep = False
                    break
                    
            if keep:
                filtered_col_boxes.append(box)
                
        col_boxes = filtered_col_boxes
        col_boxes.sort(key=lambda b: b.xyxy[0])

        # Sort rows by confidence descending for proper NMS
        row_boxes.sort(key=lambda b: b.conf, reverse=True)
        
        # Deduplicate row boxes using 1D NMS on the Y-axis
        filtered_row_boxes = []
        for box in row_boxes:
            _, y1, _, y2 = box.xyxy
            box_height = y2 - y1
            keep = True
            for f_box in filtered_row_boxes:
                _, fy1, _, fy2 = f_box.xyxy
                f_box_height = fy2 - fy1
                
                intersection = max(0, min(y2, fy2) - max(y1, fy1))
                union = box_height + f_box_height - intersection
                
                iou = intersection / union if union > 0 else 0
                contain_current = intersection / box_height if box_height > 0 else 0
                contain_kept = intersection / f_box_height if f_box_height > 0 else 0
                
                # Discard if highly overlapping or one is mostly contained inside the other
                if iou > 0.3 or contain_current > 0.6 or contain_kept > 0.6:
                    keep = False
                    break
                    
            if keep:
                filtered_row_boxes.append(box)
                
        filtered_row_boxes.sort(key=lambda b: b.xyxy[1])
        row_boxes = filtered_row_boxes
        
        # Run PaddleOCR on the entire table image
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
            
        if not col_boxes:
            # Fallback: YOLO structure failed to find columns. Build from OCR if BCA.
            bank_upper = bank.upper() if bank else ""
            if bank_upper == "BCA":
                keywords = ["TANGGAL", "KETERANGAN", "CBG", "MUTASI", "SALDO"]
                found_x = []
                for kw in keywords:
                    for obox in ocr_boxes:
                        if kw in obox["text"].upper():
                            found_x.append(obox["x1"])
                            break
                if len(found_x) >= 3:
                    found_x.sort()
                    for i in range(len(found_x)):
                        cx1 = max(0, found_x[i] - 10)
                        cx2 = found_x[i+1] - 10 if i + 1 < len(found_x) else table_image.size[0]
                        col_boxes.append(DetectionBox(cls=0, conf=1.0, xyxy=(cx1, 0, cx2, table_image.size[1])))
            
            # If still empty, use one giant column
            if not col_boxes:
                col_boxes.append(DetectionBox(cls=0, conf=1.0, xyxy=(0, 0, table_image.size[0], table_image.size[1])))
                
        # 2. Assign Standard Table Headers based on Bank Type
        col_count = len(col_boxes)
        unique_headers = []
        
        bank_upper = bank.upper() if bank else ""
        if bank_upper == "MANDIRI" and col_count >= 5:
            # Only use the first 5 or 6 columns for Mandiri
            unique_headers = ["No", "Tanggal", "Keterangan", "Nominal", "Saldo"]
            if col_count >= 6: unique_headers.append("Extra")
            col_boxes = col_boxes[:len(unique_headers)]
        elif bank_upper == "BCA" and col_count >= 5:
            # Only use the first 5 or 6 columns for BCA
            unique_headers = ["Tanggal", "Keterangan", "Cabang", "Mutasi", "Saldo"]
            if col_count >= 6: unique_headers.append("Extra")
            col_boxes = col_boxes[:len(unique_headers)]
        elif bank_upper == "BRI" and col_count >= 4:
            unique_headers = ["Tanggal", "Keterangan", "Mutasi", "Saldo"]
            col_boxes = col_boxes[:len(unique_headers)]
        else:
            # Fallback to standard Column 1, Column 2... for consistency across all pages
            unique_headers = [f"Column {i + 1}" for i in range(len(col_boxes))]
            
        # 3. Extract Data Rows (skip the header row conditionally)
        extracted: list[dict[str, str]] = []
        
        data_rows = row_boxes
        
        # Skip all consecutive header rows at the top (sometimes YOLO splits the header into multiple rows)
        while data_rows:
            row_y1, row_y2 = data_rows[0].xyxy[1], data_rows[0].xyxy[3]
            row_text = ""
            for obox in ocr_boxes:
                if row_y1 - 10 <= obox["yc"] <= row_y2 + 10:
                    row_text += obox["text"].upper() + " "
                    
            header_keywords = ["TANGGAL", "DATE", "KETERANGAN", "REMARKS", "MUTASI", "CBG"]
            # To be a header row, it must have at least one strong header keyword
            # Just 'SALDO' is not enough because 'SALDO AWAL' is a valid row
            is_header = False
            for kw in header_keywords:
                if kw in row_text:
                    is_header = True
                    break
                    
            if is_header:
                print(f"SKIPPING HEADER ROW: {row_text}")
                data_rows = data_rows[1:]
            else:
                break
        
        for row in data_rows:
            _, row_y1, _, row_y2 = row.xyxy
            
            row_data = {col_name: [] for col_name in unique_headers}
            
            for obox in ocr_boxes:
                # Check if OCR box center-Y falls within this row's bounds
                # Add a small tolerance in case the text spills slightly out of the box
                if row_y1 - 5 <= obox["yc"] <= row_y2 + 5:
                    
                    # Assign to column
                    assigned = False
                    for col_idx, col in enumerate(col_boxes):
                        col_x1, _, col_x2, _ = col.xyxy
                        if col_x1 <= obox["xc"] <= col_x2:
                            row_data[unique_headers[col_idx]].append((obox["x1"], obox["text"]))
                            assigned = True
                            break
                            
                    # Fallback for text that overflows column bounds
                    if not assigned:
                        closest_col_idx = min(range(len(col_boxes)), key=lambda i: min(abs(obox["xc"] - col_boxes[i].xyxy[0]), abs(obox["xc"] - col_boxes[i].xyxy[2])))
                        row_data[unique_headers[closest_col_idx]].append((obox["x1"], obox["text"]))
            
            final_row = {}
            for col_name in unique_headers:
                # Sort horizontally within the cell, then join
                final_row[col_name] = " ".join([t[1] for t in sorted(row_data[col_name], key=lambda x: x[0])])
                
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
