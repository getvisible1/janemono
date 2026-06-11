"""
Implementation Guide Markdown → Formatted DOCX Converter

Converts a markdown implementation guide into a properly formatted DOCX with:
- Real headings (H1-H4)
- Bold, italic, inline code formatting
- Red text for FIND/DELETE blocks
- Green text for PASTE/ADD blocks
- Bullet and numbered lists
- Code blocks in Consolas
- Horizontal rules
- No raw markdown artifacts

Usage:
    python tools/md_to_docx.py <input.md> [--output output.docx]
    python tools/md_to_docx.py <input.md> --upload --title "Doc Title" [--folder FOLDER_ID]

Part of the implementation guide pipeline. Called automatically by the generator
when --docx flag is used, or standalone for manual conversions.
"""

import sys
import re
import json
import os
import argparse
import tempfile
import urllib.request
import zipfile
import importlib.util
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


def _shade_pink(paragraph):
    """Apply light pink background shading to a paragraph (for Critical Issues body)."""
    try:
        shading = OxmlElement('w:shd')
        shading.set(qn('w:fill'), 'FFE4E8')  # Lighter pink for body (heading is FFB6C1)
        shading.set(qn('w:val'), 'clear')
        paragraph.paragraph_format.element.get_or_add_pPr().append(shading)
    except Exception:
        pass


def _shade_green(paragraph):
    """Apply light green background shading to summary callouts."""
    try:
        shading = OxmlElement('w:shd')
        shading.set(qn('w:fill'), 'EAF6EA')
        shading.set(qn('w:val'), 'clear')
        paragraph.paragraph_format.element.get_or_add_pPr().append(shading)
    except Exception:
        pass


def _shade_blue(paragraph):
    """Apply light blue background shading to DB ID lines."""
    try:
        shading = OxmlElement('w:shd')
        shading.set(qn('w:fill'), 'DDEBF7')
        shading.set(qn('w:val'), 'clear')
        paragraph.paragraph_format.element.get_or_add_pPr().append(shading)
    except Exception:
        pass


ACTIONABLE_GREEN_PATTERNS = [
    re.compile(r'^\s*(?:[-*+]\s+)?(?:SUGGESTED|AFTER|REPLACE WITH|ADD THIS|ADD AFTER|ADD BEFORE|ADD AS|PASTE THIS|WHAT YOU NEED TO DO|ADD APPROXIMATELY|WHERE)\b', re.I),
    re.compile(r'^\s*(?:[-*+]\s+)?(?:NEW H1|NEW H2|NEW TITLE|NEW META|RECOMMENDED TITLE|RECOMMENDED META)\b', re.I),
    re.compile(r'^\s*(?:[-*+]\s+)?(?:PLACEMENT|ANCHOR TEXT|LINK TO|INSERT THIS)\b', re.I),
]

DB_ID_LINE_PATTERN = re.compile(r'\bDB IDs?(?:\s*\([^)]+\))?:', re.I)
REQUIRED_DOCX_STYLE_FILLS = {
    'DDEBF7': 'DB ID blue shading',
    'EAF6EA': 'action/summary green shading',
}


def _is_actionable_green_line(text):
    clean = (text or '').strip()
    if not clean:
        return False
    clean = re.sub(r'^>\s*', '', clean)
    clean = clean.replace('**', '')
    return any(pattern.search(clean) for pattern in ACTIONABLE_GREEN_PATTERNS)


def _is_db_id_line(text):
    clean = (text or '').strip()
    if not clean:
        return False
    clean = re.sub(r'^>\s*', '', clean)
    clean = clean.replace('**', '')
    return bool(DB_ID_LINE_PATTERN.search(clean))


def _is_markdown_table_row(text):
    clean = (text or '').strip()
    return clean.startswith('|') and clean.endswith('|') and clean.count('|') >= 2


def _is_markdown_table_separator(text):
    if not _is_markdown_table_row(text):
        return False
    cells = [cell.strip() for cell in text.strip().strip('|').split('|')]
    if not cells:
        return False
    return all(re.match(r'^:?-{3,}:?$', cell or '') for cell in cells)


