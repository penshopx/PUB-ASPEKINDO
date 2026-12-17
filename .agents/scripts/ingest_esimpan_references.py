"""Append the reviewed, members-only e-SIMPAN references to the shared corpus."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess

import pymupdf as fitz

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "deliverables/pakar-cerdas-esimpan-source-manifest-draft.csv"
CORPUS = ROOT / "artifacts/api-server/src/data/lpjk-knowledge.json"
CATALOG = ROOT / "artifacts/pub-aspekindo/src/data/lpjk-knowledge-catalog.json"
ACCESS = ROOT / "artifacts/api-server/src/data/lpjk-knowledge-access.json"

SOURCE_IDS = {
    "ES-01": "KB48",
    "ES-02": "KB49",
    "ES-03": "KB50",
    "ES-04": "KB51",
    "ES-05": "KB52",
    "ES-06": "KB53",
    "ES-07": "KB54",
    "ES-08": "KB55",
    "ES-09": "KB56",
    "ES-10": "KB57",
    "ES-12": "KB58",
    "ES-13": "KB59",
    "ES-14": "KB60",
    "ES-15": "KB61",
    "ES-16": "KB62",
    "ES-18": "KB63",
    "TERAS-23": "KB64",
    "TERAS-18": "KB65",
    "TERAS-14": "KB66",
}
KINDS = {
    "ES-01": "panduan",
    "ES-02": "panduan",
    "ES-03": "paparan",
    "ES-04": "paparan",
    "ES-05": "paparan",
    "ES-06": "paparan",
    "ES-07": "paparan",
    "ES-08": "panduan",
    "ES-09": "panduan",
    "ES-10": "panduan",
    "ES-12": "panduan",
    "ES-13": "panduan",
    "ES-14": "panduan",
    "ES-15": "panduan",
    "ES-16": "panduan",
    "ES-18": "panduan",
    "TERAS-23": "webinar",
    "TERAS-18": "webinar",
    "TERAS-14": "webinar",
}
VISUAL_SUMMARIES = {
    "TERAS-18": {
        20: (
            "Ringkasan visual—bukan kutipan verbatim: untuk mencatat pengalaman "
            "subkontraktor, buka bagian Pengalaman Subkontrak dan pilih Pengalaman "
            "SIKI. Lengkapi data paket/kontrak, tahun anggaran, tanggal mulai dan "
            "selesai, serta nilai kontrak, lalu gunakan tombol Import. Contoh "
            "identitas dan rincian kontrak pada slide tidak disalin."
        ),
    },
}
EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
PHONE = re.compile(r"(?<!\d)(?:\+?62|0)(?:[\s().-]*\d){8,13}(?!\d)")
LONG_ID = re.compile(r"(?<!\d)\d{16}(?!\d)")


def privacy_flags(text: str) -> list[str]:
    flags = []
    if EMAIL.search(text):
        flags.append("email_pattern")
    if PHONE.search(text):
        flags.append("phone_pattern")
    if LONG_ID.search(text):
        flags.append("16_digit_pattern")
    return flags


def extract_page(source_path: Path, page_number: int) -> dict:
    with fitz.open(source_path) as pdf:
        page = pdf[page_number - 1]
        native = re.sub(r"[ \t]+", " ", page.get_text("text")).strip()
        ocr = ""
        method = "text_layer"
        if len(native) < 80 and page.get_images(full=True):
            pix = page.get_pixmap(matrix=fitz.Matrix(1.0, 1.0), alpha=False)
            try:
                result = subprocess.run(
                    ["tesseract", "stdin", "stdout", "-l", "ind+eng", "--psm", "6"],
                    input=pix.tobytes("png"),
                    capture_output=True,
                    check=False,
                    timeout=60,
                    env={**os.environ, "OMP_THREAD_LIMIT": "1"},
                )
                if result.returncode == 0:
                    ocr = re.sub(r"[ \t]+", " ", result.stdout.decode("utf-8", "replace")).strip()
            except subprocess.TimeoutExpired:
                pass
            method = (
                "local_ocr_and_text_layer" if ocr
                else "text_layer_partial" if native
                else "local_ocr_unreadable"
            )
        text = ocr
        if native and native not in ocr:
            text = f"{ocr}\n\n[Lapisan teks bawaan]\n{native}" if ocr else native
        flags = privacy_flags(text)
        if flags:
            return {
                "page": page_number,
                "text": "",
                "method": "excluded_privacy_pattern",
                "excludedPatterns": flags,
            }
        return {"page": page_number, "text": text, "method": method}


def write_json(path: Path, content: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def main() -> None:
    if shutil.which("tesseract") is None:
        raise RuntimeError("Tesseract lokal tidak tersedia; hentikan impor agar halaman pindai tidak hilang diam-diam.")
    with MANIFEST.open(newline="", encoding="utf-8") as stream:
        rows = {row["draft_ref"]: row for row in csv.DictReader(stream)}
    if set(SOURCE_IDS) - rows.keys():
        raise ValueError("Manifest tidak memuat semua referensi e-SIMPAN yang diharapkan.")

    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    access = json.loads(ACCESS.read_text(encoding="utf-8"))
    new_ids = set(SOURCE_IDS.values())
    existing = [doc for doc in corpus["documents"] if doc["id"] not in new_ids]
    existing_hashes = {doc["sha256"]: doc["id"] for doc in existing}
    new_documents = []
    new_metadata = []

    for draft_ref, knowledge_id in SOURCE_IDS.items():
        row = rows[draft_ref]
        if row["visibility"] != "members_only":
            raise ValueError(f"{draft_ref} harus tetap khusus anggota.")
        source_path = ROOT / row["source_file"]
        if not source_path.is_file():
            raise FileNotFoundError(f"{draft_ref} belum tersedia: unggah ulang sebelum indeks.")
        digest = hashlib.sha256(source_path.read_bytes()).hexdigest()
        if digest in existing_hashes:
            raise ValueError(f"{draft_ref} identik dengan sumber lama {existing_hashes[digest]}.")

        with fitz.open(source_path) as pdf:
            page_count = len(pdf)
        with ThreadPoolExecutor(max_workers=4) as pool:
            pages = list(pool.map(lambda n: extract_page(source_path, n), range(1, page_count + 1)))

        visual_summaries = VISUAL_SUMMARIES.get(draft_ref, {})
        for page in pages:
            summary = visual_summaries.get(page["page"])
            if summary:
                page["text"] = summary
                page["method"] = "manual_visual_summary"
                page.pop("excludedPatterns", None)

        excluded = [
            page["page"] for page in pages
            if page["method"] == "excluded_privacy_pattern"
        ]
        unreadable = [
            page["page"] for page in pages
            if page["method"] == "local_ocr_unreadable" and not page["text"]
        ]
        empty_pages = [page["page"] for page in pages if not page["text"]]
        note_parts = [row["review_note"].strip()]
        if excluded:
            note_parts.append(
                "Halaman "
                + ", ".join(map(str, excluded))
                + " tidak diindeks karena pola email, telepon, atau 16 digit; "
                  "isi halaman perlu ditinjau pada PDF asli."
            )
        if unreadable:
            note_parts.append(
                "OCR lokal belum menghasilkan teks yang dapat dipakai pada halaman "
                + ", ".join(map(str, unreadable))
                + "; cakupan sumber tidak lengkap."
            )
        topics = [topic.strip() for topic in row["subtopics"].split(";") if topic.strip()]
        metadata = {
            "id": knowledge_id,
            "originalRef": draft_ref,
            "title": row["working_title"],
            "kind": KINDS[draft_ref],
            "theme": row["theme"],
            "topics": topics,
            "system": row["initial_specialist"],
            "audience": row["audience"],
            "sourceType": row["source_type"],
            "issuer": row["source_issuer"],
            "documentVersion": row["document_version"],
            "eventDate": row["event_or_publication_date"],
            "visibility": row["visibility"],
            "reviewStatus": row["processing_status"],
            "fileName": source_path.name,
            "sha256": digest,
            "pageCount": page_count,
            "textPageCount": sum(bool(page["text"]) for page in pages),
            "pagesNeedingReview": empty_pages,
            "pagesExcludedForPrivacy": excluded,
            "visualSummaryPages": sorted(visual_summaries),
            "format": "pdf",
            "lineCount": 0,
            "entryCount": 0,
            "note": " ".join(note_parts),
        }
        new_documents.append({**metadata, "pages": pages, "lines": []})
        new_metadata.append(metadata)
        existing_hashes[digest] = knowledge_id
        print(json.dumps({
            "id": knowledge_id,
            "pages": page_count,
            "textPages": metadata["textPageCount"],
            "privacyExcludedPages": excluded,
            "unreadablePages": unreadable,
        }, ensure_ascii=False), flush=True)

    updated_documents = existing + new_documents
    ids = [doc["id"] for doc in updated_documents]
    if len(ids) != len(set(ids)):
        raise ValueError("ID dokumen tidak unik setelah penambahan.")
    for doc in new_documents:
        if any(privacy_flags(page["text"]) for page in doc["pages"]):
            raise ValueError(f"Pola kontak/identitas masih tertinggal pada {doc['id']}.")

    updated_corpus = {**corpus, "documents": updated_documents}
    old_catalog = [doc for doc in catalog["documents"] if doc["id"] not in new_ids]
    updated_catalog = {**catalog, "documents": old_catalog + new_metadata}
    updated_access = {**access, **{doc_id: "members_only" for doc_id in new_ids}}
    if set(updated_access) != set(ids):
        raise ValueError("Aturan akses harus tepat sama dengan daftar dokumen.")

    write_json(CORPUS, updated_corpus)
    write_json(CATALOG, updated_catalog)
    write_json(ACCESS, updated_access)
    print(json.dumps({
        "totalDocuments": len(updated_documents),
        "newSources": len(new_documents),
        "access": "members_only",
        "indexedPrivacyPatterns": 0,
    }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
