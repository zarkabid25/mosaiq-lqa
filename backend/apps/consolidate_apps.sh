#!/bin/bash
set -e

echo "========================================================="
echo "CONSOLIDATING ALL DJANGO APP VIEWS & SERIALIZERS"
echo "========================================================="
echo ""

# Function to consolidate files for an app
consolidate_app() {
    local app_name=$1
    local subdir=$2
    local exclude=$3
    
    echo "📦 Processing: $app_name/$subdir"
    echo "   Files to consolidate: $(ls -1 "$subdir"/*.py 2>/dev/null | grep -v "__init__.py" | wc -l)"
    
    if [ -d "$subdir" ]; then
        # Go into subdirectory
        cd "$subdir"
        
        # Create consolidated file
        if [ -n "$exclude" ]; then
            # Find all py files excluding specified files
            cat $(ls *.py 2>/dev/null | grep -v "$exclude" | grep -v "__init__.py" | sort) > "consolidated_$(basename "$subdir").py.tmp"
        else
            # Find all py files excluding __init__.py
            cat $(ls *.py 2>/dev/null | grep -v "__init__.py" | sort) > "consolidated_$(basename "$subdir").py.tmp"
        fi
        
        # Move temp file to final location
        mv "consolidated_$(basename "$subdir").py.tmp" "$app_name/${subdir}.py"
        echo "   ✅ Created: $app_name/${subdir}.py"
        
        # Go back to parent
        cd ..
    fi
}

# Process each app
echo "🔹 apps/clients"
consolidate_app "clients" "clients/serializers" ""
consolidate_app "clients" "clients/views" ""
echo "✅ clients app completed"
echo ""

echo "🔹 apps/documents"
consolidate_app "documents" "documents/serializers" ""
consolidate_app "documents" "documents/views" ""
echo "✅ documents app completed"
echo ""

echo "🔹 apps/jobs"
consolidate_app "jobs" "jobs/serializers" ""
consolidate_app "jobs" "jobs/views" ""
echo "✅ jobs app completed"
echo ""

echo "🔹 apps/languages"
consolidate_app "languages" "languages/serializers" ""
consolidate_app "languages" "languages/views" ""
echo "✅ languages app completed"
echo ""

echo "🔹 apps/projects"
consolidate_app "projects" "projects/serializers" ""
consolidate_app "projects" "projects/views" ""
echo "✅ projects app completed"
echo ""

echo "🔹 apps/style_guide"
consolidate_app "style_guide" "style_guide/serializers" ""
consolidate_app "style_guide" "style_guide/views" ""
echo "✅ style_guide app completed"
echo ""

echo "🔹 apps/term_base"
consolidate_app "term_base" "term_base/serializers" ""
consolidate_app "term_base" "term_base/views" ""
echo "✅ term_base app completed"
echo ""

echo "🔹 apps/users"
consolidate_app "users" "users/serializers" ""
consolidate_app "users" "users/views" ""
echo "✅ users app completed"
echo ""

echo "🔹 apps/vendors"
consolidate_app "vendors" "vendors/serializers" ""
consolidate_app "vendors" "vendors/views" ""
echo "✅ vendors app completed"
echo ""

echo "🔹 apps/quality"
consolidate_app "quality" "quality/serializers" ""
consolidate_app "quality" "quality/views"
echo "✅ quality app completed"
echo ""

echo "🔹 apps/ai_providers"
consolidate_app "ai_providers" "ai_providers/serializers" ""
consolidate_app "ai_providers" "ai_providers/views"
echo "✅ ai_providers app completed"
echo ""

echo ""
echo "========================================================="
echo "CONSOLIDATION COMPLETE!"
echo "========================================================="
