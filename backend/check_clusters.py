import sys
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

sys.path.append("/app")
from app.services.pipeline import StatementExtractor
from pdf2image import convert_from_path

extractor = StatementExtractor()
pdf_path = Path("/app/TestFolders/TestOnWeb/Test_RekeningKoranin.pdf")
pages = convert_from_path(str(pdf_path), dpi=150)
page_img = pages[0]
table_boxes = extractor.table_model(page_img, conf=0.5)[0].boxes
box = table_boxes[0].xyxy[0].cpu().numpy()
table_img = page_img.crop(box.tolist())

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
            
sorted_ocr = sorted(ocr_items, key=lambda o: o["yc"])
clusters = [[sorted_ocr[0]]]
for o in sorted_ocr[1:]:
    if o["yc"] - clusters[-1][-1]["yc"] > 15:
        clusters.append([o])
    else:
        clusters[-1].append(o)

print(f"Total clusters: {len(clusters)}")
for i, c in enumerate(clusters):
    print(f"Cluster {i}: {[o['text'] for o in c]}")
