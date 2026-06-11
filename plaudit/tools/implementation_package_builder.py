"""Implementation Packaging Layer.

Reads implementation_actions (and optionally recommendations/content_dispositions)
for an audit, then routes each page into one of four buckets:

    doc      – main implementation document (priority pages only)
    sheet    – backlog CSV (blogs, misc, lower-priority)
    sitewide – template / schema / repeated structural fixes
    exclude  – junk / utility pages suppressed from all outputs

Each action is normalized into one of five output shapes:
    Replace, Add, Link, Consolidation, Schema

Usage:
    python tools/implementation_package_builder.py --audit-id 34 [--db data/rankings.db]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sqlite3
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Page routing configuration
# ---------------------------------------------------------------------------

# page_type values from page_classifications → default bucket
PAGE_TYPE_ROUTES: dict[str, str] = {
    # DOC – priority pages
    "homepage": "doc",
    "home": "doc",
    "service": "doc",
    "product": "doc",
    "industry": "doc",
    "suite": "doc",
    "category": "sheet",
    "practice_area": "doc",
    # SHEET – lower priority
    "blog": "sheet",
    "resource": "sheet",
    "support": "sheet",
    "faq": "sheet",
    "news": "sheet",
    "event": "sheet",
    "case_study": "sheet",
    # EXCLUDE – junk / utility
    "login": "exclude",
    "terms_policy": "exclude",
    "error_page": "exclude",
    "empty": "exclude",
    "off_topic": "exclude",
    "thank_you": "exclude",
    "utility": "exclude",
    "admin": "exclude",
    "search": "exclude",
    "filter": "exclude",
}

# URL patterns that force exclude regardless of classification
EXCLUDE_URL_PATTERNS = [
    r"/privacy",
    r"/terms",
    r"/cookie",
    r"/legal",
    r"/thank-you",
    r"/thank_you",
    r"/wp-admin",
    r"/wp-login",
    r"/wp-includes",
    r"/cdn-cgi/",
    r"/cart",
    r"/checkout",
    r"/my-account",
    r"/login",
    r"/register",
    r"/search\?",
    r"/filter\?",
    r"/tag/",
    r"/category/",
    r"/service-category/",
    r"/author/",
    r"/page/\d+",
    r"/feed/?$",
    r"\.xml$",
    r"\.json$",
    r"/reviews?/?$",
]

# Action families that are inherently sitewide
SITEWIDE_FAMILIES = {"template_action", "sitewide_action"}


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class FormattedAction:
    """A single action normalized into its output shape."""
    shape: str  # replace | add | link | consolidation | schema
    fields: dict[str, str]  # shape-specific key/value pairs
    source_id: Optional[int] = None
    source_table: str = "implementation_actions"
    priority: str = "medium"
    action_family: str = ""
    action_type: str = ""


@dataclass
class PagePackage:
    """All formatted actions for a single page."""
    url: str
    page_type: str
    bucket: str  # doc | sheet | sitewide | exclude
    actions: list[FormattedAction] = field(default_factory=list)
    meta: dict = field(default_factory=dict)  # title, h1, word_count, qrg_score


# ---------------------------------------------------------------------------
# URL helpers
# ---------------------------------------------------------------------------

def normalize_url(url: str) -> str:
    url = url.strip().lower()
    url = re.sub(r"^http://", "https://", url)
    url = re.sub(r"/$", "", url)
    return url


def matches_exclude_pattern(url: str) -> bool:
    lower = url.lower()
    for pat in EXCLUDE_URL_PATTERNS:
        if re.search(pat, lower):
            return True
    return False


# ---------------------------------------------------------------------------
# Routing logic
# ---------------------------------------------------------------------------

def _load_page_metadata(con: sqlite3.Connection, audit_id: int) -> dict[str, dict]:
    """Load per-page metadata from crawl_pages and qrg_scores for doc enrichment."""
    meta: dict[str, dict] = {}
    try:
        for r in con.execute(
            "SELECT url, title, h1, word_count FROM crawl_pages WHERE audit_id = ?",
            (audit_id,),
        ):
            rd = dict(r)
            nurl = normalize_url(rd["url"])
            meta[nurl] = {
                "title": (rd.get("title") or "").strip(),
                "h1": (rd.get("h1") or "").strip(),
                "word_count": rd.get("word_count"),
            }
    except sqlite3.OperationalError:
        pass
    try:
        for r in con.execute(
            "SELECT url, total_score FROM qrg_scores WHERE audit_id = ?",
            (audit_id,),
        ):
            rd = dict(r)
            nurl = normalize_url(rd["url"])
            score = rd.get("total_score")
            if score is not None:
                if nurl in meta:
                    meta[nurl]["qrg_score"] = score
                else:
                    meta[nurl] = {"qrg_score": score}
    except sqlite3.OperationalError:
        pass
    return meta


def classify_page(url: str, page_type: str | None) -> str:
    """Return bucket for a page: doc / sheet / sitewide / exclude."""
    if matches_exclude_pattern(url):
        return "exclude"
    if page_type:
        bucket = PAGE_TYPE_ROUTES.get(page_type.lower().strip(), None)
        if bucket:
            return bucket
    # Fallback heuristics based on URL path
    lower = url.lower()
    if "/blog" in lower or "/blogs" in lower or "/news/" in lower:
        return "sheet"
    if any(seg in lower for seg in ["/about", "/team", "/careers", "/contact"]):
        return "sheet"
    # If we truly can't tell, default to sheet (conservative)
    return "sheet"


# ---------------------------------------------------------------------------
# Action formatting
# ---------------------------------------------------------------------------

def format_action(row: dict) -> FormattedAction | None:
    """Convert a raw implementation_actions row into a FormattedAction.

    Returns None if the action should be suppressed.
    """
    family = (row.get("action_family") or "").strip()
    atype = (row.get("action_type") or "").strip()
    current = (row.get("current_text") or "").strip()
    suggested = (row.get("suggested_text") or "").strip()
    find_text = (row.get("find_text") or "").strip()
    replace_text = (row.get("replace_text") or "").strip()
    placement = (row.get("placement") or "").strip()
    reason = (row.get("reason_why") or "").strip()
    title = (row.get("title") or "").strip()
    anchor = (row.get("anchor_text") or "").strip()
    source_url = (row.get("source_url") or "").strip()
    target_url = (row.get("target_url") or "").strip()
    page_url = (row.get("page_url") or "").strip()
    priority = (row.get("priority") or "medium").strip()
    action_id = row.get("id")

    # --- Suppression rules ---
    # No real content at all
    if not current and not suggested and not find_text and not replace_text and not anchor and not target_url:
        # Only reason_why = diagnostic, suppress
        if not title or title.lower().startswith("db id"):
            return None

    # WHAT/WHY/HOW raw blobs without actionable content
    if suggested and not find_text and not replace_text:
        upper_sug = suggested.upper().lstrip()
        if upper_sug.startswith("WHAT:") or upper_sug.startswith("WHY:"):
            return None

    # Empty fallback / placeholder text
    if suggested in ("", "N/A", "n/a", "None", "TBD") and not find_text and not replace_text and not anchor:
        # Allow if there's at least a meaningful title
        if not title or len(title) < 10:
            return None

    # Phase-2 placeholders
    if suggested and suggested.startswith("[PHASE2:"):
        return None

    # --- Shape routing ---

    # REWRITE families → Replace shape
    if family in ("title_rewrite", "meta_rewrite", "h1_rewrite",
                   "h2_rewrite", "opening_paragraph_rewrite"):
        before = current or find_text or ""
        after = suggested or replace_text or ""
        if not before and not after:
            return None  # nothing to show
        # If before == after, suppress
        if before and after and before.strip() == after.strip():
            return None
        fields = {}
        if before:
            fields["BEFORE"] = before
        if after:
            fields["AFTER"] = after
        if placement:
            fields["WHERE"] = placement
        else:
            fields["WHERE"] = _family_to_location(family)
        if reason:
            fields["WHY"] = reason
        elif title:
            fields["WHY"] = title
        return FormattedAction(
            shape="replace",
            fields=fields,
            source_id=action_id,
            priority=priority,
            action_family=family,
            action_type=atype,
        )

    # LINK families → Link shape (or Add shape for enriched actions without target)
    if family in ("internal_link_add", "anchor_upgrade"):
        fields = {}
        fields["SOURCE PAGE"] = source_url or page_url
        fields["TARGET PAGE"] = target_url or ""
        if anchor:
            fields["ANCHOR"] = anchor
        if current:
            fields["CURRENT"] = current
        if suggested:
            fields["SUGGESTED"] = suggested
        elif replace_text:
            fields["SUGGESTED"] = replace_text
        if placement:
            fields["PLACEMENT"] = placement
        if reason:
            fields["WHY"] = reason
        elif title:
            fields["WHY"] = title
        # If no target/anchor but we have suggested_text (enriched action), use Add shape
        if not fields.get("TARGET PAGE") and not fields.get("ANCHOR"):
            if suggested:
                return FormattedAction(
                    shape="add",
                    fields={"ADD THIS": suggested,
                            "PLACE IT HERE": placement or "On page",
                            "WHY": reason or title or ""},
                    source_id=action_id,
                    priority=priority,
                    action_family=family,
                    action_type=atype,
                )
            return None
        return FormattedAction(
            shape="link",
            fields=fields,
            source_id=action_id,
            priority=priority,
            action_family=family,
            action_type=atype,
        )

    # CONTENT ADDITION → Add shape
    if family == "content_addition":
        add_text = suggested or replace_text or ""
        if not add_text:
            return None
        fields = {"ADD THIS": add_text}
        if placement:
            fields["PLACE IT HERE"] = placement
        if reason:
            fields["WHY"] = reason
        elif title:
            fields["WHY"] = title
        return FormattedAction(
            shape="add",
            fields=fields,
            source_id=action_id,
            priority=priority,
            action_family=family,
            action_type=atype,
        )

    # SEMANTIC TRIPLE → Replace shape if find/replace populated, else Add
    if family == "semantic_triple_add":
        triple = (row.get("semantic_triple_applied") or "").strip()
        # If both find_text and replace_text are present, use replace shape
        if find_text and replace_text and find_text != replace_text:
            fields = {
                "BEFORE": find_text,
                "AFTER": replace_text,
            }
            if placement:
                fields["WHERE"] = placement
            else:
                fields["WHERE"] = "Within page body content"
            if reason:
                fields["WHY"] = reason
            elif title:
                fields["WHY"] = title
            return FormattedAction(
                shape="replace",
                fields=fields,
                source_id=action_id,
                priority=priority,
                action_family=family,
                action_type=atype,
            )
        # Fallback to add shape
        add_text = suggested or replace_text or triple or ""
        if not add_text:
            return None
        fields = {"ADD THIS": add_text}
        if placement:
            fields["PLACE IT HERE"] = placement
        else:
            fields["PLACE IT HERE"] = "Within page body content"
        if reason:
            fields["WHY"] = reason
        elif title:
            fields["WHY"] = title
        return FormattedAction(
            shape="add",
            fields=fields,
            source_id=action_id,
            priority=priority,
            action_family=family,
            action_type=atype,
        )

    # SCHEMA → Schema shape
    if family == "service_schema_add":
        fields = {}
        if current:
            fields["CURRENT STATE"] = current
        else:
            fields["CURRENT STATE"] = "No structured data / schema markup present"
        action_needed = suggested or replace_text or title
        if action_needed:
            fields["ACTION NEEDED"] = action_needed
        else:
            return None  # nothing actionable
        if placement:
            fields["PLACEMENT"] = placement
        else:
            fields["PLACEMENT"] = "<head> or inline JSON-LD"
        if reason:
            fields["WHY"] = reason
        elif title:
            fields["WHY"] = title
        return FormattedAction(
            shape="schema",
            fields=fields,
            source_id=action_id,
            priority=priority,
            action_family=family,
            action_type=atype,
        )

    # E-E-A-T SIGNAL → Replace or Add shape depending on content
    if family == "eeat_signal":
        if current and suggested and current.strip() != suggested.strip():
            # Trust credential rewrites → replace shape
            fields = {
                "BEFORE": current,
                "AFTER": suggested,
            }
            if placement:
                fields["WHERE"] = placement
            if reason:
                fields["WHY"] = reason
            elif title:
                fields["WHY"] = title
            return FormattedAction(
                shape="replace",
                fields=fields,
                source_id=action_id,
                priority=priority,
                action_family=family,
                action_type=atype,
            )
        elif suggested:
            # Author byline inserts, schema additions → add shape
            if "application/ld+json" in suggested:
                # Schema markup → schema shape
                fields = {
                    "CURRENT STATE": "No structured data present",
                    "ACTION NEEDED": suggested,
                    "PLACEMENT": placement or "<head> JSON-LD",
                }
                if reason:
                    fields["WHY"] = reason
                return FormattedAction(
                    shape="schema",
                    fields=fields,
                    source_id=action_id,
                    priority=priority,
                    action_family=family,
                    action_type=atype,
                )
            fields = {"ADD THIS": suggested}
            if placement:
                fields["PLACE IT HERE"] = placement
            if reason:
                fields["WHY"] = reason
            elif title:
                fields["WHY"] = title
            return FormattedAction(
                shape="add",
                fields=fields,
                source_id=action_id,
                priority=priority,
                action_family=family,
                action_type=atype,
            )
        return None

    # SITEWIDE / TEMPLATE → pass through as add or schema
    if family in SITEWIDE_FAMILIES:
        fields = {}
        if suggested or replace_text:
            fields["ACTION NEEDED"] = suggested or replace_text
        elif title:
            fields["ACTION NEEDED"] = title
        else:
            return None
        if current:
            fields["CURRENT STATE"] = current
        if placement:
            fields["PLACEMENT"] = placement
        if reason:
            fields["WHY"] = reason
        return FormattedAction(
            shape="schema",
            fields=fields,
            source_id=action_id,
            priority=priority,
            action_family=family,
            action_type=atype,
        )

    # Catch-all: if we have before/after, treat as replace; otherwise add
    if current and (suggested or replace_text):
        fields = {
            "BEFORE": current,
            "AFTER": suggested or replace_text,
        }
        if placement:
            fields["WHERE"] = placement
        if reason:
            fields["WHY"] = reason
        return FormattedAction(
            shape="replace",
            fields=fields,
            source_id=action_id,
            priority=priority,
            action_family=family,
            action_type=atype,
        )

    if suggested or replace_text:
        fields = {"ADD THIS": suggested or replace_text}
        if placement:
            fields["PLACE IT HERE"] = placement
        if reason:
            fields["WHY"] = reason
        return FormattedAction(
            shape="add",
            fields=fields,
            source_id=action_id,
            priority=priority,
            action_family=family,
            action_type=atype,
        )

    # Nothing actionable — suppress
    return None


def is_doc_ready(fa: FormattedAction) -> bool:
    """Strict admission gate for the main implementation doc.

    Returns True only if the action has enough concrete detail to be
    implementation-ready.  Actions that fail are demoted to the
    sheet/backlog instead of appearing in the main doc.
    """
    f = fa.fields

    if fa.shape == "replace":
        # Must have both BEFORE and AFTER with real text
        before = (f.get("BEFORE") or "").strip()
        after = (f.get("AFTER") or "").strip()
        if not before or not after:
            return False
        # Reject AFTER that is just a WHAT/WHY/HOW diagnostic blob
        upper = after.upper()
        if upper.startswith("WHAT:") or upper.startswith("WHY:"):
            return False
        # Reject placeholders
        if after.startswith("[PHASE2:") or after in ("TBD", "N/A", "None"):
            return False
        return True

    if fa.shape == "add":
        add_text = (f.get("ADD THIS") or "").strip()
        placement = (f.get("PLACE IT HERE") or "").strip()
        if not add_text:
            return False
        # Reject vague directives that aren't real implementation text
        upper = add_text.upper()
        if upper.startswith("WHAT:") or upper.startswith("WHY:"):
            return False
        if add_text.startswith("[PHASE2:") or add_text in ("TBD", "N/A", "None"):
            return False
        lower = add_text.lower()
        advisory_patterns = [
            "add ~300 words",
            "expand content under these h2 sections",
            "expand existing sections or add new subsections",
            "increase mentions of key entities",
            "reference them naturally",
            "add specific business/service/technology entity mentions",
            "focus new content on the primary keyword",
            "add content that explains",
            "throughout page body content",
            "audit this page for",
            "placeholder link",
        ]
        if any(p in lower for p in advisory_patterns):
            return False
        if not placement:
            return False
        # Must look like real drafted copy, not just a short directive
        if len(add_text) < 80:
            return False
        return True

    if fa.shape == "link":
        find_text = (f.get("FIND") or f.get("CURRENT") or "").strip()
        replace_with = (f.get("REPLACE WITH") or f.get("SUGGESTED") or "").strip()
        target = (f.get("TARGET PAGE") or "").strip()
        anchor = (f.get("ANCHOR") or "").strip()
        if not find_text or not replace_with or not target or not anchor:
            return False
        # Target must look like a real URL/path, not placeholder
        if target.lower() in ("", "n/a", "none", "tbd", "(review competing pages)"):
            return False
        if target in ("https", "http"):
            return False
        return True

    if fa.shape == "consolidation":
        keep = (f.get("KEEP THIS URL") or "").strip()
        merge = (f.get("MERGE / REDIRECT THESE URLS") or "").strip()
        if not keep:
            return False
        # Reject vague merge targets
        if merge.lower() in ("", "(see matching merge entries)", "(review competing pages)"):
            return False
        return True

    if fa.shape == "schema":
        # Schema actions are always OK if they have ACTION NEEDED
        return bool((f.get("ACTION NEEDED") or "").strip())

    return True


def _family_to_location(family: str) -> str:
    return {
        "title_rewrite": "<title> tag",
        "meta_rewrite": '<meta name="description">',
        "h1_rewrite": "<h1> element",
        "h2_rewrite": "<h2> element",
        "opening_paragraph_rewrite": "First paragraph after H1",
    }.get(family, "On page")


# ---------------------------------------------------------------------------
# Consolidation actions from content_dispositions + recommendations
# ---------------------------------------------------------------------------

def load_consolidation_actions(con: sqlite3.Connection, audit_id: int) -> list[tuple[str, FormattedAction]]:
    """Load merge/redirect dispositions and cannibalization recs as consolidation actions.

    Returns list of (page_url, FormattedAction) tuples.
    Uses a two-pass approach to resolve KEEP targets against their merge sources.
    """
    results = []

    # content_dispositions: merge/redirect — two-pass to resolve keep targets
    try:
        rows = con.execute("""
            SELECT url, disposition, merge_target_url, disposition_reason, priority
            FROM content_dispositions
            WHERE audit_id = ? AND disposition IN ('merge', 'redirect')
        """, (audit_id,)).fetchall()

        # Pass 1: build a map of keep_target -> [urls being merged into it]
        keep_sources: dict[str, list[str]] = defaultdict(list)
        for r in rows:
            url = r[0] or ""
            disp = r[1] or ""
            target = r[2] or ""
            reason = r[3] or ""
            if disp == "merge" and "merge other page into this one" not in reason.lower():
                # This URL merges INTO target
                if target:
                    keep_sources[normalize_url(target)].append(url)
            elif disp == "redirect" and target:
                keep_sources[normalize_url(target)].append(url)

        # Pass 2: emit consolidation actions with resolved URLs
        for r in rows:
            url = r[0] or ""
            disp = r[1] or ""
            target = r[2] or ""
            reason = r[3] or ""
            pri = r[4] or "medium"

            if disp == "merge" and "merge other page into this one" in reason.lower():
                # This URL is the KEEP target — resolve its merge sources
                sources = keep_sources.get(normalize_url(url), [])
                if not sources:
                    continue  # No actual merge sources found, skip
                fields = {
                    "KEEP THIS URL": url,
                    "MERGE / REDIRECT THESE URLS": "; ".join(sources),
                    "WHY": reason,
                }
            elif disp == "merge":
                fields = {
                    "KEEP THIS URL": target,
                    "MERGE / REDIRECT THESE URLS": url,
                    "WHY": reason,
                }
            else:
                # redirect
                fields = {
                    "KEEP THIS URL": target,
                    "MERGE / REDIRECT THESE URLS": url,
                    "WHY": reason,
                }
            results.append((url, FormattedAction(
                shape="consolidation",
                fields=fields,
                source_table="content_dispositions",
                priority=pri,
                action_family="consolidation",
            )))
    except sqlite3.OperationalError:
        pass  # table may not exist

    # recommendations: cannibalization
    try:
        rows = con.execute("""
            SELECT page_url, title, details, priority
            FROM recommendations
            WHERE audit_id = ? AND category = 'cannibalization'
        """, (audit_id,)).fetchall()
        for r in rows:
            url = r[0] or ""
            title = r[1] or ""
            details = r[2] or ""
            pri = r[3] or "medium"
            # Extract competing URLs from details text
            competing_urls = re.findall(r'https?://\S+', details)
            other_urls = [u.rstrip(";,. ") for u in competing_urls if normalize_url(u) != normalize_url(url)]
            merge_text = "; ".join(other_urls) if other_urls else ""
            # Clean up reason — drop raw URL list from WHY
            clean_reason = title
            if details:
                # Keep details but strip out raw URLs for cleaner display
                detail_text = re.sub(r'https?://\S+', '', details).strip()
                detail_text = re.sub(r'\s+', ' ', detail_text).strip("; ,.")
                if detail_text and detail_text != title:
                    clean_reason = f"{title} — {detail_text}" if detail_text else title
            fields = {
                "KEEP THIS URL": url,
                "MERGE / REDIRECT THESE URLS": merge_text,
                "WHY": clean_reason,
            }
            results.append((url, FormattedAction(
                shape="consolidation",
                fields=fields,
                source_table="recommendations",
                priority=pri,
                action_family="consolidation",
            )))
    except sqlite3.OperationalError:
        pass

    return results


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------

PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
SHAPE_LABELS = {
    "replace": "Replace",
    "add": "Add",
    "link": "Link",
    "consolidation": "Consolidation",
    "schema": "Schema",
}


def _clean_why_field(raw: str) -> str:
    """Clean up WHY fields that contain WHAT:/WHY:/HOW: diagnostic blobs.

    Extracts just the meaningful WHY reason, drops the WHAT/HOW scaffolding,
    and converts escaped \\n to real newlines before processing.
    """
    if not raw:
        return raw
    # Convert literal \n to real newlines
    text = raw.replace("\\n", "\n")
    # If it doesn't contain WHAT:/WHY:/HOW: pattern, return cleaned text
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    has_diagnostic = any(l.upper().startswith(("WHAT:", "WHY:", "HOW:")) for l in lines)
    if not has_diagnostic:
        return text.strip()
    # Extract meaningful parts — prefer the WHY line, fall back to WHAT
    why_parts = []
    for l in lines:
        upper = l.upper()
        if upper.startswith("WHY:"):
            why_parts.append(l[4:].strip())
        elif upper.startswith("WHAT:") and not why_parts:
            why_parts.append(l[5:].strip())
    return "; ".join(why_parts) if why_parts else text.strip()


def render_action_md(fa: FormattedAction, show_id: bool = True) -> str:
    """Render one FormattedAction as a markdown block."""
    lines = []
    label = SHAPE_LABELS.get(fa.shape, fa.shape.title())
    family_label = fa.action_family.replace("_", " ").title() if fa.action_family else ""
    header = f"**{label}** — {family_label}" if family_label else f"**{label}**"
    if fa.priority in ("critical", "high"):
        header += f"  `{fa.priority.upper()}`"
    lines.append(header)
    lines.append("")
    for key, val in fa.fields.items():
        # Clean WHY fields of WHAT/WHY/HOW diagnostic noise
        if key == "WHY":
            val = _clean_why_field(val)
        # Convert any remaining literal \n to real newlines
        val = val.replace("\\n", "\n")
        # Multi-line values get indented
        val_lines = val.strip().split("\n")
        if len(val_lines) == 1:
            lines.append(f"- **{key}:** {val_lines[0]}")
        else:
            lines.append(f"- **{key}:**")
            for vl in val_lines:
                lines.append(f"  {vl}")
    if show_id and fa.source_id:
        lines.append(f"- *DB ID ({fa.source_table}): {fa.source_id}*")
    lines.append("")
    return "\n".join(lines)


def render_page_section_md(pkg: PagePackage) -> str:
    """Render all actions for one page as a markdown section."""
    if not pkg.actions:
        return ""
    lines = [f"### {pkg.url}", ""]
    if pkg.page_type:
        lines.append(f"*Page type: {pkg.page_type}*")
    # Show page metadata if available
    m = pkg.meta
    if m:
        meta_parts = []
        if m.get("title"):
            meta_parts.append(f"**Title:** {m['title']}")
        if m.get("h1"):
            meta_parts.append(f"**H1:** {m['h1']}")
        if m.get("word_count") is not None:
            meta_parts.append(f"**Word Count:** {m['word_count']}")
        if m.get("qrg_score") is not None:
            meta_parts.append(f"**QRG Score:** {m['qrg_score']}/100")
        for mp in meta_parts:
            lines.append(f"- {mp}")
    lines.append("")
    # Sort by priority then shape
    sorted_actions = sorted(
        pkg.actions,
        key=lambda a: (PRIORITY_ORDER.get(a.priority, 2), a.shape),
    )
    for fa in sorted_actions:
        lines.append(render_action_md(fa))
    return "\n".join(lines)


def render_doc_package(pages: list[PagePackage], domain: str = "", audit_date: str = "",
                       summary_stats: dict | None = None) -> str:
    """Render the full doc package markdown for priority pages.

    Only actions that pass is_doc_ready() appear here.
    Non-ready actions are silently excluded (they remain in sheet/backlog).
    """
    # Filter each page's actions to doc-ready only
    filtered_pages = []
    for pkg in pages:
        ready = [a for a in pkg.actions if is_doc_ready(a)]
        if ready:
            filtered_pages.append(PagePackage(
                url=pkg.url, page_type=pkg.page_type,
                bucket=pkg.bucket, actions=ready,
                meta=pkg.meta,
            ))

    total_actions = sum(len(p.actions) for p in filtered_pages)
    header_domain = domain or "—"
    header_date = audit_date or datetime.now().strftime("%B %d, %Y")
    lines = [
        f"# Implementation Guide — {header_domain}",
        "",
        f"- **Domain:** {header_domain}",
        f"- **Date:** {header_date}",
        f"- **Priority pages:** {len(filtered_pages)}",
        f"- **Implementation-ready actions:** {total_actions}",
        "",
        "---",
        "",
    ]

    # Executive summary — action shape breakdown
    shape_counts: dict[str, int] = defaultdict(int)
    family_counts: dict[str, int] = defaultdict(int)
    for p in filtered_pages:
        for a in p.actions:
            shape_counts[a.shape] += 1
            if a.action_family:
                family_counts[a.action_family] += 1

    if shape_counts:
        lines.append("## Summary")
        lines.append("")
        lines.append(f"This guide covers {len(filtered_pages)} priority pages with "
                      f"{total_actions} implementation-ready actions. "
                      f"Lower-priority pages (blogs, resources) are in the companion backlog sheet.")
        lines.append("")
        lines.append("**Action breakdown:**")
        for shape, label in [("replace", "Content rewrites (BEFORE → AFTER)"),
                             ("add", "Content additions (ADD THIS / PLACE IT HERE)"),
                             ("link", "Internal link changes"),
                             ("consolidation", "Page consolidations (KEEP / MERGE)"),
                             ("schema", "Schema / structured data fixes")]:
            if shape_counts.get(shape):
                lines.append(f"- {label}: {shape_counts[shape]}")
        lines.append("")
        # If we have summary_stats with extra context, include it
        if summary_stats:
            if summary_stats.get("avg_qrg"):
                lines.append(f"- **Average QRG score (priority pages):** {summary_stats['avg_qrg']:.0f}/100")
            if summary_stats.get("total_pages_crawled"):
                lines.append(f"- **Total pages crawled:** {summary_stats['total_pages_crawled']}")
            if summary_stats.get("sheet_actions"):
                lines.append(f"- **Backlog sheet actions:** {summary_stats['sheet_actions']}")
            lines.append("")
        lines.append("Each page section below shows the current page metadata followed by "
                      "prioritized implementation tasks. Actions use **BEFORE/AFTER** for rewrites, "
                      "**ADD THIS/PLACE IT HERE** for new content, and **KEEP/MERGE** for consolidation.")
        lines.append("")
        lines.append("---")
        lines.append("")

    # Sort pages: homepage first, then by action count descending
    def sort_key(p: PagePackage):
        is_home = 1 if ("home" in p.page_type.lower() if p.page_type else False) or p.url.rstrip("/").endswith(".com") else 0
        return (-is_home, -len(p.actions))

    for pkg in sorted(filtered_pages, key=sort_key):
        section = render_page_section_md(pkg)
        if section:
            lines.append(section)
            lines.append("---\n")
    return "\n".join(lines)


def render_sitewide_package(pages: list[PagePackage], standalone_actions: list[FormattedAction]) -> str:
    """Render sitewide/template actions."""
    lines = [
        "# Sitewide / Template Actions",
        "",
    ]
    if standalone_actions:
        lines.append("## Global Actions\n")
        for fa in standalone_actions:
            lines.append(render_action_md(fa))
        lines.append("---\n")
    if pages:
        lines.append("## Schema & Structural Fixes (by page)\n")
        for pkg in pages:
            section = render_page_section_md(pkg)
            if section:
                lines.append(section)
                lines.append("---\n")
    if not standalone_actions and not pages:
        lines.append("*No sitewide actions identified.*\n")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CSV rendering for backlog sheet
# ---------------------------------------------------------------------------

SHEET_COLUMNS = [
    "url", "page_type", "priority", "action_shape", "action_family",
    "summary", "before", "after", "target_url", "anchor", "placement", "why",
]


def actions_to_sheet_rows(pages: list[PagePackage]) -> list[dict]:
    """Flatten page packages into CSV-ready dicts."""
    rows = []
    for pkg in pages:
        for fa in pkg.actions:
            row = {
                "url": pkg.url,
                "page_type": pkg.page_type or "",
                "priority": fa.priority,
                "action_shape": fa.shape,
                "action_family": fa.action_family,
                "summary": fa.fields.get("WHY", fa.fields.get("ACTION NEEDED", "")),
                "before": fa.fields.get("BEFORE", fa.fields.get("CURRENT STATE", fa.fields.get("CURRENT", ""))),
                "after": fa.fields.get("AFTER", fa.fields.get("SUGGESTED", fa.fields.get("ADD THIS", fa.fields.get("ACTION NEEDED", "")))),
                "target_url": fa.fields.get("TARGET PAGE", fa.fields.get("KEEP THIS URL", "")),
                "anchor": fa.fields.get("ANCHOR", ""),
                "placement": fa.fields.get("WHERE", fa.fields.get("PLACE IT HERE", fa.fields.get("PLACEMENT", ""))),
                "why": fa.fields.get("WHY", ""),
            }
            # Truncate long fields for sheet readability
            for k in ("before", "after", "summary", "why"):
                if len(row[k]) > 500:
                    row[k] = row[k][:497] + "..."
            rows.append(row)
    return rows


def write_sheet_csv(rows: list[dict], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=SHEET_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

def build_packages(
    db_path: str,
    audit_id: int,
    output_dir: str | None = None,
) -> dict:
    """Main entry point. Build and write all three packages.

    Returns dict with stats and output paths.
    """
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row

    # Load audit/client metadata for header
    domain = ""
    audit_date = ""
    try:
        audit_row = con.execute("SELECT * FROM audits WHERE id = ?", (audit_id,)).fetchone()
        if audit_row:
            audit_row = dict(audit_row)
            campaign_id = audit_row.get("campaign_id")
            raw_date = audit_row.get("audit_date", "")
            if raw_date:
                try:
                    audit_date = datetime.fromisoformat(raw_date.replace("Z", "")).strftime("%B %d, %Y")
                except Exception:
                    audit_date = raw_date.split("T")[0]
            if campaign_id:
                client_row = con.execute("SELECT domain FROM clients WHERE campaign_id = ?", (campaign_id,)).fetchone()
                if client_row:
                    domain = dict(client_row).get("domain", "")
    except sqlite3.OperationalError:
        pass

    # 1. Load page classifications
    page_types: dict[str, str] = {}
    try:
        for r in con.execute(
            "SELECT url, page_type FROM page_classifications WHERE audit_id = ?",
            (audit_id,),
        ):
            page_types[normalize_url(r["url"])] = r["page_type"]
    except sqlite3.OperationalError:
        pass

    # 1b. Load page metadata (title, h1, word_count, qrg)
    page_meta = _load_page_metadata(con, audit_id)

    # 2. Load implementation_actions
    actions_raw = con.execute("""
        SELECT * FROM implementation_actions
        WHERE audit_id = ? AND status IN ('planned', 'approved', 'pending')
        ORDER BY page_url, priority
    """, (audit_id,)).fetchall()

    # 3. Group by page and format
    page_map: dict[str, PagePackage] = {}

    for row in actions_raw:
        row_dict = dict(row)
        url = normalize_url(row_dict["page_url"])
        family = (row_dict.get("action_family") or "").strip()

        # Determine bucket
        ptype = page_types.get(url, None)

        # Sitewide families always go to sitewide
        if family in SITEWIDE_FAMILIES:
            bucket = "sitewide"
        else:
            bucket = classify_page(row_dict["page_url"], ptype)

        if url not in page_map:
            page_map[url] = PagePackage(
                url=row_dict["page_url"],
                page_type=ptype or "",
                bucket=bucket,
                meta=page_meta.get(url, {}),
            )

        fa = format_action(row_dict)
        if fa:
            page_map[url].actions.append(fa)

    # 4. Load consolidation actions
    for page_url, fa in load_consolidation_actions(con, audit_id):
        nurl = normalize_url(page_url)
        if nurl in page_map:
            page_map[nurl].actions.append(fa)
        else:
            ptype = page_types.get(nurl, None)
            bucket = classify_page(page_url, ptype)
            page_map[nurl] = PagePackage(
                url=page_url,
                page_type=ptype or "",
                bucket=bucket,
                actions=[fa],
            )

    # 5. Split into buckets
    doc_pages = [p for p in page_map.values() if p.bucket == "doc" and p.actions]
    sheet_pages = [p for p in page_map.values() if p.bucket == "sheet" and p.actions]
    sitewide_pages = [p for p in page_map.values() if p.bucket == "sitewide" and p.actions]
    excluded_pages = [p for p in page_map.values() if p.bucket == "exclude"]

    # Collect sitewide standalone actions (from sitewide-bucketed pages)
    sitewide_standalone = []
    for p in sitewide_pages:
        sitewide_standalone.extend(p.actions)

    # 5b. Count doc-ready vs demoted actions
    doc_ready_count = sum(1 for p in doc_pages for a in p.actions if is_doc_ready(a))
    doc_demoted_count = sum(1 for p in doc_pages for a in p.actions if not is_doc_ready(a))

    # Demoted actions from doc pages get added to sheet output
    demoted_pages: dict[str, PagePackage] = {}
    for p in doc_pages:
        demoted = [a for a in p.actions if not is_doc_ready(a)]
        if demoted:
            demoted_pages[p.url] = PagePackage(
                url=p.url, page_type=p.page_type, bucket="sheet", actions=demoted,
            )
    sheet_pages_combined = sheet_pages + list(demoted_pages.values())

    # 6. Compute summary stats for doc header
    qrg_scores = [p.meta.get("qrg_score") for p in doc_pages if p.meta.get("qrg_score") is not None]
    total_crawled = 0
    try:
        row = con.execute("SELECT COUNT(*) FROM crawl_pages WHERE audit_id = ?", (audit_id,)).fetchone()
        if row:
            total_crawled = row[0]
    except sqlite3.OperationalError:
        pass
    summary_stats = {
        "avg_qrg": sum(qrg_scores) / len(qrg_scores) if qrg_scores else None,
        "total_pages_crawled": total_crawled if total_crawled else None,
        "sheet_actions": sum(len(p.actions) for p in sheet_pages_combined),
    }

    con.close()

    # 6b. Render outputs
    doc_md = render_doc_package(doc_pages, domain=domain, audit_date=audit_date,
                                summary_stats=summary_stats)
    sitewide_md = render_sitewide_package([], sitewide_standalone) if sitewide_standalone else render_sitewide_package([], [])
    sheet_rows = actions_to_sheet_rows(sheet_pages_combined)

    # Also include schema actions from doc pages in sitewide if they're service_schema_add
    schema_from_doc = []
    for p in doc_pages:
        for a in p.actions:
            if a.action_family == "service_schema_add":
                schema_from_doc.append(a)
    if schema_from_doc:
        sitewide_md = render_sitewide_package(
            [PagePackage(url="(from priority pages)", page_type="", bucket="sitewide", actions=schema_from_doc)],
            sitewide_standalone,
        )

    # 7. Write outputs
    if output_dir is None:
        output_dir = "outputs"
    os.makedirs(output_dir, exist_ok=True)

    doc_path = os.path.join(output_dir, f"audit{audit_id}_doc_package.md")
    sheet_path = os.path.join(output_dir, f"audit{audit_id}_backlog_sheet.csv")
    sitewide_path = os.path.join(output_dir, f"audit{audit_id}_sitewide_package.md")

    with open(doc_path, "w", encoding="utf-8") as f:
        f.write(doc_md)
    write_sheet_csv(sheet_rows, sheet_path)
    with open(sitewide_path, "w", encoding="utf-8") as f:
        f.write(sitewide_md)

    # 8. Stats
    stats = {
        "doc_pages": len(doc_pages),
        "doc_actions": sum(len(p.actions) for p in doc_pages),
        "doc_ready": doc_ready_count,
        "doc_demoted_to_sheet": doc_demoted_count,
        "sheet_pages": len(sheet_pages_combined),
        "sheet_actions": len(sheet_rows),
        "sitewide_actions": len(sitewide_standalone) + len(schema_from_doc),
        "excluded_pages": len(excluded_pages),
        "total_actions_input": len(actions_raw),
        "total_formatted": sum(len(p.actions) for p in page_map.values()),
        "suppressed": len(actions_raw) - sum(len(p.actions) for p in page_map.values()),
        "output_doc": doc_path,
        "output_sheet": sheet_path,
        "output_sitewide": sitewide_path,
    }
    return stats


# ---------------------------------------------------------------------------
# Structured data API (for guide generator integration)
# ---------------------------------------------------------------------------

def get_page_packages(
    db_path: str,
    audit_id: int,
) -> dict:
    """Return structured packages without writing files.

    Returns dict with keys:
        doc_pages: list[PagePackage]
        sheet_pages: list[PagePackage]
        sitewide_pages: list[PagePackage]
        sitewide_standalone: list[FormattedAction]
        excluded_pages: list[PagePackage]
        stats: dict
    """
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row

    # 1. Load page classifications
    page_types: dict[str, str] = {}
    try:
        for r in con.execute(
            "SELECT url, page_type FROM page_classifications WHERE audit_id = ?",
            (audit_id,),
        ):
            page_types[normalize_url(r["url"])] = r["page_type"]
    except sqlite3.OperationalError:
        pass

    # 1b. Load page metadata (title, h1, word_count, qrg)
    page_meta = _load_page_metadata(con, audit_id)

    # 2. Load implementation_actions
    actions_raw = con.execute("""
        SELECT * FROM implementation_actions
        WHERE audit_id = ? AND status IN ('planned', 'approved', 'pending')
        ORDER BY page_url, priority
    """, (audit_id,)).fetchall()

    # 3. Group by page and format
    page_map: dict[str, PagePackage] = {}

    for row in actions_raw:
        row_dict = dict(row)
        url = normalize_url(row_dict["page_url"])
        family = (row_dict.get("action_family") or "").strip()

        ptype = page_types.get(url, None)
        if family in SITEWIDE_FAMILIES:
            bucket = "sitewide"
        else:
            bucket = classify_page(row_dict["page_url"], ptype)

        if url not in page_map:
            page_map[url] = PagePackage(
                url=row_dict["page_url"],
                page_type=ptype or "",
                bucket=bucket,
                meta=page_meta.get(url, {}),
            )

        fa = format_action(row_dict)
        if fa:
            page_map[url].actions.append(fa)

    # 4. Load consolidation actions
    for page_url, fa in load_consolidation_actions(con, audit_id):
        nurl = normalize_url(page_url)
        if nurl in page_map:
            page_map[nurl].actions.append(fa)
        else:
            ptype = page_types.get(nurl, None)
            bucket = classify_page(page_url, ptype)
            page_map[nurl] = PagePackage(
                url=page_url, page_type=ptype or "",
                bucket=bucket, actions=[fa],
            )

    con.close()

    # 5. Split into buckets
    doc_pages = [p for p in page_map.values() if p.bucket == "doc" and p.actions]
    sheet_pages = [p for p in page_map.values() if p.bucket == "sheet" and p.actions]
    sitewide_pages = [p for p in page_map.values() if p.bucket == "sitewide" and p.actions]
    excluded_pages = [p for p in page_map.values() if p.bucket == "exclude"]

    sitewide_standalone = []
    for p in sitewide_pages:
        sitewide_standalone.extend(p.actions)

    doc_ready_count = sum(1 for p in doc_pages for a in p.actions if is_doc_ready(a))
    doc_demoted_count = sum(1 for p in doc_pages for a in p.actions if not is_doc_ready(a))

    stats = {
        "total_actions_input": len(actions_raw),
        "total_formatted": sum(len(p.actions) for p in page_map.values()),
        "suppressed": len(actions_raw) - sum(len(p.actions) for p in page_map.values()),
        "doc_pages": len(doc_pages),
        "doc_actions": sum(len(p.actions) for p in doc_pages),
        "doc_ready": doc_ready_count,
        "doc_demoted_to_sheet": doc_demoted_count,
        "sheet_pages": len(sheet_pages),
        "sheet_actions": sum(len(p.actions) for p in sheet_pages),
        "sitewide_actions": len(sitewide_standalone),
    }

    return {
        "doc_pages": doc_pages,
        "sheet_pages": sheet_pages,
        "sitewide_pages": sitewide_pages,
        "sitewide_standalone": sitewide_standalone,
        "excluded_pages": excluded_pages,
        "stats": stats,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Implementation Packaging Layer")
    parser.add_argument("--audit-id", type=int, required=True)
    parser.add_argument("--db", default="data/rankings.db", help="Path to rankings DB")
    parser.add_argument("--output-dir", default="outputs", help="Output directory")
    args = parser.parse_args()

    print(f"Building packages for audit {args.audit_id} ...")
    stats = build_packages(args.db, args.audit_id, args.output_dir)

    print(f"\n=== Package Summary ===")
    print(f"  Input actions:     {stats['total_actions_input']}")
    print(f"  Formatted actions: {stats['total_formatted']}")
    print(f"  Suppressed:        {stats['suppressed']}")
    print(f"")
    print(f"  DOC (priority):    {stats['doc_pages']} pages, {stats['doc_actions']} total, {stats['doc_ready']} doc-ready, {stats['doc_demoted_to_sheet']} demoted to sheet")
    print(f"  SHEET (backlog):   {stats['sheet_pages']} pages, {stats['sheet_actions']} actions")
    print(f"  SITEWIDE:          {stats['sitewide_actions']} actions")
    print(f"  EXCLUDED:          {stats['excluded_pages']} pages")
    print(f"")
    print(f"  Output doc:        {stats['output_doc']}")
    print(f"  Output sheet:      {stats['output_sheet']}")
    print(f"  Output sitewide:   {stats['output_sitewide']}")


if __name__ == "__main__":
    main()
