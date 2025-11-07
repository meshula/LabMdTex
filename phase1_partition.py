#!/usr/bin/env python3
"""
Phase 1 - Step 1: Partition markdown file by top-level headers
"""

import sys
import os
import re
from pathlib import Path


def partition_markdown(input_file, output_dir):
    """
    Partition a markdown file into numbered files separated by top-level # breaks.
    Ignores # headers inside code blocks (triple backticks).

    Args:
        input_file: Path to input markdown file
        output_dir: Directory to write partitioned files
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    with open(input_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # Split by top-level headers (# followed by space, not ## or more)
    # Keep the header with each section
    # Ignore headers inside code blocks
    sections = []
    current_section = []
    in_code_block = False

    for line in content.split('\n'):
        # Check for code block delimiters (triple backticks)
        if line.strip().startswith('```'):
            in_code_block = not in_code_block
            current_section.append(line)
            continue

        # Check if this is a top-level header (only if not in code block)
        if not in_code_block and re.match(r'^# [^#]', line):
            # Save previous section if it exists
            if current_section:
                sections.append('\n'.join(current_section))
            # Start new section with this header
            current_section = [line]
        else:
            current_section.append(line)

    # Don't forget the last section
    if current_section:
        sections.append('\n'.join(current_section))

    # Write numbered files
    input_basename = Path(input_file).stem
    for i, section in enumerate(sections, start=1):
        output_file = output_path / f"{input_basename}_part{i:03d}.md"
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(section)
        print(f"Created: {output_file}")

    print(f"\nPartitioned {len(sections)} sections from {input_file}")
    return len(sections)


def main():
    if len(sys.argv) != 3:
        print("Usage: phase1_partition.py <input.md> <output_dir>")
        sys.exit(1)

    input_file = sys.argv[1]
    output_dir = sys.argv[2]

    if not os.path.exists(input_file):
        print(f"Error: Input file '{input_file}' not found")
        sys.exit(1)

    partition_markdown(input_file, output_dir)


if __name__ == "__main__":
    main()