def _parse_markdown_table_row(text):
    return [cell.strip() for cell in text.strip().strip('|').split('|')]


def _shade_cell(cell, fill):
    try:
        tc_pr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement('w:shd')
        shd.set(qn('w:fill'), fill)
        shd.set(qn('w:val'), 'clear')
        tc_pr.append(shd)
    except Exception:
        pass


def _render_markdown_table(doc, table_lines):
    rows = [_parse_markdown_table_row(line) for line in table_lines if not _is_markdown_table_separator(line)]
    if not rows:
        return False
    max_cols = max(len(row) for row in rows)
    if max_cols < 2:
        return False
    table = doc.add_table(rows=len(rows), cols=max_cols)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    try:
        table.style = 'Table Grid'
    except Exception:
        pass
    for r_idx, row in enumerate(rows):
        for c_idx in range(max_cols):
            cell = table.cell(r_idx, c_idx)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
            text = row[c_idx] if c_idx < len(row) else ''
            cell.text = ''
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            add_formatted_runs(p, text, force_bold=(r_idx == 0))
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(8.5)
            if r_idx == 0:
                _shade_cell(cell, 'D9EAF7')
    doc.add_paragraph()
    return True


def _set_doc_layout(doc):
    for section in doc.sections:
        section.top_margin = Inches(0.65)
        section.bottom_margin = Inches(0.65)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)


def _is_slack_cta(text):
    return '@[REDACTED_NAME] on Slack' in (text or '')


def _resolve_image_path(src):
    src = (src or '').strip()
    if not src:
        return None

    lower = src.lower()
    if lower.startswith(('http://', 'https://')):
        suffix = os.path.splitext(lower.split('?', 1)[0])[1] or '.img'
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        tmp.close()
        try:
            request = urllib.request.Request(
                src,
                headers={
                    'User-Agent': 'Mozilla/5.0 (compatible; [REDACTED_NAME]DocxConverter/1.0)',
                    'Accept': 'image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8',
                },
            )
            with urllib.request.urlopen(request, timeout=20) as response, open(tmp.name, 'wb') as out:
                out.write(response.read())
            src = tmp.name
        except Exception as exc:
            print(f"[WARN] Skipping remote image unavailable for DOCX ({src}): {exc}")
            return None

    if src.lower().endswith('.svg'):
        try:
            import cairosvg  # type: ignore
            png_tmp = tempfile.NamedTemporaryFile(delete=False, suffix='.png')
            png_tmp.close()
            cairosvg.svg2png(url=src, write_to=png_tmp.name)
            return png_tmp.name
        except Exception:
            return None

    return src if os.path.exists(src) else None


def _add_markdown_image(doc, line, width=Inches(2.2)):
    match = re.match(r'^!\[(.*?)\]\((.*?)\)$', (line or '').strip())
    if not match:
        return False
    src = match.group(2).strip()
    image_path = _resolve_image_path(src)
    if not image_path:
        return False
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    try:
        run.add_picture(image_path, width=width)
    except Exception as exc:
        print(f"[WARN] Skipping image that python-docx could not embed ({src}): {exc}")
        return False
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(8)
    return True


