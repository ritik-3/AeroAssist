import io,zipfile
from pathlib import Path
MAX_UPLOAD=5*1024*1024
MAX_TEXT=300_000

def extract(filename,content):
    if not content or len(content)>MAX_UPLOAD: raise ValueError('Upload must be between 1 byte and 5 MB')
    ext=Path(filename).suffix.lower()
    if ext in {'.txt','.md','.csv','.json'}: text=content.decode('utf-8-sig')
    elif ext=='.pdf':
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(content))
        if reader.is_encrypted or len(reader.pages)>100: raise ValueError('Encrypted PDFs and PDFs over 100 pages are unsupported')
        text='\n\n'.join(p.extract_text() or '' for p in reader.pages)
    elif ext=='.docx':
        from docx import Document
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            if sum(f.file_size for f in z.infolist())>20*1024*1024: raise ValueError('DOCX expanded size exceeds limit')
        doc=Document(io.BytesIO(content)); text='\n'.join(p.text for p in doc.paragraphs)+ '\n'+'\n'.join(' | '.join(c.text for c in row.cells) for table in doc.tables for row in table.rows)
    else: raise ValueError('Supported files: PDF, DOCX, TXT, Markdown, CSV, JSON')
    text=text.strip()
    if not text or len(text)>MAX_TEXT: raise ValueError('Extracted text must contain 1–300,000 characters; scanned PDFs need OCR first')
    return text
