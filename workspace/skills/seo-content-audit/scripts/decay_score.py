"""Compute page-level decay scores from GSC/GA4 timeseries CSV.

Input CSV columns (required):
- url
- date (YYYY-MM-DD)
- clicks

Optional:
- ga4_users
- published_date

Outputs CSV with:
- url
- days_observed
- page_age_days
- click_slope
- ga4_slope
- decay_label (critical_decay/moderate_decay/stable/moderate_growth/strong_growth)
- decay_method (slope/ewma/too_new)
- total_clicks

Rules:
- Pages < 30 days old: excluded entirely
- Pages 30-90 days old: excluded from decay scoring (quality-only)
- Pages 90 days - 6 months: scored via EWMA comparison
- Pages > 6 months: scored via linear regression slope
"""

import argparse
import csv
from collections import defaultdict
from datetime import datetime, timedelta


def parse_date(s: str):
    return datetime.strptime(s, "%Y-%m-%d").date()


def slope(xs, ys):
    """Simple linear regression slope."""
    n = len(xs)
    if n < 2:
        return 0.0
    xbar = sum(xs) / n
    ybar = sum(ys) / n
    num = sum((x - xbar) * (y - ybar) for x, y in zip(xs, ys))
    den = sum((x - xbar) ** 2 for x in xs)
    return 0.0 if den == 0 else num / den


def ewma_compare(values, span=14):
    """Compare first 2-week EWMA avg to last 2-week EWMA avg.
    Returns percentage change (negative = decay).
    """
    if len(values) < span * 2:
        return None
    
    # Simple EWMA calculation without pandas
    alpha = 2 / (span + 1)
    ewma_vals = []
    ewma_val = values[0]
    for v in values:
        ewma_val = alpha * v + (1 - alpha) * ewma_val
        ewma_vals.append(ewma_val)
    
    first_avg = sum(ewma_vals[:span]) / span
    last_avg = sum(ewma_vals[-span:]) / span
    
    if first_avg == 0:
        return 0.0
    return (last_avg - first_avg) / first_avg


def classify_slope(m):
    """Classify slope into severity labels."""
    if m < -0.5:
        return "critical_decay"
    elif m < -0.1:
        return "moderate_decay"
    elif m <= 0.1:
        return "stable"
    elif m <= 0.5:
        return "moderate_growth"
    else:
        return "strong_growth"


def classify_ewma(pct_change):
    """Classify EWMA percentage change for younger pages."""
    if pct_change is None:
        return "too_early"
    if pct_change < -0.30:
        return "early_decay"
    elif pct_change < -0.10:
        return "early_warning"
    else:
        return "too_early"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input_csv")
    ap.add_argument("output_csv")
    ap.add_argument("--min-age-days", type=int, default=90,
                    help="Minimum page age for decay scoring (default 90)")
    ap.add_argument("--exclude-age-days", type=int, default=30,
                    help="Pages younger than this are excluded entirely (default 30)")
    ap.add_argument("--ewma-cutoff-days", type=int, default=180,
                    help="Pages younger than this use EWMA instead of slope (default 180)")
    args = ap.parse_args()

    rows = []
    with open(args.input_csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    by_url = defaultdict(list)
    for r in rows:
        by_url[r["url"]].append(r)

    today = datetime.now().date()
    out = []

    for url, rs in by_url.items():
        rs.sort(key=lambda r: r["date"])
        dates = [parse_date(r["date"]) for r in rs]
        base = dates[0]
        xs = [(d - base).days for d in dates]
        clicks = [float(r.get("clicks") or 0) for r in rs]
        total_clicks = sum(clicks)

        # Determine page age
        published = rs[0].get("published_date")
        if published and published.strip():
            pub_date = parse_date(published)
            page_age = (today - pub_date).days
        else:
            # Estimate from first date in data
            page_age = (today - min(dates)).days

        # Gate: exclude pages too new
        if page_age < args.exclude_age_days:
            continue

        # GA4 slope
        ga_vals = [float(r.get("ga4_users") or 0) for r in rs]
        has_ga4 = any(r.get("ga4_users") for r in rs)
        ga_s = slope(xs, ga_vals) if has_ga4 else ""

        # Compute click slope
        c_slope = slope(xs, clicks)

        # Determine method and label based on age
        if page_age < args.min_age_days:
            # 30-90 days: quality-only, no decay scoring
            method = "quality_only"
            label = "too_new"
        elif page_age < args.ewma_cutoff_days:
            # 90-180 days: use EWMA
            method = "ewma"
            pct = ewma_compare(clicks)
            label = classify_ewma(pct)
        else:
            # 180+ days: use linear slope
            method = "slope"
            label = classify_slope(c_slope)

        days_observed = (max(dates) - min(dates)).days

        out.append({
            "url": url,
            "days_observed": days_observed,
            "page_age_days": page_age,
            "total_clicks": f"{total_clicks:.0f}",
            "click_slope": f"{c_slope:.6f}",
            "ga4_slope": f"{ga_s:.6f}" if ga_s != "" else "",
            "decay_label": label,
            "decay_method": method,
        })

    # Sort by slope ascending (worst decay first)
    out.sort(key=lambda r: float(r["click_slope"]))

    fieldnames = ["url", "days_observed", "page_age_days", "total_clicks",
                  "click_slope", "ga4_slope", "decay_label", "decay_method"]
    with open(args.output_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(out)

    # Print summary
    labels = defaultdict(int)
    for r in out:
        labels[r["decay_label"]] += 1
    print(f"Scored {len(out)} pages:")
    for label, count in sorted(labels.items()):
        print(f"  {label}: {count}")


if __name__ == "__main__":
    main()
