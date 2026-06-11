#!/usr/bin/env python3
"""
Industry Validation Hook

Pre-delivery validation to ensure content doesn't contain cross-industry contamination.
Can be called before DB writes or doc generation.

Usage:
    from hooks.industry_validation_hook import validate_before_save
    
    # Before saving recommendations
    is_valid, errors = validate_before_save(audit_id, recommendations_list)
    
    # Before document generation
    is_valid, errors = validate_before_doc_generation(audit_id, content_dict)
"""

import sqlite3
import sys
import os
from typing import List, Dict, Tuple, Any

# Add tools directory to path for imports
workspace = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(workspace, 'tools'))

try:
    from industry_validator import (
        get_industry_for_audit, 
        validate_content_mismatch, 
        check_recommendation_validity
    )
except ImportError:
    print("WARNING: Could not import industry_validator. Industry validation disabled.")
    
    def get_industry_for_audit(*args, **kwargs):
        return 'general'
    
    def validate_content_mismatch(*args, **kwargs):
        return True, []
    
    def check_recommendation_validity(*args, **kwargs):
        return True, []

def validate_recommendations_batch(audit_id: int, recommendations: List[Dict], db_path: str = 'data/rankings.db') -> Tuple[bool, List[str]]:
    """
    Validate a batch of recommendations for industry mismatch.
    
    Args:
        audit_id: Audit ID to determine industry context
        recommendations: List of recommendation dicts with 'title' and 'details' keys
        db_path: Database path
        
    Returns:
        (is_valid, list_of_errors)
    """
    industry = get_industry_for_audit(db_path, audit_id)
    if not industry:
        return True, []  # No validation if industry unknown
    
    errors = []
    
    for i, rec in enumerate(recommendations):
        title = rec.get('title', '')
        details = rec.get('details', '')
        page_url = rec.get('page_url', f'recommendation_{i}')
        
        is_valid, violations = check_recommendation_validity(title, details, industry)
        if not is_valid:
            errors.append(f"Rec {i+1} ({page_url}): {'; '.join(violations)}")
    
    return len(errors) == 0, errors

def validate_content_rewrites_batch(audit_id: int, rewrites: List[Dict], db_path: str = 'data/rankings.db') -> Tuple[bool, List[str]]:
    """
    Validate a batch of content rewrites for industry mismatch.
    
    Args:
        audit_id: Audit ID to determine industry context
        rewrites: List of rewrite dicts with 'suggested_content' key
        db_path: Database path
        
    Returns:
        (is_valid, list_of_errors)
    """
    industry = get_industry_for_audit(db_path, audit_id)
    if not industry:
        return True, []  # No validation if industry unknown
    
    errors = []
    
    for i, rewrite in enumerate(rewrites):
        suggested = rewrite.get('suggested_content', '')
        element_type = rewrite.get('element_type', f'element_{i}')
        page_url = rewrite.get('page_url', f'rewrite_{i}')
        
        if suggested:
            is_valid, violations = validate_content_mismatch(suggested, industry)
            if not is_valid:
                errors.append(f"Rewrite {element_type} ({page_url}): {'; '.join(violations)}")
    
    return len(errors) == 0, errors

def validate_before_save(audit_id: int, data: List[Dict], data_type: str = 'recommendations', db_path: str = 'data/rankings.db') -> Tuple[bool, List[str]]:
    """
    Main validation function to call before saving data.
    
    Args:
        audit_id: Audit ID
        data: List of data dictionaries to validate
        data_type: Type of data ('recommendations', 'content_rewrites', etc.)
        db_path: Database path
        
    Returns:
        (is_valid, list_of_errors)
    """
    if not data:
        return True, []
    
    if data_type == 'recommendations':
        return validate_recommendations_batch(audit_id, data, db_path)
    elif data_type == 'content_rewrites':
        return validate_content_rewrites_batch(audit_id, data, db_path)
    else:
        # Generic validation for unknown types
        industry = get_industry_for_audit(db_path, audit_id)
        if not industry:
            return True, []
        
        errors = []
        for i, item in enumerate(data):
            # Try to find text content in various fields
            text_content = ""
            for field in ['content', 'text', 'description', 'details', 'title']:
                if field in item and item[field]:
                    text_content += f" {item[field]}"
            
            if text_content.strip():
                is_valid, violations = validate_content_mismatch(text_content.strip(), industry)
                if not is_valid:
                    errors.append(f"Item {i+1}: {'; '.join(violations)}")
        
        return len(errors) == 0, errors

