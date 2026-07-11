#!/usr/bin/env python3
"""
Script to update AI model names in the production repo at:
  /home/awais/Documents/aurixtech/production/mosaiq-lqa/backend

Changes applied:
  Anthropic : claude-sonnet-4-5-20250929 → claude-sonnet-4-6  (new model)
              claude-sonnet-4-6 added to all mappings / lists
  OpenAI    : add gpt-5.4, gpt-5.4-mini, gpt-5.3-codex; default gpt-4 → gpt-5.4
              gpt-5.4-pro excluded (Responses API only, not Chat Completions)
  Gemini    : gemini-3.1-flash-lite-preview → gemini-3.1-flash-lite
              add gemini-3-flash-preview, gemini-2.5-flash, gemini-2.5-flash-lite
  Style-guide OpenAI service: hardcoded gpt-4o → settings-driven gpt-5.4
"""

import sys
from pathlib import Path

PROD = Path("/home/awais/Documents/aurixtech/production/mosaiq-lqa/backend")

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def replace_in_file(rel_path: str, old: str, new: str, required: bool = True) -> bool:
    path = PROD / rel_path
    if not path.exists():
        print(f"  [SKIP]  {rel_path}  — file not found")
        return False
    text = path.read_text()
    if old not in text:
        if required:
            print(f"  [WARN]  {rel_path}  — pattern not found:\n    {old!r}")
        return False
    path.write_text(text.replace(old, new, 1))
    print(f"  [OK]    {rel_path}")
    return True


def replace_all_in_file(rel_path: str, old: str, new: str) -> int:
    path = PROD / rel_path
    if not path.exists():
        print(f"  [SKIP]  {rel_path}  — file not found")
        return 0
    text = path.read_text()
    count = text.count(old)
    if count == 0:
        print(f"  [WARN]  {rel_path}  — pattern not found: {old!r}")
        return 0
    path.write_text(text.replace(old, new))
    print(f"  [OK]    {rel_path}  ({count} replacement(s))")
    return count


# ---------------------------------------------------------------------------
# 1. apps/ai_providers/models.py  — DEFAULT_PROVIDER_MODELS
# ---------------------------------------------------------------------------
print("\n=== apps/ai_providers/models.py ===")

replace_in_file(
    "apps/ai_providers/models.py",
    '''\
    "openai": [
        "gpt-5",
        "gpt-5.1",
        "gpt-5.2",
    ],
    "anthropic": [
        "claude-opus-4-6",
        "claude-sonnet-4-5-20250929",
        "claude-haiku-4-5-20251001",
    ],
    "google": [
        "gemini-3.1-flash-lite-preview",
        "gemini-3.1-pro-preview",
    ],''',
    '''\
    "openai": [
        "gpt-5.4",
        "gpt-5.4-mini",
        "gpt-5.3-codex",
        "gpt-5.2",
        "gpt-5.1",
        "gpt-5",
    ],
    "anthropic": [
        "claude-opus-4-6",
        "claude-sonnet-4-6",
        "claude-haiku-4-5-20251001",
    ],
    "google": [
        "gemini-3.1-pro-preview",
        "gemini-3.1-flash-lite",
        "gemini-3-flash-preview",
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
    ],''',
)

# ---------------------------------------------------------------------------
# 2. apps/lqa/llm/anthropic_provider.py
# ---------------------------------------------------------------------------
print("\n=== apps/lqa/llm/anthropic_provider.py ===")

ANTHROPIC = "apps/lqa/llm/anthropic_provider.py"

# 2a. Default when model_name is falsy
replace_in_file(
    ANTHROPIC,
    'return "claude-sonnet-4-5-20250929"\n        \n        model_lower',
    'return "claude-sonnet-4-6"\n\n        model_lower',
)
# fallback if formatting differs (no trailing spaces)
replace_in_file(
    ANTHROPIC,
    'return "claude-sonnet-4-5-20250929"\n\n        model_lower',
    'return "claude-sonnet-4-6"\n\n        model_lower',
    required=False,
)

# 2b. Add claude-sonnet-4-6 entries + remap old sonnet-4-5 entries in model_mapping
replace_in_file(
    ANTHROPIC,
    '''\
            # Claude 4.x models
            "claude-sonnet-4.5": "claude-sonnet-4-5-20250929",
            "claude-sonnet-4-5": "claude-sonnet-4-5-20250929",
            "claude-opus-4.5": "claude-opus-4-6",''',
    '''\
            # Claude 4.6 sonnet
            "claude-sonnet-4-6": "claude-sonnet-4-6",
            "claude-sonnet-4.6": "claude-sonnet-4-6",

            # Claude 4.x models (legacy → new sonnet-4-6)
            "claude-sonnet-4.5": "claude-sonnet-4-6",
            "claude-sonnet-4-5": "claude-sonnet-4-6",
            "claude-sonnet-4-5-20250929": "claude-sonnet-4-6",
            "claude-opus-4.5": "claude-opus-4-6",''',
)

