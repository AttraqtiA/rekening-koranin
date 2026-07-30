from PIL import Image
from paddleocr import PaddleOCR
import numpy as np

img_path = "/app/backend/test.png"
image = Image.open(img_path).convert("RGB")
w, h = image.size
top_crop = image.crop((0, 0, w, int(h * 0.25)))

ocr = PaddleOCR(use_angle_cls=False, lang="en", show_log=False, use_gpu=False)
result = ocr.ocr(np.array(top_crop), cls=False)

for line_group in result or []:
    for line in line_group or []:
        print(line[1][0])
