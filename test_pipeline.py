from app.services.pipeline import StatementExtractor
from PIL import Image
import sys

pipeline = StatementExtractor()
img_path = sys.argv[1]
image = Image.open(img_path).convert("RGB")

table_boxes = pipeline._predict(image, pipeline.table_model, conf=0.35, max_det=3)
print(f"Detected {len(table_boxes)} tables")

for box in table_boxes:
    table_image = image.crop(box.xyxy)
    
    # Use Stage 2 YOLOv12 Structure Detector to find rows (cls=1) and columns (cls=0)
    structure_boxes = pipeline._predict(table_image, pipeline.structure_model, conf=0.25, max_det=100)
    
    rows = pipeline._extract_table_rows(table_image, structure_boxes, "MANDIRI")
    print(f"Extracted {len(rows)} rows from this table using pipeline class!")
    for r in rows:
        print(r)

