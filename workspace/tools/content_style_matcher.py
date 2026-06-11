#!/usr/bin/env python3
"""
Content Style Matcher

Analyzes existing page content and outputs a style profile that content rewrites must match.

Usage:
  python tools/content_style_matcher.py --url <URL> --crawl <crawl.json>
  python tools/content_style_matcher.py --text <file.txt>
  python tools/content_style_matcher.py --url <URL> --crawl <crawl.json> --audit-id <N>

Stores results in content_style_profiles table if --audit-id provided.
"""

import argparse
import json
import sqlite3
import re
import sys
from typing import Dict, List, Optional
from urllib.parse import urlparse
import math

# Configure stdout encoding
sys.stdout.reconfigure(encoding='utf-8')

def count_syllables(word: str) -> int:
    """Estimate syllable count for vocabulary level analysis."""
    word = word.lower().strip(".,!?;:")
    if len(word) <= 2:
        return 1
    
    # Common patterns
    vowels = "aeiouy"
    syllables = 0
    prev_was_vowel = False
    
    for i, char in enumerate(word):
        is_vowel = char in vowels
        if is_vowel and not prev_was_vowel:
            syllables += 1
        prev_was_vowel = is_vowel
    
    # Handle silent 'e'
    if word.endswith('e') and syllables > 1:
        syllables -= 1
    
    # At least 1 syllable
    return max(1, syllables)

def analyze_vocabulary_level(text: str) -> str:
    """Analyze vocabulary complexity based on syllable count."""
    words = re.findall(r'\b[a-zA-Z]{3,}\b', text)
    if not words:
        return "simple"
    
    total_syllables = sum(count_syllables(word) for word in words)
    avg_syllables = total_syllables / len(words)
    
    if avg_syllables < 1.5:
        return "simple"
    elif avg_syllables < 2.0:
        return "moderate"
    else:
        return "advanced"

def analyze_sentence_structure(text: str) -> Dict[str, any]:
    """Analyze sentence length and structure."""
    # Split into sentences
    sentences = re.split(r'[.!?]+', text)
    sentences = [s.strip() for s in sentences if s.strip() and len(s.strip()) > 3]
    
    if not sentences:
        return {"avg_length": 0, "style": "unknown"}
    
    word_counts = []
    for sentence in sentences:
        words = len(re.findall(r'\b\w+\b', sentence))
        if words > 0:
            word_counts.append(words)
    
    if not word_counts:
        return {"avg_length": 0, "style": "unknown"}
    
    avg_length = sum(word_counts) / len(word_counts)
    
    if avg_length < 12:
        style = "short_punchy"
    elif avg_length < 20:
        style = "medium"
    else:
        style = "long_detailed"
    
    return {
        "avg_length": round(avg_length, 1),
        "style": style
    }

def analyze_tone(text: str) -> str:
    """Analyze writing tone."""
    text_lower = text.lower()
    
    # Count indicators
    formal_indicators = len(re.findall(r'\b(furthermore|however|therefore|consequently|thus|moreover|nevertheless)\b', text_lower))
    technical_indicators = len(re.findall(r'\b(implementation|optimization|configuration|methodology|analysis|compliance)\b', text_lower))
    casual_indicators = len(re.findall(r'\b(awesome|great|cool|easy|simple|quick|just|really|pretty|quite)\b', text_lower))
    conversational_indicators = len(re.findall(r'\b(you\'ll|you\'re|we\'ll|let\'s|here\'s|that\'s)\b', text_lower))
    
    total_words = len(re.findall(r'\b\w+\b', text))
    if total_words < 50:
        return "professional"  # Default for short content
    
    # Calculate ratios
    formal_ratio = formal_indicators / (total_words / 100)
    technical_ratio = technical_indicators / (total_words / 100)
    casual_ratio = casual_indicators / (total_words / 100)
    conversational_ratio = conversational_indicators / (total_words / 100)
    
    # Determine tone
    if technical_ratio > 2:
        return "technical"
    elif formal_ratio > 1.5:
        return "formal"
    elif conversational_ratio > 1:
        return "conversational"
    elif casual_ratio > 1:
        return "casual"
    else:
        return "professional"

