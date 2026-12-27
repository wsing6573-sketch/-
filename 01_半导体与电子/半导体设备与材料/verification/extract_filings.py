#!/usr/bin/env python3
"""Batch extract all official PDF filings in drafts/ into verification/extracted_filings/."""
import os
import json
from pathlib import Path
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
DRAFTS = ROOT / "drafts"
OUT_DIR = ROOT / "verification" / "extracted_filings"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main():
    pdfs = sorted(DRAFTS.glob("*.pdf"))
    manifest = []
    for pdf_path in pdfs:
        out_txt = OUT_DIR / (pdf_path.stem + ".txt")
        reader = PdfReader(str(pdf_path))
        num_pages = len(reader.pages)
        chunks = []
        total_chars = 0
        for i, page in enumerate(reader.pages, start=1):
            try:
                txt = page.extract_text() or ""
            except Exception as e:
                txt = f"[EXTRACTION_ERROR page={i}: {e}]"
            total_chars += len(txt)
            chunks.append(f"\n=== PAGE {i} ===\n{txt}")
        out_txt.write_text("".join(chunks), encoding="utf-8")
        manifest.append({
            "pdf": pdf_path.name,
            "txt": out_txt.name,
            "pages": num_pages,
            "chars": total_chars,
            "size_bytes": pdf_path.stat().st_size,
        })
        print(f"OK | {num_pages:3d}p | {total_chars:7d} chars | {pdf_path.name}")

    manifest_path = OUT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDone: {len(manifest)} PDFs extracted to {OUT_DIR}")


if __name__ == "__main__":
    main()
