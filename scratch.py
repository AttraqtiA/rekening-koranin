import re
from pathlib import Path
from PIL import Image
import numpy as np
from ultralytics import YOLO
from paddleocr import PaddleOCR

def main():
    image_path = Path("/app/storage/pages/page-0001.png") # Assumes job exists, I will just pick one if not, wait I need to find the correct path
    
    # Just grab any png in the pages dir
    for page_file in Path("/app/storage").rglob("*.png"):
        if "pages" in str(page_file):
            image = Image.open(page_file).convert("RGB")
            print(f"Testing on {page_file}")
            
            table_model = YOLO("/app/models/stage1_table_detector.pt")
            table_boxes = table_model.predict(image, conf=0.35, max_det=3, verbose=False)[0]
            
            if not table_boxes.boxes:
                continue
                
            tbox = table_boxes.boxes[0]
            x1, y1, x2, y2 = [int(round(value)) for value in tbox.xyxy[0].tolist()]
            table_image = image.crop((x1, y1, x2, y2))
            
            ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False, use_gpu=False)
            result = ocr.ocr(np.array(table_image), cls=True)
            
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
            
            # Sort boxes top to bottom
            ocr_boxes.sort(key=lambda b: b["y1"])
            
            # 1. Define columns by Proportions
            width = table_image.size[0]
            col_bounds = [
                ("Tanggal", 0, width * 0.16),
                ("Keterangan", width * 0.16, width * 0.48),
                ("CBG", width * 0.48, width * 0.58),
                ("Mutasi", width * 0.58, width * 0.77),
                ("Saldo", width * 0.77, width)
            ]
            
            # 2. Filter out Header Row
            # We assume anything above the first date is header.
            # Let's find all dates in the Tanggal column.
            date_pattern = re.compile(r"^\d{2}/\d{2}")
            date_boxes = []
            for obox in ocr_boxes:
                # Is it in Tanggal column?
                if col_bounds[0][1] <= obox["xc"] <= col_bounds[0][2]:
                    if date_pattern.match(obox["text"]) or obox["text"] == "SALDO AWAL": # Sometimes Tanggal is empty and Keterangan is SALDO AWAL, wait!
                        # Wait, in the image, row 1 Tanggal has "01/01" and Keterangan has "SALDO AWAL". So 01/01 matches date!
                        pass
                    
                    if date_pattern.search(obox["text"]):
                        date_boxes.append(obox)
                        
            print(f"Found {len(date_boxes)} date anchors.")
            
            if not date_boxes:
                print("No dates found!")
                return
                
            first_date_y1 = date_boxes[0]["y1"]
            
            # 3. Group by Rows
            # A row spans from one date's y1 to the next date's y1.
            rows = []
            current_row = []
            current_date_idx = 0
            
            for obox in ocr_boxes:
                # Skip headers
                if obox["y2"] < first_date_y1 - 10:
                    continue
                    
                # If we have a next date anchor, check if this box belongs to it
                if current_date_idx + 1 < len(date_boxes):
                    next_date_y1 = date_boxes[current_date_idx + 1]["y1"]
                    # If this box's y center is below the next date's y1, we move to the next row
                    # Use center to be safe against slight misalignments
                    if obox["yc"] >= next_date_y1:
                        rows.append(current_row)
                        current_row = []
                        current_date_idx += 1
                        
                current_row.append(obox)
                
            if current_row:
                rows.append(current_row)
                
            print(f"Grouped into {len(rows)} rows.")
            
            # 4. Extract cells
            extracted = []
            for r_idx, r in enumerate(rows):
                row_data = {col[0]: [] for col in col_bounds}
                for obox in r:
                    # Find which column it belongs to by checking its center X
                    for col_name, start_x, end_x in col_bounds:
                        # For keterangan, maybe check if x1 falls into it?
                        # Actually if we just check where xc falls
                        if start_x <= obox["xc"] <= end_x:
                            row_data[col_name].append((obox["x1"], obox["text"]))
                            break
                            
                final_row = {}
                for col_name, _, _ in col_bounds:
                    final_row[col_name] = " ".join([t[1] for t in sorted(row_data[col_name], key=lambda x: x[0])])
                    
                print(f"Row {r_idx+1}: {final_row}")
            return
            
if __name__ == "__main__":
    main()