def analyze_person(text: str) -> str:
    """Determine if content uses first, second, or third person."""
    text_lower = text.lower()
    
    first_person = len(re.findall(r'\b(we|our|us|i|my|me)\b', text_lower))
    second_person = len(re.findall(r'\b(you|your|yours)\b', text_lower))
    third_person = len(re.findall(r'\b(they|their|them|the company|this business|it|its)\b', text_lower))
    
    # Determine primary person
    if second_person > first_person and second_person > third_person:
        return "second"
    elif first_person > third_person:
        return "first"
    else:
        return "third"

def analyze_contractions(text: str) -> bool:
    """Check if text uses contractions."""
    contractions = re.findall(r'\b\w+\'(?:t|s|re|ll|ve|d)\b', text)
    return len(contractions) > 0

def analyze_paragraph_structure(text: str) -> int:
    """Analyze average paragraph length in words."""
    # Split by double newlines or similar paragraph indicators
    paragraphs = re.split(r'\n\s*\n', text)
    paragraphs = [p.strip() for p in paragraphs if p.strip()]
    
    if not paragraphs:
        return 0
    
    total_words = sum(len(re.findall(r'\b\w+\b', para)) for para in paragraphs)
    return round(total_words / len(paragraphs))

def analyze_voice_ratio(text: str) -> int:
    """Estimate active vs passive voice ratio."""
    # Simple heuristic: count "by" phrases and forms of "to be" + past participles
    passive_indicators = len(re.findall(r'\b(?:is|are|was|were|been|being)\s+\w+(?:ed|en)\b', text, re.IGNORECASE))
    total_sentences = len(re.split(r'[.!?]+', text))
    
    if total_sentences == 0:
        return 50
    
    active_percentage = max(0, 100 - (passive_indicators / total_sentences * 100))
    return round(active_percentage)

def load_page_from_crawl(url: str, crawl_path: str) -> Optional[str]:
    """Load page content from crawl JSON."""
    try:
        with open(crawl_path, 'r', encoding='utf-8') as f:
            crawl_data = json.load(f)
        
        for page in crawl_data['pages']:
            if page['url'] == url:
                return page.get('body_text', '')
        
        return None
    except Exception as e:
        print(f"Error loading crawl data: {e}", file=sys.stderr)
        return None

def analyze_content_style(text: str) -> Dict:
    """Analyze content and return style profile."""
    if not text or len(text.strip()) < 50:
        return {
            "error": "Insufficient content for analysis (minimum 50 characters)"
        }
    
    # Clean text
    text = re.sub(r'<[^>]+>', '', text)  # Remove HTML
    text = re.sub(r'\s+', ' ', text)  # Normalize whitespace
    
    # Analyze components
    sentence_analysis = analyze_sentence_structure(text)
    vocabulary = analyze_vocabulary_level(text)
    tone = analyze_tone(text)
    person = analyze_person(text)
    uses_contractions = analyze_contractions(text)
    avg_paragraph_words = analyze_paragraph_structure(text)
    active_voice_pct = analyze_voice_ratio(text)
    
    # Generate style summary
    style_parts = []
    
    if sentence_analysis["style"] == "short_punchy":
        style_parts.append("Write in short, direct sentences")
    elif sentence_analysis["style"] == "long_detailed":
        style_parts.append("Write in detailed, comprehensive sentences")
    else:
        style_parts.append("Use moderate-length sentences")
    
    if person == "second":
        style_parts.append("Use 'you/your' language")
    elif person == "first":
        style_parts.append("Use 'we/our' language")
    else:
        style_parts.append("Use third-person perspective")
    
    if uses_contractions:
        style_parts.append("Contractions OK")
    else:
        style_parts.append("Avoid contractions")
    
    if vocabulary == "simple":
        style_parts.append("Keep vocabulary simple — avoid jargon")
    elif vocabulary == "advanced":
        style_parts.append("Use sophisticated vocabulary when appropriate")
    
    if tone == "technical":
        style_parts.append("Technical tone appropriate")
    elif tone == "conversational":
        style_parts.append("Conversational and approachable")
    elif tone == "casual":
        style_parts.append("Casual and friendly")
    else:
        style_parts.append("Professional but approachable")
    
    style_summary = ". ".join(style_parts) + "."
    
    return {
        "avg_sentence_length": sentence_analysis["avg_length"],
        "sentence_style": sentence_analysis["style"],
        "vocabulary": vocabulary,
        "tone": tone,
        "person": person,
        "uses_contractions": uses_contractions,
        "avg_paragraph_words": avg_paragraph_words,
        "active_voice_pct": active_voice_pct,
        "style_summary": style_summary
    }

