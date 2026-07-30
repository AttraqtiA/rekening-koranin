"""
Test all three fix strategies on Test_RekeningKoranin.pdf.
Run inside Docker worker.
"""
import json
from pathlib import Path
from collections import defaultdict

from PIL import Image
from pdf2image import convert_from_path
import numpy as np

from app.services.pipeline import StatementExtractor, DetectionBox


TEST_PDF = Path("/app/TestFolders/TestOnWeb/Test_RekeningKoranin.pdf")

# Ground truth for Test_RekeningKoranin.pdf (1 page BCA statement)
GROUND_TRUTH = [
    {"Tanggal": "01/04", "Keterangan": "SALDO AWAL", "Cabang": "", "Mutasi": "", "Saldo": "61,513,337.00"},
    {"Tanggal": "05/04", "Keterangan": "TARIKAN TUNAI", "Cabang": "0111261-0", "Mutasi": "10,000,000.00 DB", "Saldo": "51,513,337.00"},
    {"Tanggal": "29/04", "Keterangan": "SETORAN TUNAI", "Cabang": "7830 0009", "Mutasi": "39,295,000.00", "Saldo": "90,808,337.00"},
    {"Tanggal": "30/04", "Keterangan": "BIAYA ADM", "Cabang": "", "Mutasi": "30,000.00 DB", "Saldo": "90,778,337.00"},
]


def get_ocr_data(pipeline, table_image):
    """Run OCR and return structured data."""
    result = pipeline.ocr.ocr(np.array(table_image), cls=True)
    ocr_boxes = []
    for line_group in result or []:
        for line in line_group or []:
            box = line[0]
            text = str(line[1][0]).strip()
            conf = float(line[1][1])
            if text:
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                ocr_boxes.append({
                    "text": text,
                    "x1": min(xs), "y1": min(ys),
                    "x2": max(xs), "y2": max(ys),
                    "xc": (min(xs) + max(xs)) / 2,
                    "yc": (min(ys) + max(ys)) / 2,
                    "conf": conf
                })
    return ocr_boxes


def build_bca_columns_from_ocr(ocr_boxes, table_w, table_h):
    """Build column boundaries from OCR header keywords for BCA."""
    keywords = ["TANGGAL", "KETERANGAN", "CBG", "MUTASI", "SALDO"]
    found = []
    for kw in keywords:
        for obox in ocr_boxes:
            if kw in obox["text"].upper():
                found.append((obox["x1"], kw))
                break
    
    if len(found) < 3:
        return [DetectionBox(cls=0, conf=1.0, xyxy=(0, 0, table_w, table_h))]
    
    found.sort(key=lambda x: x[0])
    cols = []
    for i in range(len(found)):
        cx1 = max(0, int(found[i][0]) - 10)
        cx2 = int(found[i+1][0]) - 10 if i + 1 < len(found) else table_w
        cols.append(DetectionBox(cls=0, conf=1.0, xyxy=(cx1, 0, cx2, table_h)))
    return cols


def assign_ocr_to_grid(ocr_boxes, row_boundaries, col_boxes, unique_headers, header_keywords=None):
    """
    Given OCR boxes, row boundaries [(y_start, y_end), ...], and column boxes,
    assign OCR to cells and return extracted rows.
    """
    if header_keywords is None:
        header_keywords = ["TANGGAL", "DATE", "KETERANGAN", "REMARKS", "MUTASI", "CBG", "CABANG"]
    
    extracted = []
    
    for (ry1, ry2) in row_boundaries:
        row_text_upper = ""
        for obox in ocr_boxes:
            if ry1 - 5 <= obox["yc"] <= ry2 + 5:
                row_text_upper += obox["text"].upper() + " "
        
        is_header = any(kw in row_text_upper for kw in header_keywords)
        if is_header:
            continue
        
        row_data = {col_name: [] for col_name in unique_headers}
        
        for obox in ocr_boxes:
            if ry1 - 5 <= obox["yc"] <= ry2 + 5:
                assigned = False
                for col_idx, col in enumerate(col_boxes):
                    col_x1, _, col_x2, _ = col.xyxy
                    if col_x1 <= obox["xc"] <= col_x2:
                        row_data[unique_headers[col_idx]].append((obox["x1"], obox["text"]))
                        assigned = True
                        break
                
                if not assigned:
                    closest_col_idx = min(range(len(col_boxes)),
                                         key=lambda i: min(abs(obox["xc"] - col_boxes[i].xyxy[0]),
                                                           abs(obox["xc"] - col_boxes[i].xyxy[2])))
                    row_data[unique_headers[closest_col_idx]].append((obox["x1"], obox["text"]))
        
        final_row = {}
        for col_name in unique_headers:
            final_row[col_name] = " ".join([t[1] for t in sorted(row_data[col_name], key=lambda x: x[0])])
        
        if any(final_row.values()):
            extracted.append(final_row)
    
    return extracted


