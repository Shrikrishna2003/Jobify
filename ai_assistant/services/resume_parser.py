"""Extract plain text from candidate resumes (PDF or DOCX).

Files are read through Django's storage and parsed in memory. Nothing extracted is
written to the database, so no extra copy of a resume is kept.
"""
import logging
from io import BytesIO

logger = logging.getLogger(__name__)

MAX_BYTES = 6 * 1024 * 1024
MAX_PDF_PAGES = 15
MAX_CHARS = 30000


def _pdf_text(data):
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(data))
    pages = reader.pages[:MAX_PDF_PAGES]
    return '\n'.join((page.extract_text() or '') for page in pages)


def _docx_text(data):
    from docx import Document

    document = Document(BytesIO(data))
    lines = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            lines.extend(cell.text for cell in row.cells)
    return '\n'.join(lines)


def extract_text_from_bytes(data):
    try:
        if data.startswith(b'%PDF-'):
            text = _pdf_text(data)
        elif data.startswith(b'PK'):
            text = _docx_text(data)
        else:
            return ''
    except Exception:  # parser libraries raise many different exception types
        logger.warning('Could not extract text from a resume file.', exc_info=True)
        return ''
    return text[:MAX_CHARS]


def get_resume_text(fieldfile):
    """Return the text of a stored resume, or '' if missing or unreadable."""
    if not fieldfile:
        return ''
    try:
        if not fieldfile.storage.exists(fieldfile.name):
            return ''
        with fieldfile.storage.open(fieldfile.name, 'rb') as handle:
            data = handle.read(MAX_BYTES + 1)
    except OSError:
        logger.warning('Could not read a resume file from storage.', exc_info=True)
        return ''
    if len(data) > MAX_BYTES:
        return ''
    return extract_text_from_bytes(data)
