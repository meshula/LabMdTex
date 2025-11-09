#!/usr/bin/env python3
"""
LabPublisher Continuous Helper (labpub)

Monitors markdown files in the current directory for changes and automatically
processes them through the LabPublisher pipeline.

Usage: labpub.py <working_folder>
"""

import sys
import os
import time
import subprocess
from pathlib import Path
from datetime import datetime
import signal

# File watching
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
except ImportError:
    print("Error: watchdog library not found")
    print("Install with: pip install watchdog")
    sys.exit(1)

# Locate the LabPublisher scripts directory (where this script lives)
SCRIPT_DIR = Path(__file__).parent.resolve()


class MarkdownFileHandler(FileSystemEventHandler):
    """Handles file modification events for markdown files."""

    def __init__(self, working_folder):
        self.working_folder = Path(working_folder).resolve()
        self.processing = False
        self.build_counter = 0
        self.last_processed = {}  # Track last processing time per file

    def on_modified(self, event):
        """Called when a file is modified."""
        if event.is_directory:
            return

        filepath = Path(event.src_path)

        # Only process markdown files
        if filepath.suffix != '.md':
            return

        # Skip files in the working folder itself
        if self.working_folder in filepath.parents or filepath.parent == self.working_folder:
            return

        # Debounce: skip if we processed this file in the last 2 seconds
        now = time.time()
        last_time = self.last_processed.get(str(filepath), 0)
        if now - last_time < 2:
            return

        self.last_processed[str(filepath)] = now

        # Don't start new processing if already processing
        if self.processing:
            print(f"⏸  Skipping {filepath.name} (already processing)")
            return

        print(f"\n📝 Detected change: {filepath.name}")
        self.process_file(filepath)

    def process_file(self, filepath):
        """Process a markdown file through the pipeline."""
        self.processing = True
        self.build_counter += 1

        try:
            # Create numbered build folder
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            build_folder = self.working_folder / f"build_{self.build_counter:04d}_{timestamp}"
            build_folder.mkdir(parents=True, exist_ok=True)

            print(f"🔨 Build #{self.build_counter} starting...")
            print(f"📁 Output: {build_folder}")

            # Create subdirectories for pipeline stages
            pass1_dir = build_folder / "pass1"
            pass2_dir = build_folder / "pass2"
            pass3_dir = build_folder / "pass3"

            # Phase 1: Partition
            print("  [1/4] Partitioning by headers...")
            result = subprocess.run(
                ['python3', str(SCRIPT_DIR / 'phase1_partition.py'), str(filepath), str(pass1_dir)],
                capture_output=True,
                text=True
            )
            if result.returncode != 0:
                print(f"❌ Partition failed:\n{result.stderr}")
                self.send_notification("Build Failed", f"Partition error in {filepath.name}")
                return

            # Phase 1: Convert MathJax
            print("  [2/4] Converting MathJax...")
            result = subprocess.run(
                ['python3', str(SCRIPT_DIR / 'phase1_mathjax.py'), str(pass1_dir), str(pass2_dir)],
                capture_output=True,
                text=True
            )
            if result.returncode != 0:
                print(f"❌ MathJax conversion failed:\n{result.stderr}")
                self.send_notification("Build Failed", f"MathJax error in {filepath.name}")
                return

            # Phase 2: Convert to LaTeX (skip audit check for continuous build)
            print("  [3/4] Converting to LaTeX...")
            result = subprocess.run(
                ['python3', str(SCRIPT_DIR / 'phase2_convert.py'), str(pass2_dir), str(pass3_dir), '--no-check'],
                capture_output=True,
                text=True
            )
            if result.returncode != 0:
                print(f"❌ LaTeX conversion failed:\n{result.stderr}")
                self.send_notification("Build Failed", f"LaTeX error in {filepath.name}")
                return

            # Stitch LaTeX files
            output_tex = build_folder / f"{filepath.stem}.tex"
            print("  [4/4] Stitching LaTeX...")
            result = subprocess.run(
                ['python3', str(SCRIPT_DIR / 'latex_stitch.py'),
                 str(pass3_dir), str(output_tex),
                 str(SCRIPT_DIR / 'latex_preamble.tex'),
                 str(SCRIPT_DIR / 'latex_postamble.tex')],
                capture_output=True,
                text=True
            )
            if result.returncode != 0:
                print(f"❌ Stitching failed:\n{result.stderr}")
                self.send_notification("Build Failed", f"Stitch error in {filepath.name}")
                return

            # Compile to PDF
            print("  [5/5] Compiling PDF (2 passes)...")
            pdf_file = build_folder / f"{filepath.stem}.pdf"

            # Use lualatex from common location
            lualatex = self._find_lualatex()

            # Pass 1 (draft mode)
            subprocess.run(
                [lualatex, '-draftmode', '-interaction=nonstopmode',
                 f'-output-directory={build_folder}', str(output_tex)],
                capture_output=True,
                cwd=build_folder
            )

            # Pass 2 (final)
            result = subprocess.run(
                [lualatex, '-interaction=nonstopmode',
                 f'-output-directory={build_folder}', str(output_tex)],
                capture_output=True,
                cwd=build_folder
            )

            if pdf_file.exists() and pdf_file.stat().st_size > 0:
                print(f"✅ Build #{self.build_counter} complete!")
                print(f"📄 PDF: {pdf_file}")
                self.send_notification(
                    f"Build #{self.build_counter} Complete",
                    f"{filepath.name} → {pdf_file.name}",
                    str(build_folder)
                )
            else:
                print(f"⚠️  PDF compilation had issues (check {build_folder})")
                log_file = build_folder / f"{filepath.stem}.log"
                if log_file.exists():
                    print(f"📋 LaTeX log: {log_file}")
                self.send_notification("Build Warning", f"PDF may have issues: {filepath.name}")

        except Exception as e:
            print(f"❌ Error during processing: {e}")
            self.send_notification("Build Error", str(e))

        finally:
            self.processing = False

    def _find_lualatex(self):
        """Find lualatex executable."""
        # Try common locations
        candidates = [
            'lualatex',  # In PATH
            '/Library/TeX/texbin/lualatex',  # macOS BasicTeX/MacTeX
            '/usr/local/texlive/2025/bin/x86_64-linux/lualatex',  # Linux
        ]

        for candidate in candidates:
            try:
                result = subprocess.run(
                    [candidate, '--version'],
                    capture_output=True,
                    timeout=2
                )
                if result.returncode == 0:
                    return candidate
            except (FileNotFoundError, subprocess.TimeoutExpired):
                continue

        # Fallback
        return 'lualatex'

    def send_notification(self, title, message, folder_path=None):
        """Send system notification (macOS only for now)."""
        try:
            if sys.platform == 'darwin':  # macOS
                # Use AppleScript for notification with click action
                if folder_path:
                    script = f'''
                    display notification "{message}" with title "{title}"
                    '''
                    subprocess.run(['osascript', '-e', script], check=False)

                    # Also log that clicking would open the folder
                    print(f"💡 To view results: open {folder_path}")
                else:
                    script = f'''
                    display notification "{message}" with title "{title}"
                    '''
                    subprocess.run(['osascript', '-e', script], check=False)
        except Exception:
            pass  # Silently fail on notification errors


