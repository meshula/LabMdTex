# LabPublisher

A two-phase pipeline for converting Markdown documents with MathJax notation to professionally typeset LaTeX/PDF documents.

## Features

- **Book-style formatting**: Top-level headers become chapters with elegant formatting
- **Table of contents**: Automatic chapter-level TOC at document start
- **Smart partitioning**: Automatically splits documents by top-level headers
- **MathJax conversion**: Converts `$...$` and `$$...$$` to LaTeX math delimiters
- **Audit workflow**: Review and approve all mathematical conversions before final output
- **Rich markdown support**: Tables, blockquotes, code blocks, lists, inline formatting
- **Professional tables**: Modern styling with booktabs, alternating row colors, auto-wrapping
- **Unicode support**: Full unicode support via LuaLaTeX (Greek, special characters)
- **PDF generation**: One-command compilation to PDF with two-pass TOC generation
- **Flexible workflow**: Customizable working directories and templates

## Installation

### Prerequisites

**Python 3.6+**
```bash
# Check your Python version
python3 --version
```

**GNU Make**
```bash
# macOS (pre-installed)
make --version

# Linux
sudo apt-get install make
```

**LaTeX Distribution with LuaLaTeX** (for PDF compilation)

LabPublisher requires LuaLaTeX for unicode support.

```bash
# macOS - BasicTeX (recommended, ~100MB)
brew install --cask basictex

# After installation, update PATH:
eval "$(/usr/libexec/path_helper)"

# Install required packages:
sudo tlmgr update --self
sudo tlmgr install luatex polyglossia fontspec booktabs tabularx mdframed xcolor titlesec

# macOS - Full MacTeX (alternative, ~4GB with GUI tools, includes all packages)
brew install --cask mactex

# Linux - TeX Live (includes LuaLaTeX)
sudo apt-get install texlive-latex-base texlive-latex-extra texlive-luatex

# Windows - TeX Live or MiKTeX (both include LuaLaTeX)
# Download from https://www.tug.org/texlive/ or https://miktex.org/
```

### Setup

1. **Clone or download LabPublisher**
   ```bash
   cd /path/to/your/project
   # LabPublisher directory should contain all scripts
   ```

2. **Verify Python requirements**
   ```bash
   # No pip packages needed - uses Python standard library only
   cat requirements.txt
   ```

3. **Make scripts executable** (if needed)
   ```bash
   cd LabPublisher
   chmod +x *.py
   ```

4. **Test installation**
   ```bash
   make help
   ```

## Quick Start

```bash
# Navigate to LabPublisher directory
cd LabPublisher

# Phase 1: Partition and convert MathJax
make phase1 INPUT=../yourfile.md

# Review audit blocks in work/pass2/*_pass2.md
# Mark approved conversions by adding "READY" to comments

# Phase 2: Convert to LaTeX
make phase2 INPUT=../yourfile.md

# Compile to PDF
make pdf INPUT=../yourfile.md

# Your PDF is at: work/yourfile.pdf
```

## Workflow

### Phase One: Partition and MathJax Conversion

**Step 1: Partition by headers**
- Splits input file at each top-level `#` header
- Each partition becomes a chapter in the final document
- Creates numbered sections in `work/pass1/`
- Preserves all markdown structure within each partition

**Step 2: Convert MathJax notation**
- Converts `$math$` → `\(math\)` (inline math)
- Converts `$$math$$` → `\[math\]` (display math)
- Adds audit comment blocks documenting each conversion
- Creates pass2 files in `work/pass2/`
- Preserves code blocks, tables, and other markdown elements

**Run Phase One:**
```bash
make phase1 INPUT=myfile.md
```

**Output structure:**
```
work/
├── pass1/
│   ├── myfile_part001.md
│   ├── myfile_part002.md
│   └── ...
└── pass2/
    ├── myfile_part001_pass2.md
    ├── myfile_part002_pass2.md
    ├── audit.md                     # ← Centralized audit log for LLM review
    └── ...
```

### Audit Review

**Centralized Audit Log (for LLMs):**

Phase One creates `work/pass2/audit.md` - a centralized log of all MathJax conversions:
- Each entry includes source file path and line number
- Shows original text and all conversions
- Formatted for easy LLM consumption
- An LLM can systematically review all conversions in one file

**Manual Review:**

You can also review audit blocks directly in `work/pass2/*_pass2.md` files:

```markdown
<!-- AUDIT: MathJax conversion
Original: The equation $E = mc^2$ is famous.
  $E = mc^2$ -> \(E = mc^2\)
-->
```

**To approve a conversion**, add `READY`:
```markdown
<!-- AUDIT: MathJax conversion READY
Original: The equation $E = mc^2$ is famous.
  $E = mc^2$ -> \(E = mc^2\)
-->
```

