#!/usr/bin/env python3
"""
Phase 1 - Step 2: Convert MathJax $ and $$ to () and [[]] form
with audit comment blocks
"""

import sys
import os
import re
from pathlib import Path


def convert_mathjax(content, source_file=None):
    """
    Convert MathJax delimiters with context-aware handling:\n    - $ ... $ -> \\\\( ... \\\\) [inline math]\n    - $$ ... $$ -> \\\\( ... \\\\) [inline context: surrounded by text]\n    - $$ ... $$ -> \\\\[ ... \\\\] [display context: isolated on line]

    Returns (converted_content, audit_entries).
    audit_entries is a list of dicts with 'line', 'original', 'conversions'.
    """
    result = []
    audit_entries = []
    lines = content.split('\n')
    i = 0

    while i < len(lines):
        line = lines[i]
        original_line = line
        conversions = []
        line_number = i + 1  # 1-indexed for human readability

        # Handle display math ($$...$$) - can span multiple lines
        if '$$' in line:
            # Check for inline $$ ... $$ on same line - context-aware conversion
            while '$$' in line:
                match = re.search(r'\$\$(.*?)\$\$', line, re.DOTALL)
                if match:
                    math_content = match.group(1)
                    
                    # Determine if inline or display based on surrounding context
                    before_text = line[:match.start()].strip()
                    after_text = line[match.end():].strip()
                    
                    if before_text or after_text:
                        # Inline context: non-whitespace text before or after
                        replacement = f'\\({math_content}\\)'
                        conversions.append(f'$${math_content}$$ -> \\({math_content}\\) [inline context]')
                    else:
                        # Display context: isolated on line (only whitespace around it)
                        replacement = f'\\[{math_content}\\]'
                        conversions.append(f'$${math_content}$$ -> \\[{math_content}\\] [display context]')
                    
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
                        # Filter out blank lines (invalid in LaTeX display math)
                        math_lines_filtered = [line for line in math_lines if line.strip()]
                        math_content = '\n'.join(math_lines_filtered)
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

            # Record audit entry for centralized audit.md
            audit_entries.append({
                'source_file': source_file,
                'line': line_number,
                'original': original_line,
                'conversions': conversions.copy()
            })

        i += 1

    return '\n'.join(result), audit_entries


def append_to_audit_log(audit_file, audit_entries, output_file):
    """
    Append audit entries to the centralized audit.md file.
    Creates the file if it doesn't exist.
    """
    mode = 'a' if audit_file.exists() else 'w'

    with open(audit_file, mode, encoding='utf-8') as f:
        if mode == 'w':
            # Write header for new file
            f.write('# MathJax Conversion Audit Log\n\n')
            f.write('This file tracks all MathJax-to-LaTeX conversions for review.\n')
            f.write('Each entry shows the source location, original text, and conversions.\n\n')
            f.write('---\n\n')

        for entry in audit_entries:
            f.write(f"## Audit Entry\n\n")
            f.write(f"**Source:** `{entry['source_file']}:{entry['line']}`  \n")
            f.write(f"**Output:** `{output_file}:{entry['line']}`  \n")
            f.write(f"**Status:** NOT READY (needs review)\n\n")
            f.write(f"**Original text:**\n")
            f.write(f"```\n{entry['original']}\n```\n\n")
            f.write(f"**Conversions:**\n")
            for conv in entry['conversions']:
                f.write(f"- `{conv}`\n")
            f.write(f"\n---\n\n")


def process_file(input_file, output_dir, audit_file):
    """
    Process a single markdown file, converting MathJax delimiters.
    Appends audit entries to the centralized audit.md file.
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    with open(input_file, 'r', encoding='utf-8') as f:
        content = f.read()

    converted, audit_entries = convert_mathjax(content, source_file=str(input_file))

    # Generate output filename (pass2)
    input_name = Path(input_file).name
    output_file = output_path / input_name.replace('.md', '_pass2.md')

    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(converted)

    # Append to centralized audit log
    if audit_entries:
        append_to_audit_log(audit_file, audit_entries, str(output_file))

    print(f"Converted: {input_file} -> {output_file}")
    if audit_entries:
        print(f"  Logged {len(audit_entries)} audit entries to {audit_file}")

    return output_file


def process_directory(input_dir, output_dir):
    """
    Process all markdown files in a directory.
    Creates a centralized audit.md in the output directory.
    """
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    md_files = sorted(input_path.glob('*.md'))

    if not md_files:
        print(f"No markdown files found in {input_dir}")
        return

    # Centralized audit log in output directory
    audit_file = output_path / 'audit.md'

    # Remove old audit file if it exists (start fresh)
    if audit_file.exists():
        audit_file.unlink()
        print(f"Removed old audit log: {audit_file}")

    for md_file in md_files:
        # Skip pass2 files
        if '_pass2' not in md_file.name:
            process_file(md_file, output_dir, audit_file)

    if audit_file.exists():
        print(f"\nCentralized audit log created: {audit_file}")
        print("An LLM can review this file to systematically check all conversions.")


def main():
    if len(sys.argv) != 3:
        print("Usage: phase1_mathjax.py <input_dir> <output_dir>")
        print("  Processes all .md files in input_dir")
        print("  Creates audit.md in output_dir for LLM review")
        sys.exit(1)

    input_dir = sys.argv[1]
    output_dir = sys.argv[2]

    if not os.path.exists(input_dir):
        print(f"Error: Input directory '{input_dir}' not found")
        sys.exit(1)

    process_directory(input_dir, output_dir)


if __name__ == "__main__":
    main()