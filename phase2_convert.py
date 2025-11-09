#!/usr/bin/env python3
"""
Phase 2: Scan audit blocks and convert Markdown to LaTeX
"""

import sys
import os
import re
from pathlib import Path


def check_audit_blocks(content):
    """
    Check if all audit blocks are marked as ready.
    Returns (ready, unready_count)
    """
    audit_blocks = re.findall(r'<!-- AUDIT:.*?-->', content, re.DOTALL)
    unready = [block for block in audit_blocks if 'READY' not in block]
    return len(unready) == 0, len(unready)


def remove_audit_blocks(content):
    """
    Remove all audit comment blocks from content.
    """
    # Remove <!-- AUDIT: ... --> blocks
    content = re.sub(r'<!-- AUDIT:.*?-->\n?', '', content, flags=re.DOTALL)
    return content


def escape_latex_special_chars(text):
    r"""
    Escape special LaTeX characters that don't interfere with markdown processing.

    Escapes: & % $ # { }
    These don't have markdown meaning, so we can escape them early.

    Preserves:
    - LaTeX math mode content \(...\) and \[...\] (braces inside are NOT escaped)
    - Inline LaTeX commands like \textancientgreek{...}, \textbf{...}, etc.
    - Markdown syntax: * (bold/italic), _ (italic), ` (code)
    """
    # Don't escape if this looks like a LaTeX command already
    if text.strip().startswith('\\'):
        return text

    import re

    # Preserve entire math mode blocks (inline and display)
    math_blocks = []
    def preserve_math(match):
        placeholder = f'\x00MATHBLOCK{len(math_blocks)}\x00'
        math_blocks.append(match.group(0))
        return placeholder

    # Match \(...\) and \[...\] including all content inside
    text = re.sub(r'\\\(.*?\\\)', preserve_math, text, flags=re.DOTALL)
    text = re.sub(r'\\\[.*?\\\]', preserve_math, text, flags=re.DOTALL)

    # Preserve inline LaTeX commands (e.g., \textancientgreek{...}, \textbf{...})
    # Pattern: \commandname{content}
    latex_commands = []
    def preserve_command(match):
        placeholder = f'\x00LATEXCMD{len(latex_commands)}\x00'
        latex_commands.append(match.group(0))
        return placeholder

    text = re.sub(r'\\[a-zA-Z]+\{[^}]*\}', preserve_command, text)

    # Escape special characters that don't have markdown meaning
    # Note: we DON'T escape _ * here because they're used for markdown
    text = text.replace('&', '\\&')   # Ampersand
    text = text.replace('%', '\\%')   # Percent
    text = text.replace('$', '\\$')   # Dollar
    text = text.replace('#', '\\#')   # Hash
    text = text.replace('{', '\\{')   # Left brace
    text = text.replace('}', '\\}')   # Right brace

    # Restore math blocks (these already have proper escaping from the source)
    for i, block in enumerate(math_blocks):
        text = text.replace(f'\x00MATHBLOCK{i}\x00', block)

    # Restore LaTeX commands
    for i, cmd in enumerate(latex_commands):
        text = text.replace(f'\x00LATEXCMD{i}\x00', cmd)

    return text


def parse_markdown_table(lines, start_idx):
    """
    Parse a markdown table starting at start_idx.
    Returns (table_lines, next_idx) where table_lines is list of table rows.
    """
    table_lines = []
    i = start_idx

    # First line should be header
    if i >= len(lines) or '|' not in lines[i]:
        return [], start_idx

    # Collect all lines with pipes, skipping blank lines within the table
    blank_count = 0
    while i < len(lines):
        line = lines[i].strip()
        if '|' in line:
            table_lines.append(line)
            blank_count = 0  # Reset blank counter when we find a table row
            i += 1
        elif not line:
            # Blank line - might be within table, count it
            blank_count += 1
            i += 1
            if blank_count > 2:  # More than 2 consecutive blank lines ends table
                break
        else:
            # Non-table line
            break

    return table_lines, i