# 2c. Fallback warning messages — sonnet partial match
replace_all_in_file(
    ANTHROPIC,
    'defaulting to claude-sonnet-4-5-20250929',
    'defaulting to claude-sonnet-4-6',
)
replace_all_in_file(
    ANTHROPIC,
    'return "claude-sonnet-4-5-20250929"',
    'return "claude-sonnet-4-6"',
)

# 2d. Default in _process_single_prompt
replace_in_file(
    ANTHROPIC,
    'config.get("model", "claude-sonnet-4-5-20250929")',
    'config.get("model", "claude-sonnet-4-6")',
)

# 2e. valid_models list in validate_config
replace_in_file(
    ANTHROPIC,
    '            "claude-sonnet-4-5-20250929",\n            "claude-haiku-4-5-20251001",\n            "claude-3-5-opus-20241022",',
    '            "claude-sonnet-4-6",\n            "claude-haiku-4-5-20251001",\n            "claude-3-5-opus-20241022",',
)

# 2f. supported_models in get_provider_info
replace_in_file(
    ANTHROPIC,
    '                "claude-sonnet-4-5-20250929",\n                "claude-haiku-4-5-20251001",\n                "claude-3-5-opus-20241022",',
    '                "claude-sonnet-4-6",\n                "claude-haiku-4-5-20251001",\n                "claude-3-5-opus-20241022",',
)

# 2g. model_aliases in get_provider_info
replace_in_file(
    ANTHROPIC,
    '"claude-sonnet": "claude-sonnet-4-5-20250929"',
    '"claude-sonnet": "claude-sonnet-4-6"',
)

# ---------------------------------------------------------------------------
# 3. apps/lqa/llm/openai_provider.py
# ---------------------------------------------------------------------------
print("\n=== apps/lqa/llm/openai_provider.py ===")

OPENAI_LLM = "apps/lqa/llm/openai_provider.py"

# 3a. Default model in _process_single_prompt
replace_in_file(OPENAI_LLM, 'model=config.get("model", "gpt-4"),', 'model=config.get("model", "gpt-5.4"),')

# 3b. valid_models list in validate_config
replace_in_file(
    OPENAI_LLM,
    '''\
            "gpt-5.2",
            "gpt-5.1",
            "gpt-5",
            "gpt-4",
            "gpt-4-turbo",''',
    '''\
            "gpt-5.4",
            "gpt-5.4-mini",
            "gpt-5.3-codex",
            "gpt-5.2",
            "gpt-5.1",
            "gpt-5",
            "gpt-4",
            "gpt-4-turbo",''',
)

# 3c. supported_models list in get_provider_info
replace_in_file(
    OPENAI_LLM,
    '''\
                "gpt-5.2",
                "gpt-5.1",
                "gpt-5",
                "gpt-4",
                "gpt-4-turbo",''',
    '''\
                "gpt-5.4",
                "gpt-5.4-mini",
                "gpt-5.3-codex",
                "gpt-5.2",
                "gpt-5.1",
                "gpt-5",
                "gpt-4",
                "gpt-4-turbo",''',
)

# ---------------------------------------------------------------------------
# 4. apps/lqa/llm/gemini_provider.py
# ---------------------------------------------------------------------------
print("\n=== apps/lqa/llm/gemini_provider.py ===")

GEMINI_LLM = "apps/lqa/llm/gemini_provider.py"

# 4a. Default in _process_single_prompt
replace_in_file(GEMINI_LLM, 'config.get("model", "gemini-3.1-flash-lite-preview")', 'config.get("model", "gemini-3.1-flash-lite")')

# 4b. valid_models list
replace_in_file(
    GEMINI_LLM,
    '''\
            "gemini-3.1-flash-lite-preview",
            "gemini-3.1-pro-preview",''',
    '''\
            "gemini-3.1-pro-preview",
            "gemini-3.1-flash-lite",
            "gemini-3-flash-preview",
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",''',
)

# 4c. supported_models list
replace_in_file(
    GEMINI_LLM,
    '''\
                "gemini-3.1-flash-lite-preview",
                "gemini-3.1-pro-preview",''',
    '''\
                "gemini-3.1-pro-preview",
                "gemini-3.1-flash-lite",
                "gemini-3-flash-preview",
                "gemini-2.5-flash",
                "gemini-2.5-flash-lite",''',
)

# ---------------------------------------------------------------------------
# 5. apps/lqa/llm/provider_factory.py
# ---------------------------------------------------------------------------
print("\n=== apps/lqa/llm/provider_factory.py ===")

FACTORY = "apps/lqa/llm/provider_factory.py"
replace_in_file(FACTORY, '"OPENAI_MODEL", "gpt-4")', '"OPENAI_MODEL", "gpt-5.4")')
replace_in_file(FACTORY, '"GEMINI_MODEL", "gemini-3.1-flash-lite-preview")', '"GEMINI_MODEL", "gemini-3.1-flash-lite")')

