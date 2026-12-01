#!/usr/bin/env python3
"""Index case materials into a paragraph table with stable source/paragraph IDs."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
OCR_MODE = "auto"
OCR_LANG = "auto"
TESSDATA_DIR = None


LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl"}
BIB_RE = re.compile(r"^\[\d+\]\s")
REF_HEAD_RE = re.compile(r"^(references|bibliography)\.?$", re.I)


def norm(text: str) -> str:
    for ligature, replacement in LIGATURES.items():
        text = text.replace(ligature, replacement)
    text = re.sub(r"\s+", " ", text or "").strip()
    # join words split by a line-break hyphen: "trans- former" -> "transformer"
    text = re.sub(r"(\w)-\s+(\w)", r"\1\2", text)
    # tesseract inserts spaces between CJK glyphs; collapse them for matching
    return re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", text)


def is_bibliography(text: str) -> bool:
    return bool(BIB_RE.match(text)) or bool(REF_HEAD_RE.match(text))


def load_json(path: Path):
    with path.open(encoding="utf-8", errors="replace") as fh:
        return json.load(fh)


def collect_sources(input_dir: Path) -> dict:
    sources = {}
    manifest = input_dir / "corpus-manifest.json"
    if manifest.exists():
        data = load_json(manifest)
        entries = data if isinstance(data, list) else (
            data.get("materials") or data.get("sources") or data.get("papers") or [])
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            sid = entry.get("source_id") or entry.get("id") or entry.get("doi")
            if sid:
                sources[str(sid)] = {
                    "source_id": str(sid),
                    "doi": entry.get("doi"),
                    "title": entry.get("title"),
                    "authors": entry.get("authors"),
                    "license": entry.get("license"),
                    "sha256": entry.get("sha256") or entry.get("source_hash"),
                }
    return sources


def manifest_id(value, sources):
    """Map a DOI found in material to the organiser's source_id."""
    if value is None:
        return value
    text = str(value)
    for source in sources.values():
        if str(source.get("doi") or "") == text:
            return source["source_id"]
    return text


def walk_json(obj, source_hint, paragraphs, sources):
    if isinstance(obj, dict):
        sid = (obj.get("source_id") or obj.get("doi") or obj.get("paper_id")
               or obj.get("document_id") or obj.get("doc_id") or source_hint)
        sid = manifest_id(sid, sources) if sid else sid
        paragraph_id = (obj.get("paragraph_id") or obj.get("paragraphId")
                        or obj.get("pid"))
        if not paragraph_id and obj.get("id") and ("text" in obj or "content" in obj):
            paragraph_id = obj.get("id")
        raw = obj.get("text") or obj.get("content") or obj.get("body") or ""
        if paragraph_id and raw:
            pid = str(paragraph_id)
            text = norm(str(raw))
            if sid and pid and text:
                paragraphs.append({"source_id": str(sid), "paragraph_id": pid,
                                   "text": text, "raw": str(raw)})
        if sid and ("title" in obj or "authors" in obj):
            sources.setdefault(str(sid), {"source_id": str(sid)})
            for key in ("doi", "title", "authors", "license"):
                if obj.get(key) is not None:
                    sources[str(sid)].setdefault(key, obj.get(key))
        for value in obj.values():
            walk_json(value, sid, paragraphs, sources)
    elif isinstance(obj, list):
        for item in obj:
            walk_json(item, source_hint, paragraphs, sources)


def xml_name(tag: str) -> str:
    return str(tag).rsplit("}", 1)[-1]


