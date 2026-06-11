"""
Integration hooks for SEO crawler to run consolidation analysis
"""
import json
import os
from analyzer import analyze_pages_for_consolidation, get_consolidation_report

def extract_crawl_data_for_analysis(crawl_json_path):
    """Extract relevant data from SEO crawler output for consolidation analysis"""
    with open(crawl_json_path, 'r', encoding='utf-8') as f:
        crawl_data = json.load(f)
    
    pages_data = []
    
    # Handle different crawl data formats
    if isinstance(crawl_data, dict) and 'pages' in crawl_data:
        pages = crawl_data['pages']
    elif isinstance(crawl_data, list):
        pages = crawl_data
    else:
        raise ValueError("Unknown crawl data format")
    
    for page in pages:
        # Get content from various possible field names
        content = (page.get('content_text', '') or 
                  page.get('body_content', '') or 
                  page.get('text_content', '') or
                  '')
        
        # Skip if no content
        if not content.strip():
            continue
            
        # Only analyze pages with reasonable content
        word_count = page.get('word_count', len(content.split()))
        if word_count < 50:  # Skip very thin pages
            continue
            
        pages_data.append({
            'url': page.get('url', ''),
            'title': page.get('title', ''),
            'content': content,
            'word_count': word_count,
            'h1': page.get('h1', ''),
            'meta_description': page.get('meta_description', '')
        })
    
    return pages_data

def run_consolidation_analysis(campaign_id, crawl_json_path, output_path=None):
    """Run consolidation analysis on crawled data"""
    print(f"Starting consolidation analysis for campaign {campaign_id}...")
    
    # Extract data from crawl
    pages_data = extract_crawl_data_for_analysis(crawl_json_path)
    print(f"Extracted {len(pages_data)} indexable pages for analysis")
    
    if len(pages_data) < 2:
        print("Not enough pages for consolidation analysis")
        return []
    
    # Run analysis
    recommendations = analyze_pages_for_consolidation(campaign_id, pages_data)
    
    # Get full report from database
    db_report = get_consolidation_report(campaign_id)
    
    # Format report
    report = {
        'campaign_id': campaign_id,
        'analyzed_pages': len(pages_data),
        'total_recommendations': len(db_report),
        'merge_recommendations': len([r for r in db_report if r[3] == 'merge']),
        'review_recommendations': len([r for r in db_report if r[3] == 'review']),
        'recommendations': []
    }
    
    for rec in db_report:
        report['recommendations'].append({
            'primary_url': rec[0],
            'secondary_url': rec[1], 
            'similarity_score': rec[2],
            'recommendation_type': rec[3],
            'confidence_score': rec[4],
            'reason': rec[5],
            'status': rec[6],
            'created_at': rec[7]
        })
    
    # Save report if output path provided
    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2)
        print(f"Report saved to: {output_path}")
    
    return report

def format_consolidation_section_for_audit(campaign_id):
    """Generate markdown section for SEO audit reports"""
    report = get_consolidation_report(campaign_id)
    
    if not report:
        return "## 🔄 Page Consolidation Analysis\n\nNo consolidation opportunities identified.\n"
    
    merge_recs = [r for r in report if r[3] == 'merge']
    review_recs = [r for r in report if r[3] == 'review']
    
    markdown = "## 🔄 Page Consolidation Analysis\n\n"
    
    if merge_recs:
        markdown += "### High-Confidence Merge Recommendations\n"
        for i, rec in enumerate(merge_recs, 1):
            primary_url, secondary_url, similarity, rec_type, confidence, reason = rec[:6]
            markdown += f"{i}. **Merge: {secondary_url} → {primary_url}**\n"
            markdown += f"   - Similarity: {similarity:.3f} ({similarity*100:.1f}% content overlap)\n"
            markdown += f"   - Confidence: {confidence:.3f}\n"
            markdown += f"   - Impact: {reason}\n\n"
    
    if review_recs:
        markdown += "### Manual Review Needed\n"
        for i, rec in enumerate(review_recs, 1):
            primary_url, secondary_url, similarity, rec_type, confidence, reason = rec[:6]
            markdown += f"{i}. **Review: {primary_url} vs {secondary_url}**\n"
            markdown += f"   - Similarity: {similarity:.3f} (borderline)\n" 
            markdown += f"   - {reason}\n\n"
    
    # Add summary
    markdown += "### Summary\n"
    markdown += f"- **Pages analyzed:** {len(report) + len(merge_recs) + len(review_recs)}\n"  # Rough estimate
    markdown += f"- **Merge recommendations:** {len(merge_recs)}\n"
    markdown += f"- **Manual review items:** {len(review_recs)}\n"
    
    if merge_recs:
        markdown += f"\n**Expected impact:** Consolidating {len(merge_recs)} page pairs will eliminate keyword cannibalization and concentrate ranking authority.\n"
    
    return markdown

# CLI integration for manual runs
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 3:
        print("Usage: python crawler_integration.py <campaign_id> <crawl_json_path> [output_path]")
        sys.exit(1)
    
    campaign_id = int(sys.argv[1])
    crawl_json_path = sys.argv[2]
    output_path = sys.argv[3] if len(sys.argv) > 3 else None
    
    report = run_consolidation_analysis(campaign_id, crawl_json_path, output_path)
    
    print(f"\n=== CONSOLIDATION ANALYSIS COMPLETE ===")
    print(f"Campaign: {campaign_id}")
    print(f"Pages analyzed: {report['analyzed_pages']}")
    print(f"Total recommendations: {report['total_recommendations']}")
    print(f"Merge recommendations: {report['merge_recommendations']}")
    print(f"Review items: {report['review_recommendations']}")
    
    if report['merge_recommendations'] > 0:
        print(f"\n🔥 Found {report['merge_recommendations']} pages that should be consolidated!")
    
    if report['review_recommendations'] > 0:
        print(f"⚠️ {report['review_recommendations']} page pairs need manual review")