def process_inline_formatting(text):
    """
    Process inline markdown formatting (bold, italic, code) in text.
    Used for table cells and other inline contexts.
    """
    # Process in order: code first (to protect it), then bold, then italic

    # Inline code: `code` -> \verb|code| (handles special chars better)
    # But verb doesn't work in all contexts, so use texttt with proper escaping
    def replace_code(match):
        code = match.group(1)
        # For table cells, we need to be careful with special chars
        # Use a simpler approach - just escape the most critical ones
        replacements = [
            ('\\', '\\textbackslash '),
            ('{', '\\{'),
            ('}', '\\}'),
            ('_', '\\_'),
            ('%', '\\%'),
            ('$', '\\$'),
            ('#', '\\#'),
            ('&', '\\&'),
            ('~', '\\textasciitilde '),
            ('^', '\\textasciicircum '),
        ]
        for old, new in replacements:
            code = code.replace(old, new)
        return f'\\texttt{{{code}}}'

    # Handle double backticks first (for literal backticks in code)
    text = re.sub(r'``([^`]+)``', lambda m: f'\\texttt{{{m.group(1)}}}', text)

    # Handle single backticks
    text = re.sub(r'`([^`]+)`', replace_code, text)

    # Bold: **text** or __text__
    text = re.sub(r'\*\*(.+?)\*\*', r'\\textbf{\1}', text)
    text = re.sub(r'__(.+?)__', r'\\textbf{\1}', text)

    # Italic: *text* or _text_ (but not math delimiters)
    text = re.sub(r'(?<!\\)\*(.+?)\*', r'\\textit{\1}', text)
    text = re.sub(r'\b_(.+?)_\b', r'\\textit{\1}', text)

    return text


def convert_table_to_latex(table_lines):
    """
    Convert markdown table to modern LaTeX table using booktabs and tabularx.
    Features:
    - Professional rules (toprule, midrule, bottomrule)
    - Alternating row colors
    - Automatic column width management
    - Text wrapping in cells
    """
    if len(table_lines) < 2:
        return []

    result = []

    # Parse header
    header = [cell.strip() for cell in table_lines[0].split('|') if cell.strip()]
    num_cols = len(header)

    # Create column specification using tabularx
    # Use >{\raggedright\arraybackslash}X for flexible columns with ragged-right alignment
    # This prevents underfull hbox warnings from justified text in narrow columns
    if num_cols == 2:
        # Common pattern: narrow first column for labels/terms
        col_spec = '@{} >{\\bfseries\\raggedright\\arraybackslash}p{0.25\\textwidth} >{\\raggedright\\arraybackslash}X @{}'
    elif num_cols == 3:
        # Three columns: distribute width evenly
        col_spec = '@{} >{\\raggedright\\arraybackslash}X >{\\raggedright\\arraybackslash}X >{\\raggedright\\arraybackslash}X @{}'
    else:
        # Default: all flexible columns with ragged-right alignment
        col_spec = '@{} ' + '>{\\raggedright\\arraybackslash}X ' * num_cols + '@{}'

    # Start table with alternating row colors
    result.append('% Alternating row colors for this table')
    result.append('\\rowcolors{2}{gray!10}{white}')
    result.append('\\begin{table}[h]')
    result.append('\\centering')
    result.append(f'\\begin{{tabularx}}{{\\textwidth}}{{{col_spec}}}')
    result.append('\\toprule')

    # Add header (process inline formatting)
    header_processed = [process_inline_formatting(cell) for cell in header]
    header_latex = ' & '.join(f'\\textbf{{{cell}}}' for cell in header_processed)
    result.append(header_latex + ' \\\\')
    result.append('\\midrule')

    # Skip separator line (usually line 1)
    # Add data rows (starting from line 2)
    for line in table_lines[2:]:
        cells = [cell.strip() for cell in line.split('|') if cell.strip()]
        if cells:
            # Process inline formatting in each cell
            cells_processed = [process_inline_formatting(cell) for cell in cells]
            row_latex = ' & '.join(cells_processed)
            result.append(row_latex + ' \\\\')

    result.append('\\bottomrule')
    result.append('\\end{tabularx}')
    result.append('\\end{table}')
    result.append('\\rowcolors{1}{}{} % Reset row colors after table')
    result.append('')

    return result


def convert_code_block(language, code_lines):
    """
    Convert a fenced code block to appropriate LaTeX based on language annotation.

    Special languages:
    - ancientgreek: Use polyglossia ancient Greek environment
    - sidebar: Create styled sidebar box
    - python, bash, etc: Verbatim code block (default)
    """
    result = []

    if language == 'ancientgreek':
        # Ancient Greek text block
        result.append('\\begin{ancientgreek}')
        result.extend(code_lines)
        result.append('\\end{ancientgreek}')
    elif language == 'sidebar':
        # Styled sidebar block
        result.append('\\begin{sidebar}')
        # Recursively process the sidebar content as markdown
        sidebar_content = '\n'.join(code_lines)
        sidebar_latex = convert_markdown_to_latex(sidebar_content)
        result.append(sidebar_latex)
        result.append('\\end{sidebar}')
    else:
        # Default: verbatim code block with gray background
        result.append('\\begin{mdframed}[backgroundcolor=gray!10]')
        result.append('\\begin{verbatim}')
        result.extend(code_lines)
        result.append('\\end{verbatim}')
        result.append('\\end{mdframed}')

    return result