def md_to_docx(md_path, docx_path):
    """Convert markdown implementation guide to formatted DOCX"""
    with open(md_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    doc = Document()
    _set_doc_layout(doc)

    # Set default typography
    style = doc.styles['Normal']
    font = style.font
    font.name = 'Aptos'
    font.size = Pt(10.5)

    # Headings: cleaner, more polished hierarchy
    for style_name, size, bold in [
        ('Heading 1', 20, True),
        ('Heading 2', 15, True),
        ('Heading 3', 12.5, True),
        ('Heading 4', 11, True),
    ]:
        try:
            s = doc.styles[style_name]
            s.font.name = 'Aptos Display'
            s.font.size = Pt(size)
            s.font.bold = bold
        except Exception:
            pass

    # Lists inherit body font but stay compact
    for style_name in ['List Bullet', 'List Number']:
        try:
            s = doc.styles[style_name]
            s.font.name = 'Aptos'
            s.font.size = Pt(10.5)
        except Exception:
            pass

    i = 0
    in_critical_section = False  # state: pink-shade body until next non-critical heading
    in_cover = True
    while i < len(lines):
        line = lines[i].rstrip('\n')
        stripped = line.strip()

        # Skip empty lines and excessive blank-line runs to avoid huge vertical whitespace
        if not stripped:
            i += 1
            continue

        # Horizontal rule
        if stripped == '---':
            p = doc.add_paragraph()
            if in_critical_section: _shade_pink(p)
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(6)
            run = p.add_run('─' * 80)
            run.font.color.rgb = RGBColor(200, 200, 200)
            run.font.size = Pt(8)
            if in_cover:
                in_cover = False
            i += 1
            continue

        # Markdown pipe tables (allowed for SW-1 competitor benchmarks) -> real DOCX tables
        if _is_markdown_table_row(stripped):
            table_lines = []
            while i < len(lines) and _is_markdown_table_row(lines[i].strip()):
                table_lines.append(lines[i].strip())
                i += 1
            if _render_markdown_table(doc, table_lines):
                continue
            # If parsing fails, continue with normal line handling for visibility.
            i -= max(len(table_lines) - 1, 0)
            stripped = lines[i].strip()

        # Markdown image
        if _add_markdown_image(doc, stripped):
            i += 1
            continue

        # H1
        if stripped.startswith('# ') and not stripped.startswith('## '):
            h = doc.add_heading(stripped[2:], level=1)
            h.paragraph_format.space_before = Pt(6)
            h.paragraph_format.space_after = Pt(6)
            if in_cover:
                h.alignment = WD_ALIGN_PARAGRAPH.CENTER
            i += 1
            continue

        # H2 — detect PAGE: prefix for yellow highlight, Critical Issues for pink highlight
        if stripped.startswith('## '):
            h2_text = stripped[3:]
            heading = doc.add_heading(h2_text, level=2)
            heading.paragraph_format.space_before = Pt(6)
            heading.paragraph_format.space_after = Pt(4)
            
            # Yellow highlight for page headings (## PAGE: ...)
            if h2_text.startswith('PAGE:'):
                shading = OxmlElement('w:shd')
                shading.set(qn('w:fill'), 'FFFF00')
                shading.set(qn('w:val'), 'clear')
                heading.paragraph_format.element.get_or_add_pPr().append(shading)
            # Pink highlight for Critical Issues sections
            elif 'Critical Issues' in h2_text or 'CRITICAL' in h2_text.upper():
                shading = OxmlElement('w:shd')
                shading.set(qn('w:fill'), 'FFB6C1')  # Light pink
                shading.set(qn('w:val'), 'clear')
                heading.paragraph_format.element.get_or_add_pPr().append(shading)
                in_critical_section = True
            else:
                in_critical_section = False
            if in_cover:
                heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
                
            i += 1
            continue

        # H3
        if stripped.startswith('### '):
            h3_text = stripped[4:]
            h3 = doc.add_heading(h3_text, level=3)
            h3.paragraph_format.space_before = Pt(4)
            h3.paragraph_format.space_after = Pt(2)
            # Pink-shade Critical Issues section heading + activate state for body
            if 'Critical Issues' in h3_text or 'CRITICAL' in h3_text.upper():
                shading = OxmlElement('w:shd')
                shading.set(qn('w:fill'), 'FFB6C1')
                shading.set(qn('w:val'), 'clear')
                h3.paragraph_format.element.get_or_add_pPr().append(shading)
                in_critical_section = True
            else:
                in_critical_section = False
            i += 1
            continue

        # H4
        if stripped.startswith('#### '):
            h4 = doc.add_heading(stripped[5:], level=4)
            h4.paragraph_format.space_before = Pt(3)
            h4.paragraph_format.space_after = Pt(2)
            i += 1
            continue

        # Blockquotes (used for FIND/REPLACE blocks)
        if stripped.startswith('> '):
            block_lines = []
            while i < len(lines) and lines[i].strip().startswith('> '):
                block_lines.append(lines[i].strip()[2:])
                i += 1

            for idx, block_text in enumerate(block_lines):
                if not block_text.strip():
                    continue
                p = doc.add_paragraph()
                if _is_db_id_line(block_text):
                    _shade_blue(p)
                elif _is_actionable_green_line(block_text):
                    _shade_green(p)
                elif in_critical_section:
                    _shade_pink(p)
                p.paragraph_format.left_indent = Inches(0.5)
                p.paragraph_format.space_before = Pt(4 if idx == 0 else 0)
                p.paragraph_format.space_after = Pt(4 if idx == len(block_lines) - 1 else 1)

                upper = block_text.upper()
                if upper.startswith('**SUMMARY:**') or upper.startswith('SUMMARY:'):
                    _shade_green(p)
                    add_formatted_runs(p, block_text, default_color=RGBColor(30, 130, 30))
                elif any(kw in upper for kw in ['DELETE THIS', 'FIND THIS', 'CURRENT']):
                    add_formatted_runs(p, block_text, default_color=RGBColor(180, 30, 30))
                elif any(kw in upper for kw in ['PASTE THIS', 'REPLACE WITH', 'ADD THIS', 'ADD AFTER', 'ADD BEFORE', 'ADD AS']):
                    _shade_green(p)
                    add_formatted_runs(p, block_text, default_color=RGBColor(30, 130, 30))
                else:
                    add_formatted_runs(p, block_text)
            continue

        # Cover metadata bullets become centered text instead of list items
        if in_cover and re.match(r'^- \*\*[^*]+:\*\*\s+.+', stripped):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(2)
            add_formatted_runs(p, stripped[2:])
            i += 1
            continue

        # Code blocks
        if stripped.startswith('```'):
            code_lines = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith('```'):
                code_lines.append(lines[i].rstrip('\n'))
                i += 1
            i += 1  # skip closing ```

            code_text = '\n'.join(code_lines)
            p = doc.add_paragraph()
            if in_critical_section: _shade_pink(p)
            p.paragraph_format.left_indent = Inches(0.3)
            run = p.add_run(code_text)
            run.font.name = 'Consolas'
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(50, 50, 50)
            continue

        # Bullet lists
        if stripped.startswith('- ') or stripped.startswith('* '):
            text = stripped[2:]
            p = doc.add_paragraph(style='List Bullet')
            if _is_db_id_line(text):
                _shade_blue(p)
            elif _is_actionable_green_line(text):
                _shade_green(p)
            elif in_critical_section:
                _shade_pink(p)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.0
            add_formatted_runs(p, text)
            i += 1
            continue

        # Numbered lists
        num_match = re.match(r'^(\d+)\.\s+(.*)', stripped)
        if num_match:
            text = num_match.group(2)
            p = doc.add_paragraph(style='List Number')
            if _is_db_id_line(text):
                _shade_blue(p)
            elif _is_actionable_green_line(text):
                _shade_green(p)
            elif in_critical_section:
                _shade_pink(p)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.0
            add_formatted_runs(p, text)
            i += 1
            continue

        # Checkbox items
        if stripped.startswith('☐ ') or stripped.startswith('**☐'):
            p = doc.add_paragraph()
            if _is_db_id_line(stripped):
                _shade_blue(p)
            elif _is_actionable_green_line(stripped):
                _shade_green(p)
            elif in_critical_section:
                _shade_pink(p)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.0
            add_formatted_runs(p, stripped)
            i += 1
            continue

        # Regular paragraph with inline formatting
        p = doc.add_paragraph()
        if _is_db_id_line(stripped):
            _shade_blue(p)
        elif _is_actionable_green_line(stripped):
            _shade_green(p)
        elif in_critical_section:
            _shade_pink(p)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.0
        if _is_slack_cta(stripped):
            add_formatted_runs(p, stripped, default_color=RGBColor(180, 30, 30), force_bold=True)
        else:
            add_formatted_runs(p, stripped)
        i += 1

    doc.save(docx_path)
    verify_styled_docx(docx_path)
    print(f'DOCX saved: {docx_path} ({os.path.getsize(docx_path):,} bytes)')
    return docx_path


def verify_styled_docx(docx_path):
    """Fail fast if DOCX output looks like minimal/fallback formatting."""
    with zipfile.ZipFile(docx_path) as zf:
        xml = zf.read('word/document.xml').decode('utf-8', errors='ignore')
    shading_count = xml.count('<w:shd')
    failures = []
    if shading_count < 50:
        failures.append(f'only {shading_count} shading tags found')
    for fill, label in REQUIRED_DOCX_STYLE_FILLS.items():
        if f'w:fill="{fill}"' not in xml:
            failures.append(f'missing {label} ({fill})')
    if failures:
        raise RuntimeError('Styled DOCX gate failed: ' + '; '.join(failures))
    return True


def add_formatted_runs(paragraph, text, default_color=None, force_bold=False):
    """Parse markdown inline formatting and add runs with proper styling"""
    parts = re.split(r'(\*\*.*?\*\*|\*.*?\*|`[^`]+`|\[.*?\]\(.*?\))', text)

    for part in parts:
        if not part:
            continue

        # Bold
        if part.startswith('**') and part.endswith('**'):
            run = paragraph.add_run(part[2:-2])
            run.bold = True
            if force_bold:
                run.bold = True
            if default_color:
                run.font.color.rgb = default_color
        # Italic
        elif part.startswith('*') and part.endswith('*') and not part.startswith('**'):
            run = paragraph.add_run(part[1:-1])
            run.italic = True
            if force_bold:
                run.bold = True
            if default_color:
                run.font.color.rgb = default_color
        # Inline code
        elif part.startswith('`') and part.endswith('`'):
            run = paragraph.add_run(part[1:-1])
            run.font.name = 'Consolas'
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor(100, 100, 100)
            if force_bold:
                run.bold = True
        # Link
        elif part.startswith('[') and '](' in part:
            match = re.match(r'\[(.*?)\]\((.*?)\)', part)
            if match:
                link_text = match.group(1)
                link_url = match.group(2)
                run = paragraph.add_run(f'{link_text} ({link_url})')
                run.font.color.rgb = RGBColor(0, 102, 204)
                run.underline = True
                if force_bold:
                    run.bold = True
            else:
                run = paragraph.add_run(part)
                if force_bold:
                    run.bold = True
                if default_color:
                    run.font.color.rgb = default_color
        else:
            run = paragraph.add_run(part)
            if force_bold:
                run.bold = True
            if default_color:
                run.font.color.rgb = default_color


def upload_docx_as_gdoc(docx_path, title, folder_id):
    """Upload DOCX to Google Drive, converting to Google Doc format"""
    import requests

    with open('google-oauth-token.json', 'r') as f:
        token_data = json.load(f)

    # Refresh token
    resp = requests.post('[URL_REDACTED]', data={
        'client_id': token_data['client_id'],
        'client_secret': token_data['client_secret'],
        'refresh_token': token_data['refresh_token'],
        'grant_type': 'refresh_token'
    })
    if resp.status_code != 200:
        print(f'Token refresh failed: {resp.status_code}')
        return None
    access_token = resp.json()['access_token']

    # Multipart upload with conversion
    metadata = {
        'name': title,
        'mimeType': 'application/vnd.google-apps.document',
        'parents': [folder_id]
    }

    boundary = '----[REDACTED_NAME]UploadBoundary'
    meta_json = json.dumps(metadata)

    with open(docx_path, 'rb') as f:
        file_data = f.read()

    body = (
        f'--{boundary}\r\n'
        f'Content-Type: application/json; charset=UTF-8\r\n\r\n'
        f'{meta_json}\r\n'
        f'--{boundary}\r\n'
        f'Content-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document\r\n\r\n'
    ).encode('utf-8') + file_data + f'\r\n--{boundary}--'.encode('utf-8')

    upload_resp = requests.post(
        '[URL_REDACTED]',
        headers={
            'Authorization': f'Bearer {access_token}',
            'Content-Type': f'multipart/related; boundary={boundary}'
        },
        data=body
    )

    if upload_resp.status_code == 200:
        doc_id = upload_resp.json()['id']
        url = f'[URL_REDACTED]'
        print(f'Uploaded: {url}')
        return doc_id
    else:
        print(f'Upload failed: {upload_resp.status_code} {upload_resp.text[:300]}')
        return None


def check_delivery_gate(audit_id, db_path='data/rankings.db'):
    """Check if delivery gate has run and all hooks passed for this audit."""
    import sqlite3
    
    if not os.path.exists(db_path):
        return True  # No DB, assume OK
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Check if delivery_gate_runs table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='delivery_gate_runs'")
        if not cursor.fetchone():
            return True  # Table doesn't exist, assume OK
        
        # Check for any failed hooks for this audit
        cursor.execute("SELECT hook_name, status FROM delivery_gate_runs WHERE audit_id = ? AND status != 'PASS'", (audit_id,))
        failed_hooks = cursor.fetchall()
        
        conn.close()
        
        if failed_hooks:
            print(f"❌ DELIVERY BLOCKED: Run delivery-gate.py first — hooks not all green.")
            print(f"   Failed hooks for audit {audit_id}:")
            for hook_name, status in failed_hooks:
                print(f"     • {hook_name}: {status}")
            return False
        
        return True
        
    except Exception as e:
        print(f"Warning: Could not check delivery gate status: {e}")
        return True  # Assume OK if check fails


def apply_visual_polish(docx_path):
    """Run the approved visual-polish pass over a generated implementation DOCX."""
    polish_path = Path(__file__).resolve().parent / 'docx_visual_polish.py'
    spec = importlib.util.spec_from_file_location('docx_visual_polish_module', polish_path)
    process_doc = None
    if spec and spec.loader:
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        process_doc = getattr(module, 'process_doc', None)
    if not process_doc:
        raise ImportError(f'Could not load visual polish processor from {polish_path}')

    final_path = Path(docx_path)
    tmp_path = final_path.with_suffix('.polished.tmp.docx')
    try:
        process_doc(str(final_path), str(tmp_path))
        os.replace(tmp_path, final_path)
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass

def main():
    parser = argparse.ArgumentParser(description='Convert implementation guide MD to formatted DOCX')
    parser.add_argument('input', help='Input markdown file')
    parser.add_argument('--output', '-o', help='Output DOCX path (default: same name with .docx)')
    parser.add_argument('--upload', action='store_true', help='Upload to Google Drive as Google Doc')
    parser.add_argument('--title', help='Google Doc title (required with --upload)')
    parser.add_argument('--folder', default='1EdfwB2d3Q3ORrAazlO4fallty9RVoo4H',
                       help='Google Drive folder ID (default: [REDACTED_NAME] SEO folder)')
    parser.add_argument('--audit-id', type=int, help='Audit ID for delivery gate check')
    parser.add_argument('--skip-gate-check', action='store_true', help='Skip delivery gate check')
    parser.add_argument('--skip-visual-polish', action='store_true', help='Skip final visual polish pass')

    args = parser.parse_args()
    
    # Check delivery gate unless explicitly skipped
    if not args.skip_gate_check and args.audit_id:
        if not check_delivery_gate(args.audit_id):
            sys.exit(1)

    # Determine output path
    if args.output:
        docx_path = args.output
    else:
        docx_path = os.path.splitext(args.input)[0] + '.docx'

    # Convert
    md_to_docx(args.input, docx_path)
    if not args.skip_visual_polish:
        apply_visual_polish(docx_path)

    # Upload if requested
    if args.upload:
        if not args.title:
            # Auto-generate title from filename
            basename = os.path.splitext(os.path.basename(args.input))[0]
            args.title = basename.replace('-', ' ').replace('_', ' ').title()
        upload_docx_as_gdoc(docx_path, args.title, args.folder)


if __name__ == '__main__':
    main()