def parse_xml(path: Path, paragraphs, sources):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        print(f"WARN: cannot parse {path.name}: {exc}", file=sys.stderr)
        return
    doi = None
    for node in root.iter():
        if xml_name(node.tag) == "article-id" and node.get("pub-id-type") == "doi":
            doi = (node.text or "").strip()
            break
    sid = manifest_id(doi or path.stem, sources)
    title = None
    for node in root.iter():
        if xml_name(node.tag) == "article-title":
            title = norm("".join(node.itertext()))
            break
    sources.setdefault(sid, {"source_id": sid, "doi": doi, "title": title})
    authors = []
    for node in root.iter():
        if xml_name(node.tag) != "contrib":
            continue
        surname = given = ""
        for child in node.iter():
            if xml_name(child.tag) == "surname":
                surname = (child.text or "").strip()
            elif xml_name(child.tag) == "given-names":
                given = (child.text or "").strip()
        label = " ".join(part for part in (given, surname) if part)
        if label and label not in authors:
            authors.append(label)
            paragraphs.append({"source_id": sid,
                               "paragraph_id": f"contrib{len(authors)}",
                               "text": norm(label), "raw": label, "kind": "author"})
    if authors:
        sources[sid]["authors"] = authors
    count = 0
    for node in root.iter():
        name = xml_name(node.tag)
        if name in {"p", "list-item", "caption"}:
            raw = "".join(node.itertext())
            text = norm(raw)
            if not text:
                continue
            count += 1
            pid = node.get("id") or f"{name}{count}"
            paragraphs.append({"source_id": sid, "paragraph_id": pid,
                               "text": text, "raw": raw})
        elif name == "table-wrap":
            table_id = node.get("id") or f"table{count + 1}"
            row_no = 0
            for row in node.iter():
                if xml_name(row.tag) != "tr":
                    continue
                cells = [norm("".join(cell.itertext())) for cell in row
                         if xml_name(cell.tag) in {"td", "th"}]
                raw = " | ".join(cell for cell in cells if cell)
                if not raw:
                    continue
                row_no += 1
                paragraphs.append({"source_id": sid,
                                   "paragraph_id": f"{table_id}-r{row_no}",
                                   "text": norm(raw), "raw": raw})


def parse_text(path: Path, paragraphs, sources):
    sid = path.stem
    sources.setdefault(sid, {"source_id": sid, "title": path.stem})
    blocks = [norm(b) for b in re.split(r"\n\s*\n", path.read_text(encoding="utf-8", errors="replace"))]
    for idx, block in enumerate(b for b in blocks if b):
        paragraphs.append({"source_id": sid, "paragraph_id": f"p{idx}",
                           "text": norm(block), "raw": block})


def pdf_text(path: Path) -> str:
    exe = shutil.which("pdftotext")
    if not exe:
        raise RuntimeError("pdftotext not found (install poppler-utils)")
    proc = subprocess.run([exe, "-layout", "-enc", "UTF-8", str(path), "-"],
                          capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace")[:200])
    return proc.stdout.decode("utf-8", "replace")


def tess_env():
    env = os.environ.copy()
    if TESSDATA_DIR:
        env["TESSDATA_PREFIX"] = str(TESSDATA_DIR)
    return env


def list_langs(tess: str) -> set:
    proc = subprocess.run([tess, "--list-langs"], capture_output=True, env=tess_env())
    text = (proc.stdout or proc.stderr).decode("utf-8", "replace")
    return {line.strip() for line in text.splitlines()[1:] if line.strip()}


def ocr_pdf(path: Path, paragraphs, sources, workdir: Path) -> bool:
    """Render pages and OCR them; used only when the text layer is empty."""
    tess = shutil.which("tesseract")
    ppm = shutil.which("pdftoppm")
    if not tess or not ppm:
        print(f"WARN: {path.name}: OCR tools missing; cannot read scanned PDF",
              file=sys.stderr)
        return False
    sid = path.stem
    sources.setdefault(sid, {"source_id": sid, "title": path.stem})
    tmp = Path(workdir) / f"ocr_{path.stem}"
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        base = tmp / "page"
        render = subprocess.run([ppm, "-r", "200", "-png", str(path), str(base)],
                                capture_output=True)
        if render.returncode != 0:
            detail = render.stderr.decode("utf-8", "replace")[:200]
            print(f"WARN: {path.name}: pdftoppm failed: {detail}", file=sys.stderr)
            return False
        images = sorted(tmp.glob("page*.png"))
        if not images:
            return False
        for page_no, image in enumerate(images, 1):
            proc = subprocess.run([tess, str(image), "stdout", "-l", OCR_LANG],
                                  capture_output=True, env=tess_env())
            text = proc.stdout.decode("utf-8", "replace")
            idx = 0
            for block in re.split(r"\n\s*\n", text):
                body = norm(block)
                if len(body) < 4 or DOI_RE.fullmatch(body):
                    continue
                idx += 1
                paragraphs.append({"source_id": sid,
                                   "paragraph_id": f"p{page_no}-ocr{idx}",
                                   "text": body, "raw": block, "ocr": True})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"INFO: {path.name}: OCR completed ({OCR_LANG})", file=sys.stderr)
    return True


