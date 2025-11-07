#!/usr/bin/env python3
"""
Stitch LaTeX pass3 files together with preamble and postamble
"""

import sys
import os
from pathlib import Path


def stitch_latex(input_dir, output_file, preamble_file='latex_preamble.tex', postamble_file='latex_postamble.tex'):
    """
    Combine all pass3 .tex files with preamble and postamble into one LaTeX document.
    """
    input_path = Path(input_dir)
    tex_files = sorted(input_path.glob('*_pass3.tex'))

    if not tex_files:
        print(f"No pass3 .tex files found in {input_dir}")
        return False

    # Read preamble
    if os.path.exists(preamble_file):
        with open(preamble_file, 'r', encoding='utf-8') as f:
            preamble = f.read()
    else:
        preamble = "\\documentclass{article}\n\\begin{document}\n"
        print(f"Warning: {preamble_file} not found, using minimal preamble")

    # Read postamble
    if os.path.exists(postamble_file):
        with open(postamble_file, 'r', encoding='utf-8') as f:
            postamble = f.read()
    else:
        postamble = "\\end{document}\n"
        print(f"Warning: {postamble_file} not found, using minimal postamble")

    # Combine all parts
    with open(output_file, 'w', encoding='utf-8') as out:
        # Write preamble
        out.write(preamble)
        out.write('\n\n')

        # Write each pass3 file
        for tex_file in tex_files:
            out.write(f'% From: {tex_file.name}\n')
            with open(tex_file, 'r', encoding='utf-8') as f:
                content = f.read()
                out.write(content)
            out.write('\n\n')
            print(f"Included: {tex_file.name}")

        # Write postamble
        out.write(postamble)

    print(f"\nStitched LaTeX document: {output_file}")
    return True


def main():
    if len(sys.argv) < 3:
        print("Usage: latex_stitch.py <input_dir> <output.tex> [preamble.tex] [postamble.tex]")
        sys.exit(1)

    input_dir = sys.argv[1]
    output_file = sys.argv[2]
    preamble = sys.argv[3] if len(sys.argv) > 3 else 'latex_preamble.tex'
    postamble = sys.argv[4] if len(sys.argv) > 4 else 'latex_postamble.tex'

    if not os.path.exists(input_dir):
        print(f"Error: Input directory '{input_dir}' not found")
        sys.exit(1)

    success = stitch_latex(input_dir, output_file, preamble, postamble)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