**Check audit status:**
```bash
make audit
```

### Phase Two: LaTeX Conversion and Compilation

**Step 3: Convert Markdown to LaTeX**
- Verifies all audit blocks are marked READY
- Removes audit comments
- Converts Markdown syntax to LaTeX:
  - `#` headers → `\chapter{}` commands (centered, elegant spacing)
  - Tables → professional `tabularx` with `booktabs`
  - Blockquotes → `\begin{quote}` (preserving internal structure)
  - Lists, code blocks, inline formatting
- Creates pass3 files in `work/pass3/`

**Step 4: Stitch and compile**
- Combines all pass3 files with preamble/postamble
- Adds table of contents (chapters only)
- Creates final LaTeX document using `book` document class
- Compiles to PDF with LuaLaTeX (two passes for TOC)

**Run Phase Two:**
```bash
make phase2 INPUT=myfile.md
```

**Compile to PDF:**
```bash
make pdf INPUT=myfile.md
```

**Skip audit check** (use with caution):
```bash
make phase2-nocheck INPUT=myfile.md
```

### Complete Workflow Example

```bash
# Full pipeline for a document
cd LabPublisher

# Phase 1
make phase1 INPUT=../book6/book-6-gradalis.md

# Review and approve all audit blocks
# Edit files in work/pass2/ to add "READY" markers

# Phase 2
make phase2 INPUT=../book6/book-6-gradalis.md

# Compile PDF
make pdf INPUT=../book6/book-6-gradalis.md

# Result: work/book-6-gradalis.pdf
```

## Customization

### Custom Working Directory

Use a different output directory:
```bash
make phase1 INPUT=myfile.md WORKDIR=custom_output
make phase2 INPUT=myfile.md WORKDIR=custom_output
make pdf INPUT=myfile.md WORKDIR=custom_output
```

### Custom LaTeX Templates

Edit the template files to customize your document:

**latex_preamble.tex** - Document setup:
- Document class: `book` (supports chapters)
- Unicode font support via `fontspec` and `polyglossia`
- Table packages: `booktabs`, `tabularx`, `xcolor`
- Chapter formatting via `titlesec` (centered, spaced)
- Page geometry and layout
- Theorem environments
- Table of contents configuration
- Custom commands

**latex_postamble.tex** - Document closing:
- End of document
- Bibliography (if needed)

Example customization:
```latex
% Add to latex_preamble.tex after existing packages

\usepackage{listings}  % For enhanced code blocks
\usepackage{tikz}      % For diagrams

% Custom theorem
\newtheorem{conjecture}[theorem]{Conjecture}

% Adjust chapter spacing
\titlespacing*{\chapter}{0pt}{50pt}{40pt}  % Less dramatic spacing

% Add custom font for specific language
\newfontfamily\hebrewfont{David CLM}
\setotherlanguage{hebrew}
```

### Using Python Scripts Directly

All scripts can be run independently:

```bash
# Partition
python3 phase1_partition.py input.md output_dir/

# Convert MathJax
python3 phase1_mathjax.py input_dir/ output_dir/

# Convert to LaTeX (with audit check)
python3 phase2_convert.py input_dir/ output_dir/

# Convert to LaTeX (skip audit check)
python3 phase2_convert.py input_dir/ output_dir/ --no-check

# Stitch LaTeX files
python3 latex_stitch.py input_dir/ output.tex [preamble.tex] [postamble.tex]
```

## Markdown to LaTeX Conversions

LabPublisher converts the following Markdown syntax:

### Headers (Book Structure)

| Markdown | LaTeX | Description |
|----------|-------|-------------|
| `# Header` | `\chapter{Header}` | Top-level chapter (centered, large spacing) |
| `## Header` | `\section{Header}` | Section within chapter |
| `### Header` | `\subsection{Header}` | Subsection |
| `#### Header` | `\subsubsection{Header}` | Subsubsection |

### Inline Formatting

| Markdown | LaTeX | Description |
|----------|-------|-------------|
| `**bold**` or `__bold__` | `\textbf{bold}` | Bold text |
| `*italic*` or `_italic_` | `\textit{italic}` | Italic text |
| `` `code` `` | `\texttt{code}` | Inline code (monospace) |
| `\(math\)` | `\(math\)` | Inline math (preserved) |
| `\[math\]` | `\[math\]` | Display math (preserved) |

### Block Elements

