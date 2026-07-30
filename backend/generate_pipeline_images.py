import sys
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

# Adjust path to import app modules
sys.path.append("/app")

from app.services.pipeline import StatementExtractor
from pdf2image import convert_from_path

def generate_images():
    print("Initializing pipeline...")
    extractor = StatementExtractor()
    pdf_path = Path("/app/TestFolders/TestOnWeb/Test_RekeningKoranin.pdf")
    public_dir = Path("/app")
    
    pages = convert_from_path(str(pdf_path), dpi=150)
    page_img = pages[0]
    
    # Step 1
    step1_img = page_img.crop((0, 0, page_img.width, min(800, page_img.height)))
    step1_img.save(public_dir / "pipeline_step1.jpg", quality=85)
    
    # Step 2
    table_boxes = extractor.table_model(page_img, conf=0.5)[0].boxes
    step2_img = page_img.copy()
    draw2 = ImageDraw.Draw(step2_img)
    table_img = None
    if len(table_boxes) > 0:
        box = table_boxes[0].xyxy[0].cpu().numpy()
        draw2.rectangle(box.tolist(), outline="#52c41a", width=5)
        table_img = page_img.crop(box.tolist())
    step2_cropped = step2_img.crop((0, max(0, box[1]-100), step2_img.width, min(step2_img.height, box[3]+100)))
    step2_cropped.save(public_dir / "pipeline_step2.jpg", quality=85)
    
    # Step 3 & 4
    if table_img:
        step3_img = table_img.copy()
        draw3 = ImageDraw.Draw(step3_img)
        
        ocr_res = extractor.ocr.ocr(np.array(table_img), cls=True)
        ocr_items = []
        for line_group in ocr_res or []:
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
                        "yc": (min(ys) + max(ys)) / 2,
                    })
                    
        # ROW CLUSTERS
        sorted_ocr = sorted(ocr_items, key=lambda o: o["yc"])
        clusters = [[sorted_ocr[0]]]
        for o in sorted_ocr[1:]:
            if o["yc"] - clusters[-1][-1]["yc"] > 15:
                clusters.append([o])
            else:
                clusters[-1].append(o)
                
        # Make row boxes contiguous
        tw, th = table_img.size
        row_bounds = []
        for i, c in enumerate(clusters):
            if i == 0:
                ry1 = 0
            else:
                ry1 = row_bounds[-1][1]
            if i + 1 < len(clusters):
                next_c = clusters[i+1]
                ry2 = (max(o["y2"] for o in c) + min(o["y1"] for o in next_c)) / 2
            else:
                ry2 = th
            row_bounds.append((ry1, ry2))
            
        for (ry1, ry2) in row_bounds:
            draw3.rectangle([0, ry1, tw, ry2], outline="#52c41a", width=3) # green rows
            
        # COLUMN CLUSTERS (fallback logic contiguous)
        kw_list = ["TANGGAL", "KETERANGAN", "CBG", "MUTASI", "SALDO"]
        found = []
        for kw in kw_list:
            for o in ocr_items:
                if kw in o["text"].upper():
                    found.append((o["x1"], o["x2"], kw))
                    break
        if len(found) >= 3:
            found.sort(key=lambda f: f[0])
            col_bounds = []
            for i in range(len(found)):
                kw = found[i][2]
                if i == 0:
                    cx1 = max(0, int(found[i][0]) - 10)
                else:
                    cx1 = col_bounds[-1][1]
                
                if i + 1 < len(found):
                    next_x1 = int(found[i+1][0])
                    if kw in ["TANGGAL", "NO"]:
                        cx2 = min(int(found[i][1]) + 25, next_x1 - 30)
                    else:
                        cx2 = next_x1 - 30
                else:
                    cx2 = tw
                col_bounds.append((cx1, cx2))
                
            for (cx1, cx2) in col_bounds:
                draw3.rectangle([cx1, 0, cx2, th], outline="#1890ff", width=3) # blue cols

        step3_img.save(public_dir / "pipeline_step3.jpg", quality=85)
        
        # Step 4
        step4_img = table_img.copy()
        draw4 = ImageDraw.Draw(step4_img)
        
        # Draw structure grid on Step 4 as background
        for (ry1, ry2) in row_bounds:
            draw4.rectangle([0, ry1, tw, ry2], outline="#52c41a", width=3) # green rows
        for (cx1, cx2) in col_bounds:
            draw4.rectangle([cx1, 0, cx2, th], outline="#1890ff", width=3) # blue cols

        # Draw OCR red boxes on top
        for o in ocr_items:
            draw4.rectangle([o["x1"], o["y1"], o["x2"], o["y2"]], outline="#ff4d4f", width=2)
        step4_img.save(public_dir / "pipeline_step4.jpg", quality=85)

if __name__ == "__main__":
    generate_images()
