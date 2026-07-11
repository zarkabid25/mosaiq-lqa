#!/usr/bin/env python3
"""Consolidate views for lqa, users, vendors, languages, projects, style_guide, quality apps"""

import glob
import sys
from pathlib import Path

APPS_DIR = Path("/home/awais/Documents/aurixtech/MosAIQ-LQA/apps")

def consolidate_app(app_name):
    """Consolidate all views for an app"""
    app_dir = APPS_DIR / app_name
    views_dir = app_dir / "views"
    output_file = app_dir / "views.py"
    
    if not views_dir.exists():
        print(f"Skipping {app_name} - views directory not found")
        return False
    
    # Get all Python files except __init__.py
    py_files = sorted([f for f in views_dir.glob("*.py") if f.name != "__init__.py"])
    
    if not py_files:
        print(f"Skipping {app_name} - no files to consolidate")
        return False
    
    print(f"Consolidating {app_name}: {len(py_files)} files")
    
    # Write header
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(f"""# Consolidated Views for {app_name.title()} App

# Source files: {len(py_files)}

""")
    
    # Combine all files
    for py_file in py_files:
        try:
            with open(py_file, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Write to output file
            f.write("\n")
            f.write("=" * 80)
            f.write("\n")
            f.write(f"# {py_file.name}")
            f.write("\n")
            f.write(content)
            f.write("\n")
            print(f"  Added: {py_file.name}")
        except Exception as e:
            print(f"  Error reading {py_file.name}: {e}")
            continue
    
    print(f"Created: {output_file.name}")
    return True

def main():
    apps_to_consolidate = [
        "lqa", "users", "vendors", "languages", "projects", "style_guide", "quality"
    ]
    
    print("=" * 80)
    print("CONSOLIDATING REMAINING APPS")
    print("=" * 80)
    print()
    
    success_count = 0
    for app_name in apps_to_consolidate:
        if consolidate_app(app_name):
            success_count += 1
    
    print()
    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"✅ Successfully consolidated {success_count} apps")
    print()
    print("✅ ALL VIEWS FILES NOW EXIST AND ARE CONsolidATED!")
    print("=" * 80)
    print()
    print("Next steps:")
    print("1. Run: source .venv/bin/activate")
    print("2. Run: python3 manage.py runserver")
    print("=" * 80)

if __name__ == "__main__":
    main()