def parse_blockquote(lines, start_idx):
    """
    Parse a markdown blockquote starting at start_idx.
    Returns (blockquote_content, next_idx) where blockquote_content is the
    extracted text to be processed recursively.
    """
    blockquote_lines = []
    i = start_idx

    while i < len(lines):
        line = lines[i].rstrip()

        # Check if line starts with '>'
        if line.startswith('>'):
            # Remove '>' and optional following space
            quote_text = line[1:]
            if quote_text.startswith(' '):
                quote_text = quote_text[1:]
            blockquote_lines.append(quote_text)
            i += 1
        elif not line.strip():
            # Empty line - might continue blockquote or end it
            # Check next line
            if i + 1 < len(lines) and lines[i + 1].startswith('>'):
                # Continue blockquote with blank line
                blockquote_lines.append('')
                i += 1
            else:
                # End blockquote
                break
        else:
            # Non-blockquote line
            break

    # Join lines back into content for recursive processing
    blockquote_content = '\n'.join(blockquote_lines)
    return blockquote_content, i


def convert_markdown_to_latex(content):
    """
    Convert markdown to LaTeX.
    Handles: headers, bold, italic, inline code, code blocks, lists, tables, blockquotes.
    """
    lines = content.split('\n')
    result = []
    i = 0
    in_itemize = False
    in_enumerate = False
    in_code_block = False
    in_display_math = False
    code_block_lines = []
    code_language = ''

    while i < len(lines):
        line = lines[i]
        original_line = line

        # Check for display math delimiters \[ and \]
        if line.strip() == '\\[':
            in_display_math = True
            result.append(line)
            i += 1
            continue
        if line.strip() == '\\]':
            in_display_math = False
            result.append(line)
            i += 1
            continue

        # Escape special LaTeX characters early (but not inside code blocks, display math, or headers)
        # Skip markdown headers (lines starting with #)
        if not in_code_block and not in_display_math and not original_line.strip().startswith('#'):
            line = escape_latex_special_chars(line)

        # Pass through display math content unchanged
        if in_display_math:
            result.append(line)
            i += 1
            continue

        # Handle fenced code blocks (```)
        if line.strip().startswith('```'):
            if not in_code_block:
                # Starting code block
                in_code_block = True
                code_language = line.strip()[3:].strip()
                code_block_lines = []
                i += 1
                continue
            else:
                # Ending code block - convert based on language
                in_code_block = False
                converted = convert_code_block(code_language, code_block_lines)
                result.extend(converted)
                code_block_lines = []
                code_language = ''
                i += 1
                continue

        # If inside code block, accumulate lines
        if in_code_block:
            code_block_lines.append(line)
            i += 1
            continue

        # Check for blockquote
        if line.startswith('>'):
            blockquote_content, next_i = parse_blockquote(lines, i)
            if blockquote_content:
                result.append('\\begin{quote}')
                # Recursively process the blockquote content as markdown
                # This preserves headers, lists, and all other block-level formatting
                blockquote_latex = convert_markdown_to_latex(blockquote_content)
                result.append(blockquote_latex)
                result.append('\\end{quote}')
                i = next_i
                continue

        # Check for markdown table
        if '|' in line and i + 1 < len(lines) and '|' in lines[i + 1]:
            # Might be a table
            table_lines, next_i = parse_markdown_table(lines, i)
            if len(table_lines) >= 2:
                # Valid table
                table_latex = convert_table_to_latex(table_lines)
                result.extend(table_latex)
                i = next_i
                continue

        # Check for horizontal rule (---, ***, or ___)
        stripped = line.strip()
        if stripped and len(stripped) >= 3:
            if all(c == '-' for c in stripped) or all(c == '*' for c in stripped) or all(c == '_' for c in stripped):
                # This is a horizontal rule
                result.append('')
                result.append('\\noindent\\rule{\\textwidth}{0.5pt}')
                result.append('')
                i += 1
                continue

        # Headers - with optional short titles for headers/TOC
        # If title contains a colon, use part before colon as short title
        def format_section(level_cmd, title):
            """Format a section command with optional short title."""
            title = title.strip()

            # Helper function to process formatting on a title string
            def process_title_formatting(text):
                # Preserve inline math
                inline_math_header = []
                def preserve_inline_math_header(match):
                    placeholder = f'\x00HEADERMATH{len(inline_math_header)}\x00'
                    inline_math_header.append(match.group(0))
                    return placeholder
                text = re.sub(r'\\\(.*?\\\)', preserve_inline_math_header, text)

                # Apply bold and italic
                text = re.sub(r'\*\*(.+?)\*\*', r'\\textbf{\1}', text)
                text = re.sub(r'__(.+?)__', r'\\textbf{\1}', text)
                text = re.sub(r'(?<!\\)\*(.+?)\*', r'\\textit{\1}', text)
                text = re.sub(r'\b_(.+?)_\b', r'\\textit{\1}', text)

                # Restore inline math
                for i_math, math_content in enumerate(inline_math_header):
                    text = text.replace(f'\x00HEADERMATH{i_math}\x00', math_content)

                return text

            # Check if title has a colon for short title
            if ':' in title:
                # Split on first colon BEFORE processing formatting
                short_title = title.split(':', 1)[0].strip()

                # For short title: strip markdown markers (**, __, *, _) but keep inline math
                # First preserve inline math
                inline_math_short = []
                def preserve_inline_math_short(match):
                    placeholder = f'\x00SHORTMATH{len(inline_math_short)}\x00'
                    inline_math_short.append(match.group(0))
                    return placeholder
                short_title_clean = re.sub(r'\\\(.*?\\\)', preserve_inline_math_short, short_title)

                # Remove all markdown formatting markers (they may be unpaired due to colon split)
                short_title_clean = short_title_clean.replace('**', '')  # Remove bold markers
                short_title_clean = short_title_clean.replace('__', '')  # Remove bold markers
                short_title_clean = short_title_clean.replace('*', '')   # Remove italic markers
                short_title_clean = short_title_clean.replace('_', '')   # Remove italic markers

                # Restore inline math
                for i_math, math_content in enumerate(inline_math_short):
                    short_title_clean = short_title_clean.replace(f'\x00SHORTMATH{i_math}\x00', math_content)

                # Process full title with formatting
                full_title_formatted = process_title_formatting(title)
                return f'\\{level_cmd}[{short_title_clean}]{{{full_title_formatted}}}'
            else:
                # No short title, just process the title
                title_formatted = process_title_formatting(title)
                return f'\\{level_cmd}{{{title_formatted}}}'

        if line.startswith('# '):
            line = format_section('chapter', line[2:])
            # Skip further processing for headers
            result.append(line)
            i += 1
            continue
        elif line.startswith('## '):
            line = format_section('section', line[3:])
            # Skip further processing for headers
            result.append(line)
            i += 1
            continue
        elif line.startswith('### '):
            line = format_section('subsection', line[4:])
            # Skip further processing for headers
            result.append(line)
            i += 1
            continue
        elif line.startswith('#### '):
            line = format_section('subsubsection', line[5:])
            # Skip further processing for headers
            result.append(line)
            i += 1
            continue

        # Preserve inline math \(...\) before applying markdown formatting
        inline_math = []
        def preserve_inline_math(match):
            placeholder = f'\x00INLINEMATH{len(inline_math)}\x00'
            inline_math.append(match.group(0))
            return placeholder
        line = re.sub(r'\\\(.*?\\\)', preserve_inline_math, line)

        # Bold and italic (process before inline code to avoid conflicts)
        # Bold: **text** or __text__
        line = re.sub(r'\*\*(.+?)\*\*', r'\\textbf{\1}', line)
        line = re.sub(r'__(.+?)__', r'\\textbf{\1}', line)
        # Italic: *text* or _text_ (but not math delimiters)
        line = re.sub(r'(?<!\\)\*(.+?)\*', r'\\textit{\1}', line)
        line = re.sub(r'\b_(.+?)_\b', r'\\textit{\1}', line)

        # Inline code: `code` -> \texttt{code}
        # Use a more careful regex to handle special LaTeX characters
        def replace_code(match):
            code = match.group(1)
            # Escape special LaTeX characters in code
            code = code.replace('\\', '\\textbackslash{}')
            code = code.replace('{', '\\{')
            code = code.replace('}', '\\}')
            code = code.replace('_', '\\_')
            code = code.replace('%', '\\%')
            code = code.replace('$', '\\$')
            code = code.replace('#', '\\#')
            code = code.replace('&', '\\&')
            code = code.replace('~', '\\textasciitilde{}')
            code = code.replace('^', '\\textasciicircum{}')
            return f'\\texttt{{{code}}}'

        line = re.sub(r'`([^`]+)`', replace_code, line)

        # Lists (basic support)
        if re.match(r'^\s*\d+\.\s+', original_line):
            # Close itemize if switching from bullet to numbered list
            if in_itemize:
                result.append('\\end{itemize}')
                in_itemize = False
            if not in_enumerate:
                result.append('\\begin{enumerate}')
                in_enumerate = True
            indent = len(original_line) - len(original_line.lstrip())
            line = ' ' * indent + '\\item ' + re.sub(r'^\s*\d+\.\s+', '', line)
        elif re.match(r'^\s*[-*+]\s+', original_line):
            # Close enumerate if switching from numbered to bullet list
            if in_enumerate:
                result.append('\\end{enumerate}')
                in_enumerate = False
            if not in_itemize:
                result.append('\\begin{itemize}')
                in_itemize = True
            indent = len(original_line) - len(original_line.lstrip())
            line = ' ' * indent + '\\item ' + re.sub(r'^\s*[-*+]\s+', '', line)
        else:
            # Close lists if we were in one
            if in_enumerate and not re.match(r'^\s*\d+\.\s+', original_line):
                if original_line.strip():  # Only close if not empty line
                    result.append('\\end{enumerate}')
                    in_enumerate = False
            if in_itemize and not re.match(r'^\s*[-*+]\s+', original_line):
                if original_line.strip():  # Only close if not empty line
                    result.append('\\end{itemize}')
                    in_itemize = False

        # Restore inline math content
        for i_math, math_content in enumerate(inline_math):
            line = line.replace(f'\x00INLINEMATH{i_math}\x00', math_content)

        # Empty lines become paragraph breaks
        if not line.strip():
            if result and result[-1].strip():  # Avoid multiple blank lines
                result.append('')
        else:
            result.append(line)

        i += 1

    # Close any open lists
    if in_enumerate:
        result.append('\\end{enumerate}')
    if in_itemize:
        result.append('\\end{itemize}')

    # Close any unclosed code block
    if in_code_block:
        converted = convert_code_block(code_language, code_block_lines)
        result.extend(converted)

    return '\n'.join(result)