def parse_docx(path: Path, paragraphs, sources):
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("word/document.xml")
    except (KeyError, zipfile.BadZipFile) as exc:
        print(f"WARN: cannot read {path.name}: {exc}", file=sys.stderr)
        return
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        print(f"WARN: invalid document.xml in {path.name}: {exc}", file=sys.stderr)
        return
    sid = path.stem
    sources.setdefault(sid, {"source_id": sid, "title": path.stem})
    table_paragraphs = set()
    table_no = 0
    for table in root.iter(f"{ns}tbl"):
        table_no += 1
        row_no = 0
        for row in table.iter(f"{ns}tr"):
            cells = []
            for cell in row.iter(f"{ns}tc"):
                cells.append(norm("".join(n.text or "" for n in cell.iter(f"{ns}t"))))
                table_paragraphs.update(id(p) for p in cell.iter(f"{ns}p"))
            raw = " | ".join(cell for cell in cells if cell)
            if not raw:
                continue
            row_no += 1
            paragraphs.append({"source_id": sid,
                               "paragraph_id": f"tbl{table_no}-r{row_no}",
                               "text": norm(raw), "raw": raw, "kind": "table_row"})
    idx = 0
    for para in root.iter(f"{ns}p"):
        if id(para) in table_paragraphs:
            continue
        raw = "".join(node.text or "" for node in para.iter(f"{ns}t"))
        text = norm(raw)
        if len(text) < 2:
            continue
        idx += 1
        paragraphs.append({"source_id": sid, "paragraph_id": f"p{idx}",
                           "text": text, "raw": raw})


