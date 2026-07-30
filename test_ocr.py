import sys
import logging
from app.services.pipeline import StatementExtractor
from PIL import Image

logging.basicConfig(level=logging.DEBUG, stream=sys.stdout)
pipeline = StatementExtractor()
image = Image.open('/tmp/media.png').convert('RGB')
table_boxes = pipeline._predict(image, pipeline.table_model, conf=0.35, max_det=3)
for box in table_boxes:
    table_image = image.crop(box.xyxy)
    structure_boxes = pipeline._predict(table_image, pipeline.structure_model, conf=0.25, max_det=100)
    
    col_boxes = [box for box in structure_boxes if box.cls == 0]
    col_boxes.sort(key=lambda b: b.xyxy[0])
    for i, cb in enumerate(col_boxes):
        print(f"Col box {i}: {cb.xyxy}")
        
    rows = pipeline._extract_table_rows(table_image, structure_boxes, 'MANDIRI')
    if rows:
        print("First extracted row:")
        print(rows[0])
    print("FINISHED EXTRACTION")
