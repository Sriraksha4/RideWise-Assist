from pathlib import Path
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import re

POLICY_DIR = Path(__file__).parent / "data" / "policies"


def _chunks(text, size=850, overlap=140):
    text = re.sub(r"\s+", " ", text).strip()
    out, start = [], 0
    while start < len(text):
        end = min(len(text), start + size)
        chunk = text[start:end].strip()
        if chunk:
            out.append(chunk)
        if end == len(text):
            break
        start = max(start + 1, end - overlap)
    return out


def load_policy_chunks():
    chunks = []
    for path in sorted(POLICY_DIR.glob("*.pdf")):
        reader = PdfReader(str(path))
        for page_no, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            for chunk in _chunks(text):
                chunks.append({"source": path.name, "page": page_no, "text": chunk})
    return chunks


class PolicyRetriever:
    def __init__(self):
        self.chunks = load_policy_chunks()
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=30000)
        self.matrix = self.vectorizer.fit_transform([c["text"] for c in self.chunks]) if self.chunks else None

    def search(self, question, k=5):
        if not self.chunks or self.matrix is None:
            return []
        q = self.vectorizer.transform([question])
        scores = cosine_similarity(q, self.matrix).ravel()
        indices = scores.argsort()[::-1][:k]
        return [dict(self.chunks[i], score=float(scores[i])) for i in indices if scores[i] > 0]
