import os
import zipfile
from pathlib import Path

def inspect_original():
    orig_path = Path(r"C:/Users/LENOVO/.gemini/antigravity/brain/c56ad0b9-7e0c-4d6b-9528-fe127f08f3f1/.user_uploaded/media_1794293440689_441e99a8.zip")
    if orig_path.exists():
        with zipfile.ZipFile(orig_path, 'r') as z:
            names = z.namelist()[:10]
            print("Original zip sample entries:")
            for n in names:
                print(" ", n)

def create_frontend_zip():
    base_dir = Path(__file__).resolve().parent
    frontend_dir = base_dir / "frontend"
    output_zip = base_dir / "EduSence.zip"
    
    # Exclude directories and cache
    exclude_dirs = {"node_modules", "dist", ".git", ".vite", "__pycache__"}
    exclude_files = {".DS_Store", "Thumbs.db"}
    
    print(f"Creating {output_zip} from {frontend_dir}...")
    
    file_count = 0
    total_uncompressed_size = 0
    
    with zipfile.ZipFile(output_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zipf:
        for root, dirs, files in os.walk(frontend_dir):
            # Prune excluded directories in-place
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            
            for file in files:
                if file in exclude_files:
                    continue
                file_path = Path(root) / file
                # Relative path from frontend_dir, so the zip has clean root layout
                # E.g., src/App.vue, package.json, etc.
                rel_path = file_path.relative_to(frontend_dir)
                zipf.write(file_path, arcname=str(rel_path).replace("\\", "/"))
                file_count += 1
                total_uncompressed_size += file_path.stat().st_size
                
    zip_size = output_zip.stat().st_size
    print(f"\nDone! Packed {file_count} files.")
    print(f"Uncompressed size: {total_uncompressed_size / (1024*1024):.2f} MB")
    print(f"Zip file size: {zip_size / (1024*1024):.2f} MB ({zip_size} bytes)")
    print(f"Output path: {output_zip}")

def verify_zip():
    base_dir = Path(__file__).resolve().parent
    output_zip = base_dir / "EduSence.zip"
    with zipfile.ZipFile(output_zip, "r") as z:
        names = z.namelist()
        print(f"\nVerification:")
        print(f"Total entries in {output_zip.name}: {len(names)}")
        print("Sample entries:")
        for name in names[:15]:
            print(f"  - {name}")
        # Check node_modules and dist absent
        has_node_modules = any("node_modules" in n for n in names)
        has_dist = any("dist/" in n for n in names)
        print(f"Contains node_modules: {has_node_modules}")
        print(f"Contains dist: {has_dist}")
        # Check essential files
        essentials = ["package.json", "index.html", "src/main.tsx", "src/App.tsx", "src/types/practice.ts"]
        for ess in essentials:
            print(f"Contains {ess}: {ess in names}")

if __name__ == "__main__":
    inspect_original()
    create_frontend_zip()
    verify_zip()
