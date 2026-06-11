# Copywriting Critical Fail Checks

**NOTE:** Weighted scoring has been moved to QRG audit tool (`qrg_score.py`). This file contains only critical fail flags used by the Content Disposition Engine.

## Critical Fail Flags (Zero-Token Detection)

Based on crawl data only. No LLM analysis required.

### 1. Thin Content
```python
word_count = len(page_data.get('text', '').split())
if word_count < 300:
    critical_fails.append('thin_content')
```

**Trigger:** Page has <300 words with no practical value
**Impact:** Caps disposition at REWRITE minimum

### 2. Orphan Pages  
```python
internal_links = len(page_data.get('internal_links', []))
if internal_links == 0:
    critical_fails.append('orphan_page')
```

**Trigger:** Page has 0 internal links (completely isolated)
**Impact:** Caps disposition at REWRITE minimum

### 3. Missing YMYL Disclaimers
```python
is_ymyl = any(term in title.lower() or term in text.lower() 
              for term in ['attorney', 'lawyer', 'legal', 'medical', 'doctor'])
              
if is_ymyl:
    has_disclaimer = any(term in text.lower() 
                        for term in ['disclaimer', 'not legal advice', 'consult'])
    if not has_disclaimer:
        critical_fails.append('missing_ymyl_disclaimer')
```

**Trigger:** Legal/medical pages without proper disclaimers
**Impact:** Caps disposition at REWRITE minimum

## Critical Fail Impact

```python
if critical_fails AND disposition in ['keep', 'refresh']:
    disposition = 'rewrite'  # Cap at rewrite minimum
```

Pages with critical fails cannot receive KEEP or REFRESH dispositions - they require content work to address fundamental issues.

## Implementation Notes

- All checks run automatically in `tools/content_disposition.py`
- Zero LLM tokens consumed
- Based purely on crawl data analysis
- Results stored in `content_dispositions.critical_fail_reasons` as JSON array