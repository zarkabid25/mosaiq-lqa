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
    
    if [ "$subdir" != "" ]; then
        # Go into subdirectory
        cd "$subdir"
        # Find all py files excluding init
        if [ -n "$exclude" ]; then
            cat *.py | grep -v "$exclude" | sort > "../${subdir}_consolidated.tmp"
        else
            cat *.py | grep -v "__init__.py" | sort > "../${subdir}_consolidated.tmp"
        fi
        # Go back to parent
        cd ..
        # Move temp file to final location
        mv "${subdir}_consolidated.tmp" "$app_name/${subdir}.py"
        echo "   ✅ Created: $app_name/${subdir}.py"
    fi
    
    echo ""
}

# Consolidate each app
echo "🔹 apps/clients"
consolidate_app "clients" "clients/serializers" "clients/views"
consolidate_app "clients" "clients/views" ""
echo "✅ clients app completed"
echo ""

echo "🔹 apps/documents"
consolidate_app "documents" "documents/serializers" "documents/views"
echo "✅ documents app completed"
echo ""

echo "🔹 apps/jobs"
consolidate_app "jobs" "jobs/serializers" "jobs/views"
echo "✅ jobs app completed"
echo ""

echo "🔹 apps/languages"
consolidate_app "languages" "languages/serializers" "languages/views"
echo "✅ languages app completed"
echo ""

echo "🔹 apps/lqa"
consolidate_app "lqa" "" ""  # LQA has no serializers subdirectory
consolidate_app "lqa" "lqa/views" ""
echo "✅ lqa app completed"
echo ""

echo "🔹 apps/projects"
consolidate_app "projects" "projects/serializers" "projects/views"
echo "✅ projects app completed"
echo ""

echo "🔹 apps/quality"
consolidate_app "quality" "quality/serializers" "quality/views"
echo "✅ quality app completed"
echo ""

echo "🔹 apps/style_guide"
consolidate_app "style_guide" "style_guide/serializers" "style_guide/views"
echo "✅ style_guide app completed"
echo ""

echo "🔹 apps/term_base"
consolidate_app "term_base" "term_base/serializers" "term_base/views"
echo "✅ term_base app completed"
echo ""

echo "🔹 apps/users"
consolidate_app "users" "users/serializers" "users/views"
echo "✅ users app completed"
echo ""

echo "🔹 apps/vendors"
consolidate_app "vendors" "vendors/serializers" "vendors/views"
echo "✅ vendors app completed"
echo ""

echo "🔹 apps/ai_providers"
consolidate_app "ai_providers" "ai_providers/serializers" "ai_providers/views"
echo "✅ ai_providers app completed"
echo ""

echo "🔹 apps/authentication"
# Already consolidated above - skip views as we manually did it
consolidate_app "authentication" "authentication/serializers" ""  # Only consolidate serializers
echo "✅ authentication serializers completed"
echo ""

echo ""
echo "========================================================="
echo "CONOLIDATION COMPLETE!"
echo "========================================================="
