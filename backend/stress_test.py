import time
import sys
import shutil
import uuid
from pathlib import Path
from PIL import Image
import numpy as np

sys.path.append("/app")
from app.services.pipeline import StatementExtractor
from app.services.storage import job_root

def run_stress_test():
    extractor = StatementExtractor()
    test_dir = Path("/app/TestFolders/TEST GPM+Mandiri")
    
    files = list(test_dir.glob("*"))
    # Also create some JPGs from PNGs for testing
    png_files = [f for f in files if f.suffix.lower() == '.png']
    for i, png in enumerate(png_files[:3]):
        jpg_path = png.with_suffix('.jpg')
        if not jpg_path.exists():
            Image.open(png).convert('RGB').save(jpg_path)
            files.append(jpg_path)
            
    # Duplicate the list to simulate 100+ files
    files = files * 2 
    
    print(f"Starting stress test with {len(files)} files...")
    
    results = []
    start_total = time.time()
    
    for idx, filepath in enumerate(files):
        print(f"[{idx+1}/{len(files)}] Processing {filepath.name}...", end=" ", flush=True)
        
        try:
            start_file = time.time()
            job_id = str(uuid.uuid4())
            original_dir = job_root(job_id) / "original"
            original_dir.mkdir(parents=True, exist_ok=True)
            
            # Copy file to simulate upload
            dest_path = original_dir / filepath.name
            shutil.copy2(filepath, dest_path)
            
            # Run full extraction pipeline
            res = extractor.extract(job_id)
                    
            elapsed = time.time() - start_file
            print(f"SUCCESS ({elapsed:.2f}s) - {res['page_count']} pages, {res['row_count']} rows")
            results.append({
                "file": filepath.name,
                "type": filepath.suffix.lower(),
                "status": "success",
                "time": elapsed,
                "rows": res['row_count']
            })
            
            # Cleanup
            shutil.rmtree(job_root(job_id))
            
        except Exception as e:
            print(f"FAILED: {e}")
            results.append({
                "file": filepath.name,
                "type": filepath.suffix.lower(),
                "status": "failed",
                "error": str(e)
            })

    total_time = time.time() - start_total
    
    success_count = sum(1 for r in results if r['status'] == 'success')
    failed_count = sum(1 for r in results if r['status'] == 'failed')
    
    pdf_times = [r['time'] for r in results if r['status'] == 'success' and r['type'] == '.pdf']
    png_times = [r['time'] for r in results if r['status'] == 'success' and r['type'] == '.png']
    jpg_times = [r['time'] for r in results if r['status'] == 'success' and r['type'] == '.jpg']
    
    print("\n" + "="*50)
    print("STRESS TEST RESULTS")
    print("="*50)
    print(f"Total Files Processed: {len(results)}")
    print(f"Total Time: {total_time:.2f}s")
    print(f"Success: {success_count} | Failed: {failed_count}")
    print(f"Avg Time (PDF): {np.mean(pdf_times):.2f}s" if pdf_times else "Avg Time (PDF): N/A")
    print(f"Avg Time (PNG): {np.mean(png_times):.2f}s" if png_times else "Avg Time (PNG): N/A")
    print(f"Avg Time (JPG): {np.mean(jpg_times):.2f}s" if jpg_times else "Avg Time (JPG): N/A")
    print("="*50)

if __name__ == "__main__":
    run_stress_test()
