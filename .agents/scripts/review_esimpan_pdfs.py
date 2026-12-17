"""Offline OCR coverage and metadata review for the e-SIMPAN source manifest."""
from __future__ import annotations

import csv
import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "deliverables/pakar-cerdas-esimpan-source-manifest-draft.csv"
OUT = Path(tempfile.mkdtemp(prefix="esimpan-pdf-review-"))
parser = argparse.ArgumentParser()
parser.add_argument("--no-ocr", action="store_true", help="inspect text coverage only")
parser.add_argument("--max-ocr-pages-per-file", type=int, default=3)
parser.add_argument("--scale", type=float, default=1.0)
parser.add_argument("--refs", help="comma-separated draft references to review")
args = parser.parse_args()
selected_refs = set(args.refs.split(",")) if args.refs else None

EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
PHONE = re.compile(r"(?<!\d)(?:\+?62|0)(?:[\s().-]*\d){8,13}(?!\d)")
LONG_ID = re.compile(r"(?<!\d)\d{16}(?!\d)")

with MANIFEST.open(newline="", encoding="utf-8") as stream:
    rows = list(csv.DictReader(stream))

seen_hashes: dict[str, str] = {}
reports = []
for row in rows:
    if selected_refs and row["draft_ref"] not in selected_refs:
        continue
    path = ROOT / row["source_file"]
    if not path.is_file():
        reports.append({"draftRef": row["draft_ref"], "missing": True, "file": row["source_file"]})
        print(f"{row['draft_ref']}: source file missing; review blocked")
        continue
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest in seen_hashes:
        reports.append({
            "draftRef": row["draft_ref"],
            "duplicateOf": seen_hashes[digest],
            "sha256": digest,
        })
        continue
    seen_hashes[digest] = row["draft_ref"]

    with pymupdf.open(path) as pdf:
        page_reports = []
        extracted_pages = low_text_pages = ocr_pages = 0
        rendered_pages = 0
        flagged_pages = []
        for page_index, page in enumerate(pdf):
            text = re.sub(r"\s+", " ", page.get_text("text")).strip()
            image_count = len(page.get_images(full=True))
            if text:
                extracted_pages += 1
            ocr_text = ""
            rendered_path = None
            if len(text) < 80 and image_count:
                low_text_pages += 1
                if not args.no_ocr and rendered_pages < args.max_ocr_pages_per_file:
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(args.scale, args.scale), alpha=False)
                    png = pix.tobytes("png")
                    result = subprocess.run(
                        ["tesseract", "stdin", "stdout", "-l", "ind+eng", "--psm", "6"],
                        input=png,
                        capture_output=True,
                        check=False,
                    )
                    if result.returncode == 0:
                        ocr_text = re.sub(r"\s+", " ", result.stdout.decode("utf-8", "replace")).strip()
                    ocr_pages += bool(ocr_text)
                    rendered_path = OUT / f"{row['draft_ref']}-p{page_index + 1:03}.png"
                    rendered_path.write_bytes(png)
                    rendered_pages += 1
            flags = []
            if EMAIL.search(text) or EMAIL.search(ocr_text):
                flags.append("email_pattern")
            if PHONE.search(text) or PHONE.search(ocr_text):
                flags.append("phone_pattern")
            if LONG_ID.search(text) or LONG_ID.search(ocr_text):
                flags.append("16_digit_pattern")
            if flags:
                flagged_pages.append(page_index + 1)
            page_reports.append({
                "page": page_index + 1,
                "textChars": len(text),
                "imageCount": image_count,
                "ocrChars": len(ocr_text),
                "piiPatternFlags": flags,
                "renderedPath": str(rendered_path) if rendered_path else None,
            })
        reports.append({
            "draftRef": row["draft_ref"],
            "file": row["source_file"],
            "sha256": digest,
            "pageCount": len(pdf),
            "pdfCreationDate": pdf.metadata.get("creationDate"),
            "pdfModDate": pdf.metadata.get("modDate"),
            "extractedTextPages": extracted_pages,
            "lowTextImagePages": low_text_pages,
            "ocrSuccessfulPages": ocr_pages,
            "piiPatternPages": flagged_pages,
            "pages": page_reports,
        })

report_path = OUT / "review-summary.json"
report_path.write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
for item in reports:
    if item.get("missing"):
        continue
    if "duplicateOf" in item:
        print(f"{item['draftRef']}: identical to {item['duplicateOf']} (SHA-256 verified)")
        continue
    flagged = ",".join(map(str, item["piiPatternPages"])) or "none detected"
    print(
        f"{item['draftRef']}: pages={item['pageCount']}, "
        f"text_pages={item['extractedTextPages']}, "
        f"low_text_image_pages={item['lowTextImagePages']}, "
        f"ocr_success={item['ocrSuccessfulPages']}, "
        f"pattern_flags={flagged}"
    )
print(f"Private review outputs: {OUT}")
print(f"Structured summary: {report_path}")