def save_to_database(audit_id: int, url: str, style_data: Dict, db_path: str = 'data/rankings.db'):
    """Save style profile to database."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Create table if it doesn't exist
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS content_style_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_id INTEGER,
            url TEXT,
            style_json TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Insert or update
    cursor.execute('''
        INSERT OR REPLACE INTO content_style_profiles 
        (audit_id, url, style_json) VALUES (?, ?, ?)
    ''', (audit_id, url, json.dumps(style_data)))
    
    conn.commit()
    conn.close()

def main():
    parser = argparse.ArgumentParser(description='Analyze content style for rewrite matching')
    parser.add_argument('--url', help='Page URL to analyze')
    parser.add_argument('--crawl', help='Path to crawl JSON file')
    parser.add_argument('--text', help='Path to text file to analyze')
    parser.add_argument('--audit-id', type=int, help='Audit ID (saves to database)')
    parser.add_argument('--output', help='Output JSON file path')
    
    args = parser.parse_args()
    
    # Get content
    content = None
    url = args.url
    
    if args.text:
        try:
            with open(args.text, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception as e:
            print(f"Error reading text file: {e}", file=sys.stderr)
            sys.exit(1)
    elif args.url and args.crawl:
        content = load_page_from_crawl(args.url, args.crawl)
        if not content:
            print(f"Page not found in crawl data: {args.url}", file=sys.stderr)
            sys.exit(1)
    else:
        print("Error: Must provide either --text or both --url and --crawl", file=sys.stderr)
        parser.print_help()
        sys.exit(1)
    
    # Analyze content
    style_profile = analyze_content_style(content)
    
    if 'error' in style_profile:
        print(f"Error: {style_profile['error']}", file=sys.stderr)
        sys.exit(1)
    
    # Output results
    print("Content Style Analysis")
    print("=" * 50)
    print(f"Average sentence length: {style_profile['avg_sentence_length']} words")
    print(f"Sentence style: {style_profile['sentence_style']}")
    print(f"Vocabulary level: {style_profile['vocabulary']}")
    print(f"Tone: {style_profile['tone']}")
    print(f"Person: {style_profile['person']}")
    print(f"Uses contractions: {style_profile['uses_contractions']}")
    print(f"Average paragraph words: {style_profile['avg_paragraph_words']}")
    print(f"Active voice percentage: {style_profile['active_voice_pct']}%")
    print()
    print("Style Guide:")
    print(style_profile['style_summary'])
    
    # Save to database if audit_id provided
    if args.audit_id and url:
        save_to_database(args.audit_id, url, style_profile)
        print(f"\\n[OK] Style profile saved to database (audit_id: {args.audit_id})")
    
    # Save to output file if requested
    if args.output:
        try:
            with open(args.output, 'w', encoding='utf-8') as f:
                json.dump(style_profile, f, indent=2)
            print(f"\\n📁 Style profile saved to {args.output}")
        except Exception as e:
            print(f"\\nError saving output file: {e}", file=sys.stderr)

if __name__ == '__main__':
    main()