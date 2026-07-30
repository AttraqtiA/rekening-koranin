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
        
        # ── 1. Column Detection (from YOLO structure model or OCR fallback) ──
        # User confirmed: 0 = column, 1 = row
        col_boxes = [b for b in boxes if b.cls == 0]
        
        # NMS on columns (keep YOLO columns if available)
        col_boxes.sort(key=lambda b: b.conf, reverse=True)
        filtered_col_boxes: list[DetectionBox] = []
        for box in col_boxes:
            x1, _, x2, _ = box.xyxy
            bw = x2 - x1
            keep = True
            for fb in filtered_col_boxes:
                fx1, _, fx2, _ = fb.xyxy
                fw = fx2 - fx1
                inter = max(0, min(x2, fx2) - max(x1, fx1))
                union = bw + fw - inter
                iou = inter / union if union > 0 else 0
                c_cur = inter / bw if bw > 0 else 0
                c_kept = inter / fw if fw > 0 else 0
                if iou > 0.3 or c_cur > 0.6 or c_kept > 0.6:
                    keep = False
                    break
            if keep:
                filtered_col_boxes.append(box)
        col_boxes = sorted(filtered_col_boxes, key=lambda b: b.xyxy[0])
        
        # ── 2. Run PaddleOCR on the entire table image ──
        result = self.ocr.ocr(np.array(table_image), cls=True)
        
        ocr_items: list[dict] = []
        for line_group in result or []:
            for line in line_group or []:
                pts = line[0]
                text = str(line[1][0]).strip()
                if text:
                    xs = [p[0] for p in pts]
                    ys = [p[1] for p in pts]
                    ocr_items.append({
                        "text": text,
                        "x1": min(xs), "y1": min(ys),
                        "x2": max(xs), "y2": max(ys),
                        "xc": (min(xs) + max(xs)) / 2,
                        "yc": (min(ys) + max(ys)) / 2,
                    })

        if not ocr_items:
            return []
        
        # ── 3. Column fallback from OCR header keywords ──
        bank_upper = bank.upper() if bank else ""
        
        if not col_boxes:
            if bank_upper == "BCA":
                kw_list = ["TANGGAL", "KETERANGAN", "CBG", "MUTASI", "SALDO"]
            elif bank_upper == "MANDIRI":
                kw_list = ["NO", "TANGGAL", "KETERANGAN", "NOMINAL", "SALDO"]
            else:
                kw_list = ["TANGGAL", "KETERANGAN", "MUTASI", "SALDO"]
            
            found: list[tuple[float, float, str]] = []
            for kw in kw_list:
                for o in ocr_items:
                    if kw in o["text"].upper():
                        found.append((o["x1"], o["x2"], kw))
                        break
            
            if len(found) >= 3:
                found.sort(key=lambda f: f[0])
                tw = table_image.size[0]
                th = table_image.size[1]
                for i in range(len(found)):
                    kw = found[i][2]
                    if i == 0:
                        cx1 = max(0, int(found[i][0]) - 10)
                    else:
                        # Start right after previous column ends to avoid gaps
                        cx1 = int(col_boxes[-1].xyxy[2])
                    
                    if i + 1 < len(found):
                        next_x1 = int(found[i + 1][0])
                        # Keep TANGGAL and NO columns narrow because data is left-aligned and headers can be centered far away
                        if kw in ["TANGGAL", "NO"]:
                            cx2 = min(int(found[i][1]) + 25, next_x1 - 30)
                        else:
                            cx2 = next_x1 - 30
                    else:
                        cx2 = tw
                        
                    col_boxes.append(DetectionBox(cls=0, conf=1.0, xyxy=(cx1, 0, cx2, th)))
        
        if not col_boxes:
            tw, th = table_image.size
            col_boxes.append(DetectionBox(cls=0, conf=1.0, xyxy=(0, 0, tw, th)))
        
        # ── 4. Assign column headers based on bank type ──
        col_count = len(col_boxes)
        
        if bank_upper == "MANDIRI" and col_count >= 5:
            headers = ["No", "Tanggal", "Keterangan", "Nominal", "Saldo"]
            if col_count >= 6:
                headers.append("Extra")
            col_boxes = col_boxes[:len(headers)]
        elif bank_upper == "BCA" and col_count >= 5:
            headers = ["Tanggal", "Keterangan", "Cabang", "Mutasi", "Saldo"]
            if col_count >= 6:
                headers.append("Extra")
            col_boxes = col_boxes[:len(headers)]
        elif bank_upper == "BRI" and col_count >= 4:
            headers = ["Tanggal", "Keterangan", "Mutasi", "Saldo"]
            col_boxes = col_boxes[:len(headers)]
        else:
            headers = [f"Column {i + 1}" for i in range(len(col_boxes))]
        
        # ── 5. Option C: Discover rows via OCR Y-coordinate clustering ──
        # This is far more reliable than YOLO row detection which outputs
        # overlapping boxes that merge multiple transaction rows.
        
        sorted_ocr = sorted(ocr_items, key=lambda o: o["yc"])
        
        ROW_GAP = 15  # pixels between distinct rows
        clusters: list[list[dict]] = [[sorted_ocr[0]]]
        for o in sorted_ocr[1:]:
            if o["yc"] - clusters[-1][-1]["yc"] > ROW_GAP:
                clusters.append([o])
            else:
                clusters[-1].append(o)
        
        row_boundaries: list[tuple[float, float]] = []
        for cluster in clusters:
            ry1 = min(o["y1"] for o in cluster) - 5
            ry2 = max(o["y2"] for o in cluster) + 5
            row_boundaries.append((ry1, ry2))
        
        # ── 6. Skip header rows ──
        header_keywords = {"TANGGAL", "DATE", "KETERANGAN", "REMARKS", "MUTASI", "CBG", "CABANG", "NOMINAL", "BALANCE"}
        
        data_boundaries: list[tuple[float, float]] = []
        skipping_headers = True
        
        for (ry1, ry2) in row_boundaries:
            if skipping_headers:
                row_text = " ".join(
                    o["text"].upper() for o in ocr_items
                    if ry1 - 5 <= o["yc"] <= ry2 + 5
                )
                if any(kw in row_text for kw in header_keywords):
                    print(f"SKIPPING HEADER ROW: {row_text}")
                    continue
                else:
                    skipping_headers = False
            data_boundaries.append((ry1, ry2))
        
        # ── 7. Map OCR text into the row×column grid ──
        extracted: list[dict[str, str]] = []
        
        for (ry1, ry2) in data_boundaries:
            row_data: dict[str, list[tuple[float, str]]] = {h: [] for h in headers}
            
            for o in ocr_items:
                if ry1 - 5 <= o["yc"] <= ry2 + 5:
                    assigned = False
                    for ci, col in enumerate(col_boxes):
                        cx1, _, cx2, _ = col.xyxy
                        if cx1 <= o["xc"] <= cx2:
                            row_data[headers[ci]].append((o["x1"], o["text"]))
                            assigned = True
                            break
                    
                    if not assigned:
                        # Assign to nearest column
                        best_ci = min(
                            range(len(col_boxes)),
                            key=lambda i: min(
                                abs(o["xc"] - col_boxes[i].xyxy[0]),
                                abs(o["xc"] - col_boxes[i].xyxy[2]),
                            ),
                        )
                        row_data[headers[best_ci]].append((o["x1"], o["text"]))
            
            final_row = {}
            for h in headers:
                final_row[h] = " ".join(
                    t[1] for t in sorted(row_data[h], key=lambda x: x[0])
                )
            
            if any(v.strip() for v in final_row.values()):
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