| Markdown | LaTeX | Description |
|----------|-------|-------------|
| `- item` or `* item` | `\begin{itemize}\item` | Bullet list |
| `1. item` | `\begin{enumerate}\item` | Numbered list |
| `` ```python `` | `\begin{verbatim}` | Code block with gray background |
| `` ```ancientgreek `` | `\begin{ancientgreek}` | Ancient Greek text block |
| `` ```sidebar `` | `\begin{sidebar}` | Styled box with nested markdown |
| `> quote` | `\begin{quote}` | Blockquote (preserves internal formatting) |
| `---` | `\noindent\rule` | Horizontal rule |
| Markdown table | `tabularx` with `booktabs` | Professional table with alternating colors |

### Special Features

- **Table of Contents**: Automatically generated at document start (chapters only)
- **Chapter formatting**: Each chapter starts on new page, centered title, elegant spacing
- **Unicode support**: Full support for Greek, special characters (e.g., α, β, νοῦς)
- **Nested blockquotes**: Blockquotes preserve internal headers, lists, and formatting
- **Smart tables**: Auto-wrapping columns, alternating row colors, professional rules
- **Language-annotated blocks**: Extensible fenced code block handling
  - `\`\`\`ancientgreek` - Renders text in ancient Greek font
  - `\`\`\`sidebar` - Styled box with blue border, processes markdown inside
  - `\`\`\`python`, `\`\`\`bash`, etc. - Verbatim code with gray background
  - Easily extensible for future block types

## Make Commands

```bash
# Display help
make help

# Phase 1: Partition and convert MathJax
make phase1 INPUT=file.md [WORKDIR=dir]

# Check audit blocks
make audit

# Phase 2: Convert to LaTeX
make phase2 INPUT=file.md [WORKDIR=dir]

# Phase 2 without audit check
make phase2-nocheck INPUT=file.md [WORKDIR=dir]

# Compile LaTeX to PDF
make pdf INPUT=file.md [WORKDIR=dir]

# Clean generated files
make clean
```

## File Structure

```
LabPublisher/
├── README.md                   # This file
├── requirements.txt            # Python dependencies (none needed)
├── Makefile                    # Build orchestration
├── phase1_partition.py         # Split by headers
├── phase1_mathjax.py          # Convert MathJax
├── phase2_convert.py          # Markdown to LaTeX
├── latex_stitch.py            # Combine LaTeX files
├── latex_preamble.tex         # LaTeX document header
└── latex_postamble.tex        # LaTeX document footer
```

## Troubleshooting

### "Phase 2 won't run"
- Check that audit blocks are marked READY: `make audit`
- Use `make phase2-nocheck` to bypass (not recommended)

### "PDF compilation fails"
- Check LaTeX log: `work/yourfile.log`
- Verify LaTeX packages are installed: `tlmgr list --only-installed`
- Test lualatex: `lualatex --version`
- Install missing packages: `sudo tlmgr install <package-name>`
- For unicode issues: Ensure fonts are available (check `latex_preamble.tex`)

### "MathJax not converted correctly"
- Review audit blocks in pass2 files
- Edit pass2 files directly if needed
- Re-run `make phase2` after fixes

### "Command not found: lualatex"
- Install LaTeX distribution (see Installation)
- Update PATH: `eval "$(/usr/libexec/path_helper)"`
- On macOS, lualatex is typically at `/Library/TeX/texbin/lualatex`
- The Makefile auto-detects lualatex location
- Restart terminal after installation

### "No such file or directory"
- Ensure INPUT path is correct (absolute or relative to LabPublisher/)
- Check that Phase 1 completed before running Phase 2
- Verify WORKDIR is consistent across phases

## Technical Details

### Audit Block Format

Audit blocks are HTML comments added during Phase 1:

```markdown
<!-- AUDIT: MathJax conversion
Original: [original line]
  [conversion 1]
  [conversion 2]
  ...
-->
```

To approve:
```markdown
<!-- AUDIT: MathJax conversion READY
...
-->
```

### LaTeX Compilation

The PDF compilation uses LuaLaTeX (for unicode support) with two passes (for table of contents):

```bash
# Pass 1: Generate TOC data (no PDF output)
lualatex -draftmode -interaction=nonstopmode yourfile.tex

# Pass 2: Create final PDF with TOC
lualatex -interaction=nonstopmode yourfile.tex
```

The `-draftmode` flag on pass 1 prevents PDF generation and only creates auxiliary files (.toc, .aux). This ensures only the final, complete PDF is produced. The Makefile handles this automatically with `make pdf`.

This generates:
- `yourfile.pdf` - Final PDF with table of contents
- `yourfile.log` - Compilation log
- `yourfile.aux` - Auxiliary file
- `yourfile.toc` - Table of contents data
- `yourfile.out` - Outline file (hyperref bookmarks)

### Working Directory Structure

