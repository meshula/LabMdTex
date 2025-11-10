#!/usr/bin/env python3
"""
LabPublisher Unified Processor

Single-pass Markdown + MathJax → LaTeX converter with context-aware math handling.

Architecture: Consolidated from phase1/phase2 pipeline for clearer reasoning
and atomic transformations.

Usage:
    markdown_to_latex.py input.md output.tex [--preamble path] [--postamble path]
"""

import sys
import re
import argparse
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class ProcessorConfig:
    """Configuration for the unified processor."""
    preamble_path: Path
    postamble_path: Path
    book_style: bool = True
    unicode_support: bool = True
    debug_output: bool = False


@dataclass
class ProcessingContext:
    """Track state during processing."""
    input_file: Path
    output_file: Path
    line_number: int = 0
    in_math_mode: bool = False
    chapter_count: int = 0
    conversion_stats: Dict[str, int] = field(default_factory=dict)

    def log_conversion(self, conversion_type: str):
        self.conversion_stats[conversion_type] = self.conversion_stats.get(conversion_type, 0) + 1


class ConversionError(Exception):
    """Raised when conversion fails with context."""
    def __init__(self, message: str, line: int, context: str):
        self.message = message
        self.line = line
        self.context = context
        super().__init__(self.format_message())

    def format_message(self):
        return f"Line {self.line}: {self.message}\nContext: {self.context}"


# ============================================================================
# STAGE 1: INPUT PROCESSING
# ============================================================================

def read_markdown(filepath: Path) -> str:
    """Read and validate markdown input."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        return content
    except FileNotFoundError:
        raise ConversionError(f"Input file not found: {filepath}", 0, str(filepath))
    except UnicodeDecodeError as e:
        raise ConversionError(f"File encoding error: {e}", 0, str(filepath))


# ============================================================================
# STAGE 2: MATHJAX CONVERSION (Context-Aware)
# ============================================================================

def convert_mathjax(content: str, context: Optional[ProcessingContext] = None) -> str:
    """Convert MathJax delimiters with context-aware handling.
    
    - $ ... $ -> \\( ... \\) [inline math]
    - $$ ... $$ -> \\( ... \\) [inline context: surrounded by text]
    - $$ ... $$ -> \\[ ... \\] [display context: isolated on line]
    
    Blank lines in multiline display math are filtered out.
    """
    result = []
    lines = content.split('\n')
    i = 0

    while i < len(lines):
        line = lines[i]
        original_line = line

        # Handle display math ($$...$$) - can span multiple lines
        if '$$' in line:
            # CRITICAL: Validate balanced $$ in header lines
            if original_line.strip().startswith('#'):
                count = original_line.count('$$')
                if count % 2 != 0:
                    raise ConversionError(
                        f"Unbalanced math delimiters in header: found {count} '$$' token(s)\n"
                        f"Headers must have paired $$ delimiters (e.g., ## Some $$math$$ is ok)\n"
                        f"Unpaired $$ creates malformed LaTeX (e.g., ## Some $$ math is NOT ok)",
                        i + 1,
                        original_line
                    )
            
            # Check for inline $$ ... $$ on same line - context-aware conversion
            while '$$' in line:
                match = re.search(r'\$\$(.*?)\$\$', line, re.DOTALL)
                if match:
                    math_content = match.group(1)
                    
                    # Convert double backslashes to single backslashes for LaTeX
                    # In markdown: \\int → In LaTeX math: \int
                    math_content = math_content.replace('\\\\', '\\')
                    
                    # Determine if inline or display based on surrounding context
                    before_text = line[:match.start()].strip()
                    after_text = line[match.end():].strip()
                    
                    if before_text or after_text:
                        # Inline context: non-whitespace text before or after
                        replacement = f'\\({math_content}\\)'
                        if context:
                            context.log_conversion('math_inline_context')
                    else:
                        # Display context: isolated on line (only whitespace around it)
                        replacement = f'\\[{math_content}\\]'
                        if context:
                            context.log_conversion('math_display_context')
                    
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
                        
                        # Convert double backslashes to single backslashes for LaTeX
                        math_content = math_content.replace('\\\\', '\\')
                        
                        # Replace in original line
                        start_idx = original_line.index('$$')
                        line = original_line[:start_idx] + f'\\[{math_content}\\]' + end_line[end_idx + 2:]
                        if context:
                            context.log_conversion('math_display_multiline')
                    break

        # Handle inline math ($...$)
        # Must be careful not to match $$
        temp_line = line
        while '$' in temp_line:
            # Find first single $ (not $$)
            match = re.search(r'(?<!\$)\$(?!\$)(.*?)(?<!\$)\$(?!\$)', temp_line)
            if match:
                math_content = match.group(1)
                
                # Convert double backslashes to single backslashes for LaTeX
                math_content = math_content.replace('\\\\', '\\')
                
                replacement = f'\\({math_content}\\)'
                temp_line = temp_line[:match.start()] + replacement + temp_line[match.end():]
                if context:
                    context.log_conversion('math_inline_single')
            else:
                break

        line = temp_line
        result.append(line)
        i += 1

    return '\n'.join(result)


# ============================================================================
# STAGE 3: MARKDOWN → LATEX CONVERSION
# ============================================================================

def escape_latex_special_chars(text: str) -> str:
    r"""Escape special LaTeX characters that don't interfere with markdown processing.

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


