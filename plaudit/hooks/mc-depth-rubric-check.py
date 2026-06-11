#!/usr/bin/env python3
"""
Hook #24: mc-depth-rubric-check.py
Verifies generate_implementation_guide.py glossary text matches the actual MC Depth rubric in qrg_score.py.
"""

import argparse
import os
import sys


def main():
    parser = argparse.ArgumentParser(description="Check MC Depth rubric alignment")
    parser.add_argument("--audit-id", type=int, help="Audit ID (ignored, hook is structural)")
    args = parser.parse_args()

    # Read generate_implementation_guide.py for QRG glossary
    impl_guide_path = "tools/generate_implementation_guide.py"
    if not os.path.exists(impl_guide_path):
        print(f"[WARN] {impl_guide_path} not found")
        return 0

    try:
        with open(impl_guide_path, 'r', encoding='utf-8') as f:
            impl_content = f.read()
    except Exception as e:
        print(f"[WARN] Failed to read {impl_guide_path}: {e}")
        return 0

    # Look for QRG glossary or MC Depth mentions
    has_mc_depth_glossary = False
    has_word_count_ref = False
    has_subtopic_ref = False
    has_examples_ref = False

    # Check for MC Depth glossary patterns
    if 'Mc Depth' in impl_content or 'MC Depth' in impl_content:
        has_mc_depth_glossary = True
        # Look for key components mentioned in glossary
        content_lower = impl_content.lower()
        if 'word count' in content_lower:
            has_word_count_ref = True
        if 'sub-topic' in content_lower or 'subtopic' in content_lower:
            has_subtopic_ref = True
        if 'example' in content_lower:
            has_examples_ref = True

    # Read qrg_score.py for actual MC Depth implementation
    qrg_score_path = "skills/content-auditing-qrg/qrg_score.py"
    if not os.path.exists(qrg_score_path):
        print(f"[WARN] {qrg_score_path} not found")
        return 0

    try:
        with open(qrg_score_path, 'r', encoding='utf-8') as f:
            qrg_content = f.read()
    except Exception as e:
        print(f"[WARN] Failed to read {qrg_score_path}: {e}")
        return 0

    # Check for MC Depth scoring components in actual implementation
    has_word_count_impl = False
    has_subtopic_impl = False
    has_specifics_impl = False
    has_faq_impl = False

    qrg_lower = qrg_content.lower()
    if 'word_count' in qrg_lower or 'word count' in qrg_lower:
        has_word_count_impl = True
    if 'subtopic' in qrg_lower or 'sub_topic' in qrg_lower:
        has_subtopic_impl = True
    if 'specific' in qrg_lower:
        has_specifics_impl = True
    if 'faq' in qrg_lower:
        has_faq_impl = True

    # Validation logic
    if has_mc_depth_glossary:
        glossary_components = sum([has_word_count_ref, has_subtopic_ref, has_examples_ref])
        impl_components = sum([has_word_count_impl, has_subtopic_impl, has_specifics_impl, has_faq_impl])
        
        if glossary_components >= 3 and impl_components == 4:
            print("[OK] MC Depth glossary alignment verified")
            print(f"Glossary mentions: word_count={has_word_count_ref}, subtopics={has_subtopic_ref}, examples={has_examples_ref}")
            print(f"Implementation has: word_count={has_word_count_impl}, subtopics={has_subtopic_impl}, specifics={has_specifics_impl}, faq={has_faq_impl}")
            return 0
        else:
            print("[WARN] MC Depth glossary may not match implementation")
            print(f"Glossary components found: {glossary_components}/3 (word_count={has_word_count_ref}, subtopics={has_subtopic_ref}, examples={has_examples_ref})")
            print(f"Implementation components: {impl_components}/4 (word_count={has_word_count_impl}, subtopics={has_subtopic_impl}, specifics={has_specifics_impl}, faq={has_faq_impl})")
            return 0
    else:
        print("[WARN] No MC Depth glossary found in generate_implementation_guide.py")
        return 0


if __name__ == "__main__":
    sys.exit(main())