def main():
    if len(sys.argv) != 2:
        print("Usage: labpub.py <working_folder>")
        print()
        print("Example:")
        print("  python3 labpub.py ./builds")
        print()
        print("The tool will watch the current directory for .md file changes")
        print("and automatically process them through the LabPublisher pipeline.")
        print()
        print("Press Ctrl-C to stop.")
        sys.exit(1)

    working_folder = sys.argv[1]

    # Create working folder if it doesn't exist
    Path(working_folder).mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("LabPublisher Continuous Helper")
    print("=" * 60)
    print(f"🔧 LabPublisher scripts: {SCRIPT_DIR}")
    print(f"📁 Working folder: {Path(working_folder).resolve()}")
    print(f"👀 Watching: {Path.cwd()}")
    print("📝 File types: *.md")
    print()
    print("Press Ctrl-C to stop")
    print("=" * 60)
    print()

    # Set up file watcher
    event_handler = MarkdownFileHandler(working_folder)
    observer = Observer()
    observer.schedule(event_handler, path='.', recursive=False)
    observer.start()

    # Set up graceful shutdown on Ctrl-C
    def signal_handler(sig, frame):
        print("\n")
        print("=" * 60)
        print("🛑 Stopping labpub...")
        observer.stop()
        observer.join()
        print(f"✅ Processed {event_handler.build_counter} builds")
        print("=" * 60)
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)

    try:
        # Keep running
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        signal_handler(None, None)


if __name__ == "__main__":
    main()