def parse_pdf(path: Path, paragraphs, sources, workdir: Path):
    """Extract layout-preserved text; IDs are extraction blocks, not PDF pages."""
    try:
        text = pdf_text(path)
    except (RuntimeError, OSError) as exc:
        print(f"WARN: cannot extract {path.name}: {exc}", file=sys.stderr)
        return
    pages = text.split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    if OCR_MODE == "force" and ocr_pdf(path, paragraphs, sources, workdir):
        return
    if len(norm(text)) < 200:
        if OCR_MODE != "off" and ocr_pdf(path, paragraphs, sources, workdir):
            return
        print(f"WARN: {path.name} has almost no text layer; scanned PDF needs OCR",
              file=sys.stderr)
    empty = sum(1 for page in pages if len(norm(page)) < 20)
    if empty:
        print(f"WARN: {path.name}: {empty}/{len(pages)} page(s) yielded no text",
              file=sys.stderr)

    match = DOI_RE.search(text[:4000])
    doi = match.group(0).rstrip(".,;)") if match else None
    sid = doi or path.stem
    sources.setdefault(sid, {"source_id": sid, "doi": doi, "title": path.stem})

    line_counts = {}
    for page in pages:
        for line in {norm(x) for x in page.splitlines() if norm(x)}:
            line_counts[line] = line_counts.get(line, 0) + 1
    repeated = {line for line, count in line_counts.items()
                if len(pages) >= 3 and count >= max(2, len(pages) // 2)}

    for page_no, page in enumerate(pages, 1):
        kept = [line for line in page.splitlines() if norm(line) not in repeated]
        idx = 0
        for block in re.split(r"\n\s*\n", "\n".join(kept)):
            body = norm(block)
            if len(body) < 8 or DOI_RE.fullmatch(body):
                continue
            idx += 1
            paragraphs.append({"source_id": sid,
                               "paragraph_id": f"p{page_no}-{idx}",
                               "text": body, "raw": block})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ocr", choices=["auto", "off", "force"], default="auto",
                    help="OCR policy for PDFs without a text layer")
    ap.add_argument("--ocr-lang", default="auto",
                    help="'auto' picks eng+chi_sim when chi_sim is installed")
    ap.add_argument("--tessdata", default=None,
                    help="directory containing *.traineddata (sets TESSDATA_PREFIX)")
    args = ap.parse_args()

    global OCR_MODE, OCR_LANG, TESSDATA_DIR
    OCR_MODE = args.ocr
    TESSDATA_DIR = Path(args.tessdata).expanduser() if args.tessdata else None
    if TESSDATA_DIR and not TESSDATA_DIR.exists():
        print(f"ERROR: tessdata dir not found: {TESSDATA_DIR}", file=sys.stderr)
        return 2

    tess = shutil.which("tesseract")
    langs = list_langs(tess) if tess else set()
    if args.ocr_lang == "auto":
        OCR_LANG = "eng+chi_sim" if "chi_sim" in langs else "eng"
    else:
        missing = [part for part in args.ocr_lang.split("+") if part not in langs]
        if missing and langs:
            print(f"WARN: OCR languages missing {missing}; falling back to eng",
                  file=sys.stderr)
            OCR_LANG = "eng" if "eng" in langs else next(iter(langs))
        else:
            OCR_LANG = args.ocr_lang
    if OCR_MODE != "off":
        print(f"INFO: OCR lang={OCR_LANG} tessdata={TESSDATA_DIR or 'default'}",
              file=sys.stderr)

    input_dir = Path(args.input)
    sources = collect_sources(input_dir)
    paragraphs = []

    out_path = Path(args.out).resolve()
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file():
            continue
        if path.resolve() == out_path:
            continue
        if path.name.lower() in {"task.md", "readme.md", "result.json", "graph_draft.json"}:
            continue
        if path.name.endswith(".index.json") or path.name.endswith(".draft.json"):
            continue
        suffix = path.suffix.lower()
        if suffix == ".json":
            try:
                walk_json(load_json(path), path.stem, paragraphs, sources)
            except json.JSONDecodeError as exc:
                print(f"WARN: {path.name}: {exc}", file=sys.stderr)
        elif suffix == ".xml":
            parse_xml(path, paragraphs, sources)
        elif suffix == ".pdf":
            parse_pdf(path, paragraphs, sources, Path(args.out).parent)
        elif suffix == ".docx":
            parse_docx(path, paragraphs, sources)
        elif suffix in (".txt", ".md"):
            parse_text(path, paragraphs, sources)

    # de-duplicate on (source_id, paragraph_id); the aggregate material.json is
    # read before per-paper files and JATS, so the organiser's index wins.
    merged = {}
    for rec in paragraphs:
        key = (rec["source_id"], rec["paragraph_id"])
        if key not in merged:
            merged[key] = rec
    paragraphs = sorted(merged.values(), key=lambda r: (r["source_id"], r["paragraph_id"]))
    before = len(paragraphs)
    paragraphs = [p for p in paragraphs if not is_bibliography(p["text"])]
    if before != len(paragraphs):
        print(f"INFO: dropped {before - len(paragraphs)} bibliography paragraph(s)",
              file=sys.stderr)

    index = {
        "sources": sorted(sources.values(), key=lambda s: s["source_id"]),
        "paragraphs": paragraphs,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")

    missing = [s["source_id"] for s in index["sources"] if not s.get("title")]
    print(f"sources: {len(index['sources'])} paragraphs: {len(paragraphs)}")
    if missing:
        print(f"WARN: sources without title: {missing}", file=sys.stderr)
    if not paragraphs:
        print("ERROR: no paragraphs indexed", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
