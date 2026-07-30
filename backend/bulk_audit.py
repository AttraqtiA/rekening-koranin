import os
import time
from pathlib import Path
import csv
from app.services.pipeline import StatementExtractor
from PIL import Image
from pdf2image import convert_from_path
import shutil

TEST_FOLDERS = [
    "/app/TestFolders/GPM",
    "/app/TestFolders/Mandiri scribd",
    "/app/TestFolders/TEST GPM+Mandiri"
]

OUTPUT_CSV = "/app/audit_report.csv"

def run_audit():
    pipeline = StatementExtractor()
    results = []

    for folder in TEST_FOLDERS:
        folder_path = Path(folder)
        if not folder_path.exists():
            print(f"Skipping {folder} (does not exist)")
            continue
        
        print(f"--- Processing folder: {folder} ---")
        for file_path in folder_path.iterdir():
            if not file_path.is_file() or file_path.suffix.lower() not in [".pdf", ".png", ".jpg", ".jpeg"]:
                continue
            
            print(f"Processing {file_path.name}...")
            start_time = time.time()
            error_msg = ""
            row_count = 0
            page_count = 0
            detected_bank = "Unknown"
            
            try:
                if file_path.suffix.lower() == ".pdf":
                    images = convert_from_path(file_path, dpi=250, fmt="png")
                else:
                    images = [Image.open(file_path).convert("RGB")]
                
                page_count = len(images)
                
                # We do a simplified extraction simulation without the Job queue overhead
                for i, image in enumerate(images):
                    if i == 0:
                        metadata = pipeline._detect_metadata(image)
                        detected_bank = metadata.get("Bank", "Unknown")
                    
                    table_boxes = pipeline._predict(image, pipeline.table_model, conf=0.35, max_det=3)
                    for box in table_boxes:
                        table_image = image.crop(box.xyxy)
                        structure_boxes = pipeline._predict(table_image, pipeline.structure_model, conf=0.25, max_det=100)
                        rows = pipeline._extract_table_rows(table_image, structure_boxes, detected_bank)
                        row_count += len(rows)

            except Exception as e:
                error_msg = str(e)
                print(f"Error processing {file_path.name}: {error_msg}")
            
            elapsed = time.time() - start_time
            results.append({
                "Folder": folder_path.name,
                "File": file_path.name,
                "Detected Bank": detected_bank,
                "Pages": page_count,
                "Rows Extracted": row_count,
                "Time (s)": round(elapsed, 2),
                "Error": error_msg
            })
            print(f"  -> Extracted {row_count} rows in {elapsed:.2f}s (Bank: {detected_bank})")

    # Write report
    with open(OUTPUT_CSV, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["Folder", "File", "Detected Bank", "Pages", "Rows Extracted", "Time (s)", "Error"])
        writer.writeheader()
        for r in results:
            writer.writerow(r)
    
    print(f"\nAudit complete. Report saved to {OUTPUT_CSV}")

if __name__ == "__main__":
    run_audit()