# ---------------------------------------------------------------------------
# 6. apps/lqa/utils/ai_utils.py
# ---------------------------------------------------------------------------
print("\n=== apps/lqa/utils/ai_utils.py ===")

AI_UTILS = "apps/lqa/utils/ai_utils.py"

# 6a. Default in normalize_claude_model
replace_in_file(AI_UTILS, 'return "claude-sonnet-4-5-20250929"\n    key', 'return "claude-sonnet-4-6"\n    key')
replace_in_file(AI_UTILS, "return \"claude-sonnet-4-5-20250929\"\n    key", "return \"claude-sonnet-4-6\"\n    key", required=False)

# 6b. Add sonnet-4-6 entries + remap old sonnet-4-5 in CLAUDE_MODEL_MAPPING
replace_in_file(
    AI_UTILS,
    '''\
    "claude-sonnet-4.5": "claude-sonnet-4-5-20250929",
    "claude-sonnet-4-5": "claude-sonnet-4-5-20250929",
    "claude-opus-4.5": "claude-opus-4-6",''',
    '''\
    "claude-sonnet-4-6": "claude-sonnet-4-6",
    "claude-sonnet-4.6": "claude-sonnet-4-6",
    # Legacy sonnet 4.5 → new sonnet 4.6
    "claude-sonnet-4.5": "claude-sonnet-4-6",
    "claude-sonnet-4-5": "claude-sonnet-4-6",
    "claude-sonnet-4-5-20250929": "claude-sonnet-4-6",
    "claude-opus-4.5": "claude-opus-4-6",''',
)

# ---------------------------------------------------------------------------
# 7. apps/style_guide/services/gemini_ai_service.py
# ---------------------------------------------------------------------------
print("\n=== apps/style_guide/services/gemini_ai_service.py ===")

replace_in_file(
    "apps/style_guide/services/gemini_ai_service.py",
    '"GEMINI_MODEL", "gemini-2.5-flash")',
    '"GEMINI_MODEL", "gemini-3.1-flash-lite")',
)

# ---------------------------------------------------------------------------
# 8. apps/style_guide/services/openai_ai_service.py
# ---------------------------------------------------------------------------
print("\n=== apps/style_guide/services/openai_ai_service.py ===")

replace_in_file(
    "apps/style_guide/services/openai_ai_service.py",
    'self.model = "gpt-4o"  # Using GPT-4 Optimized model',
    'self.model = getattr(settings, "OPENAI_MODEL", "gpt-5.4")',
)

# ---------------------------------------------------------------------------
# 9. apps/ai_providers/views.py  — swagger example data
# ---------------------------------------------------------------------------
print("\n=== apps/ai_providers/views.py ===")

VIEWS = "apps/ai_providers/views.py"

replace_in_file(
    VIEWS,
    '"models": ["gpt-5", "gpt-5.1", "gpt-5.2", "gpt-4-turbo", "gpt-4", "gpt-3.5-turbo"]',
    '"models": ["gpt-5.4", "gpt-5.4-mini", "gpt-5.3-codex", "gpt-5.2", "gpt-5.1", "gpt-5"]',
    required=False,
)

replace_in_file(
    VIEWS,
    '"openai": ["gpt-5", "gpt-5.1", "gpt-5.2"],',
    '"openai": ["gpt-5.4", "gpt-5.4-mini", "gpt-5.3-codex", "gpt-5.2"],',
    required=False,
)
replace_in_file(
    VIEWS,
    '"anthropic": ["claude-opus-4-6", "claude-sonnet-4-5-20250929"],',
    '"anthropic": ["claude-opus-4-6", "claude-sonnet-4-6", "claude-haiku-4-5-20251001"],',
    required=False,
)
replace_in_file(
    VIEWS,
    '"google": ["gemini-3.1-flash-lite-preview", "gemini-3.1-pro-preview"],',
    '"google": ["gemini-3.1-pro-preview", "gemini-3.1-flash-lite", "gemini-3-flash-preview", "gemini-2.5-flash"],',
    required=False,
)

# ---------------------------------------------------------------------------
# Done — verify no old names remain in non-migration files
# ---------------------------------------------------------------------------
print("\n=== Verification: checking for leftover old model names ===")

import subprocess

old_patterns = [
    "claude-sonnet-4-5-20250929",
    "gemini-3.1-flash-lite-preview",
    '"gpt-4o"',
]

for pat in old_patterns:
    result = subprocess.run(
        ["grep", "-rn", "--include=*.py",
         "--exclude-dir=migrations", "--exclude-dir=__pycache__",
         pat, str(PROD / "apps")],
        capture_output=True, text=True,
    )
    if result.stdout.strip():
        print(f"\n  [REMAINING] '{pat}':")
        for line in result.stdout.strip().splitlines():
            print(f"    {line}")
    else:
        print(f"  [CLEAN]  '{pat}'")

print("\nDone.")
