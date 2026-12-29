from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from docx import Document as WordDocument
from fastapi import HTTPException
from pypdf import PdfReader

MAX_UPLOAD = 10 * 1024 * 1024


def extract(filename: str, content: bytes):
    suffix = Path(filename).suffix.lower()
    try:
        if suffix == ".pdf":
            reader = PdfReader(BytesIO(content))
            if len(reader.pages) > 150:
                raise HTTPException(422, "PDF must contain no more than 150 pages.")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            mime = "application/pdf"
        elif suffix == ".docx":
            with ZipFile(BytesIO(content)) as archive:
                if sum(f.file_size for f in archive.infolist()) > 40 * 1024 * 1024:
                    raise HTTPException(422, "The Word document expands beyond the supported size.")
            doc = WordDocument(BytesIO(content))
            text = "\n".join(p.text for p in doc.paragraphs)
            for table in doc.tables:
                text += "\n" + "\n".join(" | ".join(c.text for c in row.cells) for row in table.rows)
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        elif suffix == ".txt":
            text = content.decode("utf-8")
            mime = "text/plain"
        else:
            raise HTTPException(415, "Upload a PDF, Word (.docx) or UTF-8 text file.")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            422, "Unable to read the document. Check that it is not corrupt or password protected."
        ) from None
    if not text.strip():
        raise HTTPException(422, "No readable text found. Scanned PDFs need OCR before upload.")
    return text[:100000], mime