```
work/
├── pass1/           # Partitioned markdown files (one per chapter)
├── pass2/           # MathJax converted + audit blocks
│   ├── *_pass2.md   # Individual pass2 files with inline audit blocks
│   └── audit.md     # Centralized audit log for LLM review
├── pass3/           # LaTeX files (one per chapter)
├── yourfile.tex     # Stitched final LaTeX (book document)
├── yourfile.pdf     # Compiled PDF with TOC
├── yourfile.log     # LaTeX compilation log
├── yourfile.aux     # Auxiliary file
├── yourfile.toc     # Table of contents data
├── yourfile.out     # PDF bookmarks/outline
└── .done markers    # Build tracking files
```

## Examples

### Example 1: Simple Document

Input `simple.md`:
```markdown
# Introduction

The equation $E = mc^2$ is Einstein's famous formula.

## Details

Consider the integral:
$$
\int_0^\infty e^{-x^2} dx = \frac{\sqrt{\pi}}{2}
$$
```

Run:
```bash
cd LabPublisher
make phase1 INPUT=simple.md
# Review and approve audit blocks
make phase2 INPUT=simple.md
make pdf INPUT=simple.md
```

Output: `work/simple.pdf`

### Example 2: Multi-Chapter Book

```bash
cd LabPublisher

# Process a book
make phase1 INPUT=../book6/book-6-gradalis.md WORKDIR=book6_build

# Review audit blocks
vim book6_build/pass2/*.md

# Convert and compile
make phase2 INPUT=../book6/book-6-gradalis.md WORKDIR=book6_build
make pdf INPUT=../book6/book-6-gradalis.md WORKDIR=book6_build

# Output: book6_build/book-6-gradalis.pdf
```

### Example 3: Advanced Markdown Features

Input with tables, blockquotes, and unicode:

```markdown
# Greek Philosophy

Plato's theory of forms (εἶδος) represents abstract perfection.

## Key Concepts

| Concept | Greek | Description |
|---------|-------|-------------|
| Form | εἶδος | Abstract perfect template |
| Matter | ὕλη | Physical manifestation |
| Nous | νοῦς | Rational mind |

> ### Important Note
>
> Plato's forms exist in a realm of perfect, eternal abstractions.
>
> * Forms are **unchanging** and **eternal**
> * Physical objects are imperfect copies
> * Knowledge requires *rational insight*

---

The philosopher's goal is to understand the forms through reason.
```

This converts to a PDF with:
- Chapter title centered with elegant spacing
- Professional table with alternating row colors
- Blockquote preserving the header, bold, italic, and list
- Horizontal rule
- Greek unicode characters displayed correctly

### Example 4: Language-Annotated Blocks

Input using special block types:

````markdown
# Ancient Philosophy

Here is Aristotle's famous statement in ancient Greek:

```ancientgreek
Τὸ ὂν λέγεται πολλαχῶς
```

Main content continues here.

```sidebar
### Historical Context

Aristotle wrote this in the *Metaphysics*, exploring the multiple
meanings of "being."

* Substance (οὐσία)
* Quality (ποιότης)
* Quantity (ποσότης)
```

Regular code example:

```python
def parse_greek(text):
    return text.split()
```
````

This produces:
- Ancient Greek text in proper font via polyglossia
- Sidebar in styled blue box with nested markdown formatting
- Python code in gray verbatim box

### Example 5: Custom Templates

```bash
# Copy and customize templates
cp latex_preamble.tex my_preamble.tex
vim my_preamble.tex  # Add custom packages, commands

# Use custom templates
python3 latex_stitch.py work/pass3 output.tex my_preamble.tex latex_postamble.tex
lualatex output.tex
lualatex output.tex  # Second pass for TOC
```

## Contributing

To extend LabPublisher:

1. **Add Markdown conversions**: Edit `phase2_convert.py` function `convert_markdown_to_latex()`
2. **Add new block types**: Edit `convert_code_block()` in `phase2_convert.py`:
   ```python
   elif language == 'mytype':
       result.append('\\begin{myenvironment}')
       # Process content as needed
       result.append('\\end{myenvironment}')
   ```
   Then define `\newenvironment{myenvironment}` in `latex_preamble.tex`
3. **Customize LaTeX output**: Modify `latex_preamble.tex` and `latex_postamble.tex`
4. **Add preprocessing**: Create new Phase 1 scripts following the pattern
5. **Add postprocessing**: Create Phase 3 scripts and integrate in Makefile

## License

This tool is provided as-is for academic and technical document preparation.

## Credits

Created for converting technical and mathematical documents from Markdown to LaTeX format, with emphasis on safe and auditable mathematical notation conversion.

---

**LabPublisher** - Transform your Markdown into publication-ready LaTeX documents.