def process_inline_formatting(text: str) -> str:
    """Process inline markdown formatting (bold, italic, code) in text.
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


def parse_markdown_table(lines: List[str], start_idx: int) -> tuple:
    """Parse a markdown table starting at start_idx.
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


def convert_table_to_latex(table_lines: List[str]) -> List[str]:
    """Convert markdown table to modern LaTeX table using booktabs and tabularx.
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


def convert_code_block(language: str, code_lines: List[str]) -> List[str]:
    """Convert a fenced code block to appropriate LaTeX based on language annotation.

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


def parse_blockquote(lines: List[str], start_idx: int) -> tuple:
    """Parse a markdown blockquote starting at start_idx.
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


def convert_markdown_to_latex(content: str, context: Optional[ProcessingContext] = None) -> str:
    """Convert markdown to LaTeX.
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
                blockquote_latex = convert_markdown_to_latex(blockquote_content, context)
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
                # CRITICAL: LaTeX doesn't support display math in titles!
                # Convert display math \[...\] to inline math \(...\) for headers
                text = re.sub(r'\\\[(.*?)\\\]', r'\\(\1\\)', text, flags=re.DOTALL)
                
                # Now preserve inline math (including converted display math)
                math_blocks_header = []
                def preserve_math_header(match):
                    placeholder = f'\x00HEADERMATH{len(math_blocks_header)}\x00'
                    math_blocks_header.append(match.group(0))
                    return placeholder
                
                # Preserve inline math \(...\)
                text = re.sub(r'\\\(.*?\\\)', preserve_math_header, text)

                # Apply bold and italic
                text = re.sub(r'\*\*(.+?)\*\*', r'\\textbf{\1}', text)
                text = re.sub(r'__(.+?)__', r'\\textbf{\1}', text)
                text = re.sub(r'(?<!\\)\*(.+?)\*', r'\\textit{\1}', text)
                text = re.sub(r'\b_(.+?)_\b', r'\\textit{\1}', text)

                # Restore all math
                for i_math, math_content in enumerate(math_blocks_header):
                    text = text.replace(f'\x00HEADERMATH{i_math}\x00', math_content)

                return text

            # Check if title has a colon for short title
            if ':' in title:
                # Split on first colon BEFORE processing formatting
                short_title = title.split(':', 1)[0].strip()

                # For short title: strip markdown markers but keep math (convert display to inline)
                # First convert display math to inline math (LaTeX requirement for titles)
                short_title_clean = re.sub(r'\\\[(.*?)\\\]', r'\\(\1\\)', short_title, flags=re.DOTALL)
                
                # Now preserve inline math (including converted display math)
                math_blocks_short = []
                def preserve_math_short(match):
                    placeholder = f'\x00SHORTMATH{len(math_blocks_short)}\x00'
                    math_blocks_short.append(match.group(0))
                    return placeholder
                
                # Preserve inline math \(...\)
                short_title_clean = re.sub(r'\\\(.*?\\\)', preserve_math_short, short_title_clean)

                # Remove all markdown formatting markers (they may be unpaired due to colon split)
                short_title_clean = short_title_clean.replace('**', '')  # Remove bold markers
                short_title_clean = short_title_clean.replace('__', '')  # Remove bold markers
                short_title_clean = short_title_clean.replace('*', '')   # Remove italic markers
                short_title_clean = short_title_clean.replace('_', '')   # Remove italic markers

                # Restore all math
                for i_math, math_content in enumerate(math_blocks_short):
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
            if context:
                context.log_conversion('chapter')
            continue
        elif line.startswith('## '):
            line = format_section('section', line[3:])
            # Skip further processing for headers
            result.append(line)
            i += 1
            if context:
                context.log_conversion('section')
            continue
        elif line.startswith('### '):
            line = format_section('subsection', line[4:])
            # Skip further processing for headers
            result.append(line)
            i += 1
            if context:
                context.log_conversion('subsection')
            continue
        elif line.startswith('#### '):
            line = format_section('subsubsection', line[5:])
            # Skip further processing for headers
            result.append(line)
            i += 1
            if context:
                context.log_conversion('subsubsection')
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


