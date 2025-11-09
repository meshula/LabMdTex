# Markdown to LaTeX Conversion Pipeline
# Usage: make INPUT=yourfile.md

# Configuration
INPUT ?= input.md
WORKDIR = work
BASENAME = $(shell basename $(INPUT) .md)
OUTPUT = $(BASENAME).tex
PDF = $(BASENAME).pdf

# Directories for pipeline stages
PASS1_DIR = $(WORKDIR)/pass1
PASS2_DIR = $(WORKDIR)/pass2
PASS3_DIR = $(WORKDIR)/pass3

# Python scripts
PARTITION = python3 phase1_partition.py
MATHJAX = python3 phase1_mathjax.py
CONVERT = python3 phase2_convert.py
STITCH = python3 latex_stitch.py

# LaTeX compiler (use lualatex for unicode support)
# Try to find lualatex in common locations
LATEX_BIN := $(shell command -v lualatex 2> /dev/null || echo /Library/TeX/texbin/lualatex)
LATEX = $(LATEX_BIN)
LATEX_FLAGS = -interaction=nonstopmode -output-directory=$(WORKDIR)

.PHONY: all phase1 phase2 audit clean pdf help

# Default target
all: help

# PHASE ONE targets
phase1: $(PASS2_DIR)/.done
	@echo "================================================"
	@echo "PHASE ONE COMPLETE"
	@echo "================================================"
	@echo "Files have been partitioned and MathJax converted."
	@echo "Audit blocks added to pass2 files in: $(PASS2_DIR)"
	@echo ""
	@echo "Next steps:"
	@echo "  1. Review audit blocks in $(PASS2_DIR)/*_pass2.md"
	@echo "  2. Mark ready blocks by adding READY to comments"
	@echo "  3. Run 'make phase2' to continue"
	@echo "================================================"

# Step 1: Partition input file
$(PASS1_DIR)/.done: $(INPUT)
	@echo "Step 1: Partitioning $(INPUT)..."
	@mkdir -p $(PASS1_DIR)
	$(PARTITION) $(INPUT) $(PASS1_DIR)
	@touch $@

# Step 2: Convert MathJax notation
$(PASS2_DIR)/.done: $(PASS1_DIR)/.done
	@echo "Step 2: Converting MathJax..."
	@mkdir -p $(PASS2_DIR)
	$(MATHJAX) $(PASS1_DIR) $(PASS2_DIR)
	@touch $@

# PHASE TWO targets
phase2: $(WORKDIR)/$(OUTPUT)
	@echo "================================================"
	@echo "PHASE TWO COMPLETE"
	@echo "================================================"
	@echo "LaTeX document created: $(WORKDIR)/$(OUTPUT)"
	@echo ""
	@echo "Next steps:"
	@echo "  - Review the LaTeX source: $(WORKDIR)/$(OUTPUT)"
	@echo "  - Compile to PDF: make pdf"
	@echo "================================================"

# Step 3: Convert to LaTeX (requires audit approval)
$(PASS3_DIR)/.done: $(PASS2_DIR)/.done
	@echo "Step 3: Converting Markdown to LaTeX..."
	@mkdir -p $(PASS3_DIR)
	$(CONVERT) $(PASS2_DIR) $(PASS3_DIR)
	@touch $@

# Step 4: Stitch LaTeX files together
$(WORKDIR)/$(OUTPUT): $(PASS3_DIR)/.done
	@echo "Step 4: Stitching LaTeX files..."
	$(STITCH) $(PASS3_DIR) $(WORKDIR)/$(OUTPUT)

# Compile LaTeX to PDF (two passes for table of contents)
pdf: $(WORKDIR)/$(OUTPUT)
	@echo "Compiling LaTeX (pass 1: generating TOC data, no PDF output)..."
	cd $(WORKDIR) && $(LATEX) -draftmode -interaction=nonstopmode $(OUTPUT) > /dev/null 2>&1 || true
	@echo "Compiling LaTeX to PDF (pass 2: final PDF with TOC)..."
	cd $(WORKDIR) && $(LATEX) -interaction=nonstopmode $(OUTPUT)
	@if [ -f $(WORKDIR)/$(PDF) ]; then \
		echo "PDF created: $(WORKDIR)/$(PDF)"; \
	else \
		echo "PDF compilation failed. Check $(WORKDIR)/$(BASENAME).log"; \
	fi

# Quick audit check (non-blocking)
audit:
	@echo "Checking audit blocks in $(PASS2_DIR)..."
	@if [ -d $(PASS2_DIR) ]; then \
		grep -r "AUDIT:" $(PASS2_DIR) || echo "No audit blocks found"; \
	else \
		echo "No pass2 directory found. Run 'make phase1' first."; \
	fi

# Skip audit check for Phase 2 (use with caution)
phase2-nocheck: $(PASS2_DIR)/.done
	@echo "Step 3: Converting Markdown to LaTeX (skipping audit check)..."
	@mkdir -p $(PASS3_DIR)
	$(CONVERT) $(PASS2_DIR) $(PASS3_DIR) --no-check
	@echo "Step 4: Stitching LaTeX files..."
	$(STITCH) $(PASS3_DIR) $(WORKDIR)/$(OUTPUT)
	@echo "LaTeX document created: $(WORKDIR)/$(OUTPUT)"

# Clean up generated files
clean:
	@echo "Cleaning up work directory..."
	rm -rf $(WORKDIR)
	@echo "Clean complete."

# Help target
help:
	@echo "Markdown to LaTeX Conversion Pipeline"
	@echo "======================================"
	@echo ""
	@echo "Usage:"
	@echo "  make phase1 INPUT=yourfile.md    Run Phase 1 (partition & convert MathJax)"
	@echo "  make audit                       Check audit blocks"
	@echo "  make phase2                      Run Phase 2 (convert to LaTeX)"
	@echo "  make pdf                         Compile LaTeX to PDF"
	@echo "  make clean                       Remove all generated files"
	@echo ""
	@echo "Complete workflow:"
	@echo "  1. make phase1 INPUT=yourfile.md"
	@echo "  2. Review and mark audit blocks as READY"
	@echo "  3. make phase2"
	@echo "  4. make pdf"
	@echo ""
	@echo "Options:"
	@echo "  INPUT=file.md                    Specify input markdown file"
	@echo "  make phase2-nocheck              Skip audit block checking (use with caution)"
	@echo ""