def validate_before_doc_generation(audit_id: int, content_sections: Dict[str, str], db_path: str = 'data/rankings.db') -> Tuple[bool, List[str]]:
    """
    Validate content before generating deliverable documents.
    
    Args:
        audit_id: Audit ID
        content_sections: Dict mapping section names to content
        db_path: Database path
        
    Returns:
        (is_valid, list_of_errors)
    """
    industry = get_industry_for_audit(db_path, audit_id)
    if not industry:
        return True, []
    
    errors = []
    
    for section_name, content in content_sections.items():
        if content and isinstance(content, str):
            is_valid, violations = validate_content_mismatch(content, industry)
            if not is_valid:
                errors.append(f"Section '{section_name}': {'; '.join(violations)}")
    
    return len(errors) == 0, errors

def sanitize_content_for_industry(content: str, target_industry: str) -> str:
    """
    Attempt to sanitize content by removing industry-specific contamination.
    This is a last resort - prevention is better than cleaning.
    
    Args:
        content: Content to sanitize
        target_industry: Target industry context
        
    Returns:
        Sanitized content string
    """
    if not content:
        return content
    
    is_valid, violations = validate_content_mismatch(content, target_industry)
    if is_valid:
        return content
    
    # For now, just return a placeholder
    # In the future, this could implement more sophisticated cleaning
    return "[CONTENT BLOCKED: Cross-industry terminology detected]"

def get_validation_report(audit_id: int, db_path: str = 'data/rankings.db') -> Dict[str, Any]:
    """
    Generate a validation report for an audit.
    
    Args:
        audit_id: Audit ID
        db_path: Database path
        
    Returns:
        Dict with validation results
    """
    industry = get_industry_for_audit(db_path, audit_id)
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Check recommendations
        cursor.execute("""
            SELECT title, details, page_url 
            FROM recommendations 
            WHERE audit_id = ?
        """, (audit_id,))
        
        recommendations = [
            {'title': row[0], 'details': row[1], 'page_url': row[2]}
            for row in cursor.fetchall()
        ]
        
        # Check content rewrites
        cursor.execute("""
            SELECT element_type, suggested_content, page_url
            FROM content_rewrites 
            WHERE audit_id = ?
        """, (audit_id,))
        
        rewrites = [
            {'element_type': row[0], 'suggested_content': row[1], 'page_url': row[2]}
            for row in cursor.fetchall()
        ]
        
        conn.close()
        
        # Validate both
        rec_valid, rec_errors = validate_recommendations_batch(audit_id, recommendations, db_path)
        rewrite_valid, rewrite_errors = validate_content_rewrites_batch(audit_id, rewrites, db_path)
        
        return {
            'audit_id': audit_id,
            'industry': industry,
            'recommendations_valid': rec_valid,
            'recommendations_errors': rec_errors,
            'content_rewrites_valid': rewrite_valid,
            'content_rewrites_errors': rewrite_errors,
            'overall_valid': rec_valid and rewrite_valid,
            'total_errors': len(rec_errors) + len(rewrite_errors)
        }
        
    except Exception as e:
        return {
            'audit_id': audit_id,
            'industry': industry,
            'error': str(e),
            'overall_valid': False
        }

if __name__ == '__main__':
    # Test the validation hook
    import argparse
    
    parser = argparse.ArgumentParser(description='Test industry validation hook')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()
    
    report = get_validation_report(args.audit_id, args.db)
    
    print(f"Industry Validation Report for Audit {args.audit_id}")
    print(f"Industry: {report.get('industry', 'Unknown')}")
    print(f"Overall Valid: {report.get('overall_valid', False)}")
    print(f"Total Errors: {report.get('total_errors', 0)}")
    
    if report.get('recommendations_errors'):
        print(f"\nRecommendation Errors ({len(report['recommendations_errors'])}):")
        for error in report['recommendations_errors']:
            print(f"  - {error}")
    
    if report.get('content_rewrites_errors'):
        print(f"\nContent Rewrite Errors ({len(report['content_rewrites_errors'])}):")
        for error in report['content_rewrites_errors']:
            print(f"  - {error}")
    
    if report.get('error'):
        print(f"Validation Error: {report['error']}")