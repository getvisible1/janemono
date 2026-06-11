#!/usr/bin/env python3
"""Block implementation-ready headline rewrites that skipped keyword/heading gates."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from typing import Any

TEMPLATE_H2_FRAGMENTS = {
    'need help now', 'need service fast', 'request service', 'follow us',
    'happy customers', 'frequently asked questions', 'we offer discounts',
    'still have questions', 'contact ',
}
GENERIC_H2_FRAGMENTS = {
    'issues we diagnose', 'inspection process before repair', 'safety risks',
    'access, and shutoff', 'parts, labor', 'replacement decisions',
    'service deadlines', 'scheduling steps',
}
BANNED_HEADLINE_FRAGMENTS = {
    'expert commercial', 'expert appliance', 'trusted local', 'top-quality',
    'comprehensive solutions',
}
REWRITE_FAMILIES = {'title_rewrite', 'meta_rewrite', 'h1_rewrite', 'h2_rewrite', 'opening_paragraph_rewrite'}


def norm(v: Any) -> str:
    return ' '.join(str(v or '').split()).strip().lower()


def loads(raw: Any) -> Any:
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {}


def has_keyword_target_source(tools: Any, signals: dict[str, Any]) -> bool:
    if isinstance(tools, dict) and tools.get('page_keyword_target_selector'):
        return True
    if isinstance(tools, list) and 'page_keyword_target_selector' in tools:
        return True
    # Newer planning rows store the tool family in source_tools_json and the
    # keyword-map availability in source_signals_json.
    if isinstance(tools, list) and any('rewrite_planning_pipeline' in str(t) for t in tools):
        return bool(signals.get('keyword_target_available'))
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--audit-id', required=True, type=int)
    ap.add_argument('--db', default='data/rankings.db')
    ap.add_argument('--file', help='Optional rendered implementation doc; when provided, only rendered DB IDs are checked')
    args = ap.parse_args()

    rendered_ids: set[int] | None = None
    if args.file:
        try:
            import re
            from pathlib import Path
            doc_text = Path(args.file).read_text(encoding='utf-8', errors='ignore')
            rendered_ids = {int(x) for x in re.findall(r'\b(?:DB ID|Opening DB ID|Task: [^|\n]+ \| DB ID):\s*(\d+)\b', doc_text)}
        except Exception:
            rendered_ids = None

    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        """
        SELECT id, page_url, action_family, action_type, current_text, suggested_text,
               source_tools_json, source_signals_json, status
        FROM implementation_actions
        WHERE audit_id = ?
          AND action_family IN ('title_rewrite','meta_rewrite','h1_rewrite','h2_rewrite','opening_paragraph_rewrite')
          AND COALESCE(status, 'planned') IN ('planned','approved','pending')
        """,
        (args.audit_id,),
    ).fetchall()

    keyed_source_ok: dict[tuple[str, str, str], bool] = {}
    for r in rows:
        if rendered_ids is not None and int(r['id']) not in rendered_ids:
            continue
        tools = loads(r['source_tools_json'])
        signals = loads(r['source_signals_json'])
        key = (norm(r['page_url']), norm(r['action_family']), norm(r['suggested_text']))
        keyed_source_ok[key] = keyed_source_ok.get(key, False) or has_keyword_target_source(tools, signals if isinstance(signals, dict) else {})

    failures: list[str] = []
    for r in rows:
        if rendered_ids is not None and int(r['id']) not in rendered_ids:
            continue
        tools = loads(r['source_tools_json'])
        signals = loads(r['source_signals_json'])
        current = norm(r['current_text'])
        suggested = norm(r['suggested_text'])
        joined = f"{current}\n{suggested}"
        key = (norm(r['page_url']), norm(r['action_family']), suggested)

        if not keyed_source_ok.get(key, False):
            failures.append(f"ID {r['id']} {r['action_family']} has no page_keyword_target_selector source; quarantine until keyword map is approved: {r['page_url']}")

        if any(fragment in suggested for fragment in BANNED_HEADLINE_FRAGMENTS):
            failures.append(f"ID {r['id']} {r['action_family']} uses banned/generic marketing headline language: {r['suggested_text']!r}")

        if r['action_family'] == 'h2_rewrite':
            if any(fragment in current for fragment in TEMPLATE_H2_FRAGMENTS):
                failures.append(f"ID {r['id']} H2 current_text contains template/module headings; must use editable main-content H2s only: {r['page_url']}")
            if any(fragment in suggested for fragment in GENERIC_H2_FRAGMENTS):
                failures.append(f"ID {r['id']} H2 suggested_text contains generic process/template headings; requires human rewrite: {r['page_url']}")
            h2_add_only = bool(signals.get('h2_add_only'))
            if not current and not h2_add_only:
                failures.append(f"ID {r['id']} H2 rewrite has no exact current editable H2 text: {r['page_url']}")
            gate_reasons = signals.get('h2_gate_reasons') or []
            if gate_reasons:
                failures.append(f"ID {r['id']} H2 has h2_gate_reasons but status is renderable: {gate_reasons}")

    if failures:
        print('FAIL: rewrite headline gate found unsafe renderable headline/text rewrite actions')
        for f in failures[:80]:
            print('-', f)
        if len(failures) > 80:
            print(f'... {len(failures) - 80} more')
        return 1

    print(f'PASS: rewrite headline gate checked {len(rows)} renderable rewrite actions')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
