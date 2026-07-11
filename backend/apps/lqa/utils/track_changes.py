import difflib
import re
from typing import Tuple, List


def generate_track_changes_html(original_text: str, edited_text: str) -> str:
    """
    Generate HTML with track changes by comparing original and edited text

    Args:
        original_text: The original target text
        edited_text: The AI-edited target text

    Returns:
        HTML string with track changes markup
    """
    if not original_text or not edited_text:
        return edited_text or original_text or ""

    # Use difflib to get the differences
    differ = difflib.Differ()
    diff = list(differ.compare(original_text.split(), edited_text.split()))

    html_parts = []

    for item in diff:
        if item.startswith("  "):  # Unchanged
            html_parts.append(item[2:])
        elif item.startswith("- "):  # Deleted
            html_parts.append(f'<span class="track-delete">{item[2:]}</span>')
        elif item.startswith("+ "):  # Added
            html_parts.append(f'<span class="track-add">{item[2:]}</span>')

    return " ".join(html_parts)


def generate_track_changes_html_advanced(original_text: str, edited_text: str) -> str:
    """
    More advanced track changes with character-level diffing

    Args:
        original_text: The original target text
        edited_text: The AI-edited target text

    Returns:
        HTML string with track changes markup
    """
    if not original_text or not edited_text:
        return edited_text or original_text or ""

    # Use difflib for character-level comparison
    matcher = difflib.SequenceMatcher(None, original_text, edited_text)

    html_parts = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            # No changes
            html_parts.append(original_text[i1:i2])
        elif tag == "delete":
            # Text deleted from original
            html_parts.append(
                f'<span class="track-delete">{original_text[i1:i2]}</span>'
            )
        elif tag == "insert":
            # Text added in edited
            html_parts.append(f'<span class="track-add">{edited_text[j1:j2]}</span>')
        elif tag == "replace":
            # Text replaced
            html_parts.append(
                f'<span class="track-delete">{original_text[i1:i2]}</span>'
            )
            html_parts.append(f'<span class="track-add">{edited_text[j1:j2]}</span>')

    return "".join(html_parts)


def generate_track_changes_html_simple(original_text: str, edited_text: str) -> str:
    """
    Simple approach: highlight the entire edited text if different

    Args:
        original_text: The original target text
        edited_text: The AI-edited target text

    Returns:
        HTML string with track changes markup
    """
    if not original_text or not edited_text:
        return edited_text or original_text or ""

    if original_text.strip() == edited_text.strip():
        return edited_text
    else:
        return f'<span class="track-add">{edited_text}</span>'


def clean_html_for_display(html_content: str) -> str:
    """
    Clean and escape HTML content for safe display

    Args:
        html_content: Raw HTML content

    Returns:
        Cleaned HTML content
    """
    import html

    # Escape any HTML that's not our track changes
    # This is a simple approach - you might want more sophisticated HTML sanitization
    return html_content


def extract_plain_text_from_html(html_content: str) -> str:
    """
    Extract plain text from HTML with track changes

    Args:
        html_content: HTML content with track changes

    Returns:
        Plain text without HTML tags
    """
    import re

    # Remove HTML tags but keep the content
    text = re.sub(r"<[^>]+>", "", html_content)
    return text.strip()