def process_file(input_file, output_dir, check_ready=True):
    """
    Process a pass2 file to create pass3 (LaTeX) file.
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    with open(input_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # Check audit blocks if requested
    if check_ready:
        ready, unready_count = check_audit_blocks(content)
        if not ready:
            print(f"Warning: {input_file} has {unready_count} unready audit blocks")
            return None

    # Remove audit blocks
    content = remove_audit_blocks(content)

    # Convert to LaTeX
    latex_content = convert_markdown_to_latex(content)

    # Generate output filename (pass3, .tex extension)
    input_name = Path(input_file).name
    output_file = output_path / input_name.replace('_pass2.md', '_pass3.tex')

    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(latex_content)

    print(f"Converted: {input_file} -> {output_file}")
    return output_file


def process_directory(input_dir, output_dir, check_ready=True):
    """
    Process all pass2 markdown files in a directory.
    """
    input_path = Path(input_dir)
    md_files = sorted(input_path.glob('*_pass2.md'))

    if not md_files:
        print(f"No pass2 markdown files found in {input_dir}")
        return []

    output_files = []
    for md_file in md_files:
        result = process_file(md_file, output_dir, check_ready)
        if result:
            output_files.append(result)

    return output_files


def main():
    if len(sys.argv) < 3:
        print("Usage: phase2_convert.py <input_dir> <output_dir> [--no-check]")
        print("  Processes all *_pass2.md files in input_dir")
        print("  --no-check: Skip audit block readiness check")
        sys.exit(1)

    input_dir = sys.argv[1]
    output_dir = sys.argv[2]
    check_ready = '--no-check' not in sys.argv

    if not os.path.exists(input_dir):
        print(f"Error: Input directory '{input_dir}' not found")
        sys.exit(1)

    output_files = process_directory(input_dir, output_dir, check_ready)

    if output_files:
        print(f"\nSuccessfully converted {len(output_files)} files")
    else:
        print("\nNo files were converted (check for unready audit blocks)")


if __name__ == "__main__":
    main()
