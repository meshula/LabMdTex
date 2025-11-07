#!/usr/bin/env python3
"""
Phase 1 - Step 2: Convert MathJax $ and $$ to () and [[]] form
with audit comment blocks
"""

import sys
import os
import re
from pathlib import Path


def convert_mathjax(content):
    """
    Convert MathJax delimiters:
    - $$ ... $$ -> \\[ ... \\]
    - $ ... $ -> \\( ... \\)

    Returns converted content with audit blocks.
    """
    result = []
    lines = content.split('\n')
    i = 0

    while i < len(lines):
        line = lines[i]
        original_line = line
        conversions = []

        # Handle display math ($$...$$) - can span multiple lines
        if '$$' in line:
            # Check for inline $$ ... $$ on same line
            while '$$' in line:
                match = re.search(r'\$\$(.*?)\$\$', line, re.DOTALL)
                if match:
                    math_content = match.group(1)
                    replacement = f'\\[{math_content}\\]'
                    conversions.append(f'$${math_content}$$ -> \\[{math_content}\\]')
                    line = line[:match.start()] + replacement + line[match.end():]
                else:
                    # Multiline display math starting
                    math_lines = [line[line.index('$$') + 2:]]
                    i += 1
                    while i < len(lines) and '$$' not in lines[i]:
                        math_lines.append(lines[i])
                        i += 1
                    if i < len(lines):
                        end_line = lines[i]
                        end_idx = end_line.index('$$')
                        math_lines.append(end_line[:end_idx])
                        math_content = '\n'.join(math_lines)
                        # Replace in original line
                        start_idx = line.index('$$')
                        line = line[:start_idx] + f'\\[{math_content}\\]' + end_line[end_idx + 2:]
                        conversions.append(f'$${math_content}$$ -> \\[{math_content}\\]')
                    break

        # Handle inline math ($...$)
        # Must be careful not to match $$
        temp_line = line
        while '$' in temp_line:
            # Find first single $ (not $$)
            match = re.search(r'(?<!\$)\$(?!\$)(.*?)(?<!\$)\$(?!\$)', temp_line)
            if match:
                math_content = match.group(1)
                replacement = f'\\({math_content}\\)'
                conversions.append(f'${math_content}$ -> \\({math_content}\\)')
                temp_line = temp_line[:match.start()] + replacement + temp_line[match.end():]
            else:
                break

        if conversions:
            line = temp_line

        result.append(line)

        # Add audit block if conversions were made
        if conversions and original_line != line:
            result.append('')
            result.append('<!-- AUDIT: MathJax conversion')
            result.append(f'Original: {original_line}')
            for conv in conversions:
                result.append(f'  {conv}')
            result.append('-->')
            result.append('')

        i += 1

    return '\n'.join(result)


def process_file(input_file, output_dir):
    """
    Process a single markdown file, converting MathJax delimiters.
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    with open(input_file, 'r', encoding='utf-8') as f:
        content = f.read()

    converted = convert_mathjax(content)

    # Generate output filename (pass2)
    input_name = Path(input_file).name
    output_file = output_path / input_name.replace('.md', '_pass2.md')

    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(converted)

    print(f"Converted: {input_file} -> {output_file}")
    return output_file


def process_directory(input_dir, output_dir):
    """
    Process all markdown files in a directory.
    """
    input_path = Path(input_dir)
    md_files = sorted(input_path.glob('*.md'))

    if not md_files:
        print(f"No markdown files found in {input_dir}")
        return

    for md_file in md_files:
        # Skip pass2 files
        if '_pass2' not in md_file.name:
            process_file(md_file, output_dir)


def main():
    if len(sys.argv) != 3:
        print("Usage: phase1_mathjax.py <input_dir> <output_dir>")
        print("  Processes all .md files in input_dir")
        sys.exit(1)

    input_dir = sys.argv[1]
    output_dir = sys.argv[2]

    if not os.path.exists(input_dir):
        print(f"Error: Input directory '{input_dir}' not found")
        sys.exit(1)

    process_directory(input_dir, output_dir)


if __name__ == "__main__":
    main()