# ============================================================================
# STAGE 4: DOCUMENT ASSEMBLY
# ============================================================================

def assemble_document(
    latex_content: str,
    preamble_path: Path,
    postamble_path: Path
) -> str:
    """Stitch LaTeX content with preamble and postamble."""
    try:
        with open(preamble_path, 'r', encoding='utf-8') as f:
            preamble = f.read()
    except FileNotFoundError:
        raise ConversionError(f"Preamble file not found: {preamble_path}", 0, str(preamble_path))
    except UnicodeDecodeError as e:
        raise ConversionError(f"Preamble encoding error: {e}", 0, str(preamble_path))

    try:
        with open(postamble_path, 'r', encoding='utf-8') as f:
            postamble = f.read()
    except FileNotFoundError:
        raise ConversionError(f"Postamble file not found: {postamble_path}", 0, str(postamble_path))
    except UnicodeDecodeError as e:
        raise ConversionError(f"Postamble encoding error: {e}", 0, str(postamble_path))

    # Assemble complete document
    return preamble + '\n\n' + latex_content + '\n\n' + postamble


# ============================================================================
# STAGE 5: OUTPUT
# ============================================================================

def write_latex(content: str, output_path: Path) -> None:
    """Write final LaTeX file with UTF-8 encoding."""
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)
    except IOError as e:
        raise ConversionError(f"Failed to write output file: {e}", 0, str(output_path))


# ============================================================================
# MAIN ENTRY POINT
# ============================================================================

def main():
    """Main entry point for CLI usage."""
    parser = argparse.ArgumentParser(
        description='LabPublisher Unified Processor: Markdown+MathJax → LaTeX',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s input.md output.tex
  %(prog)s input.md output.tex --preamble custom_preamble.tex
  %(prog)s input.md output.tex --debug

Features:
  - Context-aware MathJax conversion (inline vs display)
  - Book-style chapter formatting
  - Professional tables with booktabs
  - Code blocks with special language support (ancientgreek, sidebar)
  - Recursive blockquote processing
  - Full Unicode support via LuaLaTeX
        """
    )
    
    parser.add_argument('input', type=Path, help='Input markdown file')
    parser.add_argument('output', type=Path, help='Output LaTeX file')
    parser.add_argument('--preamble', type=Path, default=Path('latex_preamble.tex'),
                        help='LaTeX preamble file (default: latex_preamble.tex)')
    parser.add_argument('--postamble', type=Path, default=Path('latex_postamble.tex'),
                        help='LaTeX postamble file (default: latex_postamble.tex)')
    parser.add_argument('--debug', action='store_true',
                        help='Enable debug output with conversion statistics')
    
    args = parser.parse_args()
    
    # Create config
    config = ProcessorConfig(
        preamble_path=args.preamble,
        postamble_path=args.postamble,
        debug_output=args.debug
    )
    
    # Create context
    context = ProcessingContext(
        input_file=args.input,
        output_file=args.output
    )
    
    try:
        # Stage 1: Read markdown
        if config.debug_output:
            print(f"[1/5] Reading {args.input}...")
        content = read_markdown(args.input)
        
        # Stage 2: Convert MathJax
        if config.debug_output:
            print("[2/5] Converting MathJax delimiters...")
        content = convert_mathjax(content, context)
        
        # Stage 3: Convert Markdown → LaTeX
        if config.debug_output:
            print("[3/5] Converting Markdown to LaTeX...")
        content = convert_markdown_to_latex(content, context)
        
        # Stage 4: Assemble document
        if config.debug_output:
            print("[4/5] Assembling document with preamble and postamble...")
        content = assemble_document(content, config.preamble_path, config.postamble_path)
        
        # Stage 5: Write output
        if config.debug_output:
            print(f"[5/5] Writing {args.output}...")
        write_latex(content, args.output)
        
        # Report success
        print(f"✅ Conversion complete: {args.output}")
        
        if config.debug_output:
            print("\nConversion Statistics:")
            for conversion_type, count in sorted(context.conversion_stats.items()):
                print(f"  {conversion_type}: {count}")
            
    except ConversionError as e:
        print(f"❌ Conversion failed: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"❌ Unexpected error: {e}", file=sys.stderr)
        if config.debug_output:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
