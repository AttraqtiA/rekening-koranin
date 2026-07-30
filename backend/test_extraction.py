"""
Standalone extraction test script.
Run inside Docker worker to test the full pipeline on Test_RekeningKoranin.pdf
and dump raw YOLO + OCR diagnostics for debugging.
"""
import json
import time
from pathlib import Path

from PIL import Image
from pdf2image import convert_from_path
import numpy as np

from app.services.pipeline import StatementExtractor, DetectionBox


TEST_PDF = Path("/app/TestFolders/TestOnWeb/Test_RekeningKoranin.pdf")


def run_diagnostic():
    pipeline = StatementExtractor()

    print("=" * 80)
    print(f"DIAGNOSTIC EXTRACTION: {TEST_PDF.name}")
    print("=" * 80)

    images = convert_from_path(TEST_PDF, dpi=250, fmt="png")
    print(f"Pages: {len(images)}")

    all_rows = []

    for page_idx, image in enumerate(images):
        print(f"\n{'─' * 60}")
        print(f"PAGE {page_idx + 1}  (size: {image.size})")
        print(f"{'─' * 60}")

        # Metadata detection
        if page_idx == 0:
            metadata = pipeline._detect_metadata(image)
            bank = metadata.get("Bank", "Unknown")
            year = metadata.get("Year", "Unknown")
            print(f"  Detected Bank: {bank}")
            print(f"  Detected Year: {year}")

        # Stage 1: Table detection
        table_boxes = pipeline._predict(image, pipeline.table_model, conf=0.35, max_det=3)
        print(f"  Tables detected: {len(table_boxes)}")

        for t_idx, table_box in enumerate(table_boxes):
            print(f"\n  TABLE {t_idx + 1}: bbox={table_box.xyxy} conf={table_box.conf:.3f}")

            table_image = image.crop(table_box.xyxy)
            tw, th = table_image.size
            print(f"    Table image size: {tw}x{th}")

            # Stage 2: Structure detection (raw, before NMS)
            raw_structure = pipeline._predict(table_image, pipeline.structure_model, conf=0.25, max_det=100)

            raw_cols = [b for b in raw_structure if b.cls == 0]
            raw_rows = [b for b in raw_structure if b.cls == 1]

            print(f"\n    RAW Structure Detector Output:")
            print(f"      Columns (cls=0): {len(raw_cols)}")
            for i, c in enumerate(raw_cols):
                print(f"        col[{i}]: x={c.xyxy[0]}-{c.xyxy[2]} conf={c.conf:.3f} width={c.xyxy[2]-c.xyxy[0]}")
            print(f"      Rows (cls=1): {len(raw_rows)}")
            for i, r in enumerate(raw_rows):
                print(f"        row[{i}]: y={r.xyxy[1]}-{r.xyxy[3]} conf={r.conf:.3f} height={r.xyxy[3]-r.xyxy[1]}")

            # PaddleOCR on table
            ocr_result = pipeline.ocr.ocr(np.array(table_image), cls=True)
            ocr_items = []
            for line_group in ocr_result or []:
                for line in line_group or []:
                    box = line[0]
                    text = str(line[1][0]).strip()
                    conf = float(line[1][1])
                    if text:
                        xs = [p[0] for p in box]
                        ys = [p[1] for p in box]
                        ocr_items.append({
                            "text": text,
                            "x1": min(xs), "y1": min(ys),
                            "x2": max(xs), "y2": max(ys),
                            "xc": (min(xs) + max(xs)) / 2,
                            "yc": (min(ys) + max(ys)) / 2,
                            "conf": conf
                        })

            print(f"\n    OCR Text Detections: {len(ocr_items)}")
            for i, o in enumerate(ocr_items):
                print(f"      [{i:2d}] ({o['x1']:.0f},{o['y1']:.0f})-({o['x2']:.0f},{o['y2']:.0f})  "
                      f"conf={o['conf']:.3f}  \"{o['text']}\"")

            # Now run the full extraction
            extracted_rows = pipeline._extract_table_rows(table_image, raw_structure, bank)
            print(f"\n    EXTRACTED ROWS: {len(extracted_rows)}")
            for i, row in enumerate(extracted_rows):
                print(f"      row[{i}]: {json.dumps(row, ensure_ascii=False)}")

            all_rows.extend(extracted_rows)

    print(f"\n{'=' * 80}")
    print(f"TOTAL EXTRACTED ROWS: {len(all_rows)}")
    print(f"{'=' * 80}")
    for i, row in enumerate(all_rows):
        print(f"  [{i}] {json.dumps(row, ensure_ascii=False)}")


if __name__ == "__main__":
    run_diagnostic()
