#!/usr/bin/env python3
"""
AI Slop Detection Hook

Scans implementation guide markdown files for AI-generated cliché patterns.
Only scans text inside REPLACE: and ADD: blocks (not FIND: blocks).

Usage: python hooks/no-ai-slop.py implementation_guide.md

Exit codes:
- 0: Clean (no AI slop detected)
- 1: AI slop detected
"""

import sys
import re
from typing import List, Tuple

# Configure stdout encoding
sys.stdout.reconfigure(encoding='utf-8')

# AI slop blocklist - FAIL if any found in REPLACE/ADD sections
AI_SLOP_WORDS = [
    'leverage', 'elevate', 'streamline', 'comprehensive', 'cutting-edge', 
    'revolutionize', 'empower', 'harness', 'holistic', 'seamless', 'robust', 
    'synergy', 'game-changer', 'unlock', 'delve', 'dive deep', 'navigate', 
    'landscape', 'at the end of the day', "it's important to note", 
    'in today\'s world', 'look no further', 'second to none', 'nestled in', 
    'boasts', 'tapestry', 'multifaceted', 'spearhead', 'cornerstone', 
    'underpinned', 'underscores', 'realm', 'foster', 'embark', 'moreover', 
    'furthermore', 'in conclusion', 'pivotal', 'paramount', 'transformative', 
    'unparalleled', 'best-in-class', 'world-class', 'utilize', 'facilitate', 
    'endeavor', 'plethora'
]

def extract_replace_add_blocks(content: str) -> List[Tuple[str, int, str]]:
    """
    Extract text from REPLACE: and ADD: blocks with line numbers.
    Returns list of (block_type, line_number, text) tuples.
    """
    blocks = []
    lines = content.split('\n')
    current_block = None
    current_block_lines = []
    start_line = 0
    
    for i, line in enumerate(lines, 1):
        line_stripped = line.strip()
        
        if line_stripped.startswith('REPLACE:'):
            # Save previous block if exists
            if current_block and current_block_lines:
                blocks.append((current_block, start_line, '\n'.join(current_block_lines)))
            
            # Start new REPLACE block - content might be on same line after colon
            current_block = 'REPLACE'
            current_block_lines = []
            start_line = i
            
            # Check if content is on same line after colon
            content_on_line = line_stripped[8:].strip()  # Remove "REPLACE:" prefix
            if content_on_line:
                current_block_lines.append(content_on_line)
            
        elif line_stripped.startswith('ADD:'):
            # Save previous block if exists
            if current_block and current_block_lines:
                blocks.append((current_block, start_line, '\n'.join(current_block_lines)))
            
            # Start new ADD block - content might be on same line after colon
            current_block = 'ADD'
            current_block_lines = []
            start_line = i
            
            # Check if content is on same line after colon
            content_on_line = line_stripped[4:].strip()  # Remove "ADD:" prefix
            if content_on_line:
                current_block_lines.append(content_on_line)
            
        elif line_stripped.startswith('FIND:'):
            # Save previous block if exists and switch to FIND (which we ignore)
            if current_block and current_block_lines:
                blocks.append((current_block, start_line, '\n'.join(current_block_lines)))
            
            current_block = 'FIND'  # We'll ignore FIND blocks
            current_block_lines = []
            start_line = i
            
        elif line_stripped.startswith(('###', '##', '#')):
            # End current block on new section header
            if current_block and current_block_lines:
                blocks.append((current_block, start_line, '\n'.join(current_block_lines)))
            current_block = None
            current_block_lines = []
            
        else:
            # Add line to current block if it's REPLACE or ADD
            if current_block in ['REPLACE', 'ADD']:
                current_block_lines.append(line)
    
    # Don't forget the last block
    if current_block and current_block_lines:
        blocks.append((current_block, start_line, '\n'.join(current_block_lines)))
    
    return [(block_type, line_num, text) for block_type, line_num, text in blocks if block_type in ['REPLACE', 'ADD']]

def scan_for_ai_slop(text: str) -> List[str]:
    """Scan text for AI slop words (case insensitive)."""
    found_words = []
    text_lower = text.lower()
    
    for word in AI_SLOP_WORDS:
        # Use word boundaries for single words, but allow phrase matching for multi-word terms
        if ' ' in word:
            # Multi-word phrase
            if word.lower() in text_lower:
                found_words.append(word)
        else:
            # Single word - use word boundaries
            pattern = r'\b' + re.escape(word.lower()) + r'\b'
            if re.search(pattern, text_lower):
                found_words.append(word)
    
    return found_words

def main():
    if len(sys.argv) != 2:
        print("Usage: python hooks/no-ai-slop.py <implementation_guide.md>", file=sys.stderr)
        sys.exit(1)
    
    file_path = sys.argv[1]
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except FileNotFoundError:
        print(f"Error: File not found: {file_path}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error reading file: {e}", file=sys.stderr)
        sys.exit(1)
    
    # Extract REPLACE and ADD blocks
    blocks = extract_replace_add_blocks(content)
    
    if not blocks:
        print("No REPLACE or ADD blocks found in file.")
        sys.exit(0)
    
    total_violations = 0
    
    for block_type, line_num, block_text in blocks:
        violations = scan_for_ai_slop(block_text)
        
        if violations:
            print(f"{block_type} block at line {line_num}:")
            for word in violations:
                # Find the actual line number within the block where the word appears
                block_lines = block_text.split('\n')
                for i, line in enumerate(block_lines):
                    if word.lower() in line.lower():
                        actual_line = line_num + i
                        print(f"  Line {actual_line}: Found AI slop word '{word}'")
                        total_violations += 1
                        break
            print()
    
    if total_violations > 0:
        print(f"🚫 HOOK FAILED: Found {total_violations} AI slop violation(s)")
        print("Please remove these AI-generated clichés and use more natural language.")
        sys.exit(1)
    else:
        print("[OK] HOOK PASSED: No AI slop detected")
        sys.exit(0)

if __name__ == '__main__':
    main()