def option_a_nms_tuning(row_boxes, ocr_boxes, col_boxes, unique_headers, table_h):
    if not row_boxes:
        return []
    heights = [b.xyxy[3] - b.xyxy[1] for b in row_boxes]
    heights.sort()
    median_h = heights[len(heights) // 2]
    size_filtered = [b for b in row_boxes if (b.xyxy[3] - b.xyxy[1]) <= median_h * 1.5]
    size_filtered.sort(key=lambda b: b.conf, reverse=True)
    filtered = []
    for box in size_filtered:
        _, y1, _, y2 = box.xyxy
        bh = y2 - y1
        keep = True
        for f_box in filtered:
            _, fy1, _, fy2 = f_box.xyxy
            fh = fy2 - fy1
            intersection = max(0, min(y2, fy2) - max(y1, fy1))
            union = bh + fh - intersection
            iou = intersection / union if union > 0 else 0
            if iou > 0.2:
                keep = False
                break
        if keep:
            filtered.append(box)
    filtered.sort(key=lambda b: b.xyxy[1])
    row_boundaries = [(b.xyxy[1], b.xyxy[3]) for b in filtered]
    return assign_ocr_to_grid(ocr_boxes, row_boundaries, col_boxes, unique_headers)


def option_b_ocr_row_splitting(row_boxes, ocr_boxes, col_boxes, unique_headers, table_h):
    if not row_boxes:
        return []
    row_boxes_sorted = sorted(row_boxes, key=lambda b: b.conf, reverse=True)
    coarse = []
    for box in row_boxes_sorted:
        _, y1, _, y2 = box.xyxy
        bh = y2 - y1
        keep = True
        for f_box in coarse:
            _, fy1, _, fy2 = f_box.xyxy
            fh = fy2 - fy1
            intersection = max(0, min(y2, fy2) - max(y1, fy1))
            union = bh + fh - intersection
            iou = intersection / union if union > 0 else 0
            if iou > 0.3:
                keep = False
                break
        if keep:
            coarse.append(box)
    coarse.sort(key=lambda b: b.xyxy[1])
    all_row_boundaries = []
    for region in coarse:
        ry1, ry2 = region.xyxy[1], region.xyxy[3]
        ys_in_region = []
        for obox in ocr_boxes:
            if ry1 - 10 <= obox["yc"] <= ry2 + 10:
                ys_in_region.append(obox["yc"])
        if not ys_in_region:
            continue
        ys_in_region.sort()
        clusters = [[ys_in_region[0]]]
        for y in ys_in_region[1:]:
            if y - clusters[-1][-1] > 15:
                clusters.append([y])
            else:
                clusters[-1].append(y)
        for cluster in clusters:
            row_top = min(cluster) - 10
            row_bot = max(cluster) + 10
            all_row_boundaries.append((row_top, row_bot))
    return assign_ocr_to_grid(ocr_boxes, all_row_boundaries, col_boxes, unique_headers)


def option_c_pure_ocr_clustering(ocr_boxes, col_boxes, unique_headers, table_h):
    if not ocr_boxes:
        return []
    sorted_ocr = sorted(ocr_boxes, key=lambda o: o["yc"])
    clusters = [[sorted_ocr[0]]]
    for obox in sorted_ocr[1:]:
        if obox["yc"] - clusters[-1][-1]["yc"] > 15:
            clusters.append([obox])
        else:
            clusters[-1].append(obox)
    row_boundaries = []
    for cluster in clusters:
        row_top = min(o["y1"] for o in cluster) - 5
        row_bot = max(o["y2"] for o in cluster) + 5
        row_boundaries.append((row_top, row_bot))
    return assign_ocr_to_grid(ocr_boxes, row_boundaries, col_boxes, unique_headers)


def score_result(extracted, ground_truth):
    matched = 0
    for gt in ground_truth:
        gt_date = gt["Tanggal"]
        for ext in extracted:
            ext_date = ext.get("Tanggal", "")
            if gt_date in ext_date and len(ext_date.strip()) <= len(gt_date) + 5:
                matched += 1
                break
    return {
        "expected_rows": len(ground_truth),
        "extracted_rows": len(extracted),
        "matched_dates": matched,
        "row_count_exact": len(extracted) == len(ground_truth),
    }


def main():
    pipeline = StatementExtractor()
    images = convert_from_path(TEST_PDF, dpi=250, fmt="png")
    image = images[0]
    metadata = pipeline._detect_metadata(image)
    bank = metadata.get("Bank", "BCA")
    table_boxes = pipeline._predict(image, pipeline.table_model, conf=0.35, max_det=3)
    table_box = table_boxes[0]
    table_image = image.crop(table_box.xyxy)
    tw, th = table_image.size
    raw_structure = pipeline._predict(table_image, pipeline.structure_model, conf=0.25, max_det=100)
    raw_rows = [b for b in raw_structure if b.cls == 1]
    ocr_boxes = get_ocr_data(pipeline, table_image)
    col_boxes = build_bca_columns_from_ocr(ocr_boxes, tw, th)
    unique_headers = ["Tanggal", "Keterangan", "Cabang", "Mutasi", "Saldo"]
    
    print("=" * 80)
    print("COMPARISON OF ALL THREE OPTIONS")
    print("=" * 80)
    
    print(f"\n{'=' * 40}")
    print("OPTION A: NMS Tuning + Height Filter")
    print(f"{'=' * 40}")
    result_a = option_a_nms_tuning(raw_rows, ocr_boxes, col_boxes, unique_headers, th)
    for i, r in enumerate(result_a):
        print(f"  [{i}] {json.dumps(r, ensure_ascii=False)}")
    score_a = score_result(result_a, GROUND_TRUTH)
    print(f"  Score: {score_a}")
    
    print(f"\n{'=' * 40}")
    print("OPTION B: OCR Row Splitting in YOLO Regions")
    print(f"{'=' * 40}")
    result_b = option_b_ocr_row_splitting(raw_rows, ocr_boxes, col_boxes, unique_headers, th)
    for i, r in enumerate(result_b):
        print(f"  [{i}] {json.dumps(r, ensure_ascii=False)}")
    score_b = score_result(result_b, GROUND_TRUTH)
    print(f"  Score: {score_b}")
    
    print(f"\n{'=' * 40}")
    print("OPTION C: Pure OCR Y-Clustering (No YOLO Rows)")
    print(f"{'=' * 40}")
    result_c = option_c_pure_ocr_clustering(ocr_boxes, col_boxes, unique_headers, th)
    for i, r in enumerate(result_c):
        print(f"  [{i}] {json.dumps(r, ensure_ascii=False)}")
    score_c = score_result(result_c, GROUND_TRUTH)
    print(f"  Score: {score_c}")
    
    print(f"\n{'=' * 80}")
    print("SUMMARY")
    print(f"{'=' * 80}")
    print(f"Ground Truth: {len(GROUND_TRUTH)} rows")
    print(f"  Option A: {score_a['extracted_rows']} rows, {score_a['matched_dates']}/{score_a['expected_rows']} dates matched")
    print(f"  Option B: {score_b['extracted_rows']} rows, {score_b['matched_dates']}/{score_b['expected_rows']} dates matched")
    print(f"  Option C: {score_c['extracted_rows']} rows, {score_c['matched_dates']}/{score_c['expected_rows']} dates matched")


if __name__ == "__main__":
    main()
