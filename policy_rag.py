from pathlib import Path
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import re

POLICY_DIR = Path(__file__).parent / "data" / "policies"
POLICY_DOCUMENTS = (
    "01_Rental_Agreement_and_Terms.pdf",
    "02_Cancellation_and_Refund_Policy_v1.pdf",
    "03_Cancellation_and_Refund_Policy_v2.pdf",
    "04_Late_Return_and_Damage_Penalty_Schedule.pdf",
    "05_EV_User_Guide_and_FAQ.pdf",
)
MIN_RELEVANCE_SCORE = 0.15

# These scanned annexures have no extractable text; text is transcribed from the supplied pages.
SCANNED_ANNEXURES = (
    {
        "source": "03_Cancellation_and_Refund_Policy_v2.pdf",
        "page": 2,
        "text": (
            "Annexure 1 refund schedule, applies to bookings made on or after "
            "1 July 2026 00:00 IST: cancellation 48 hours or more before pickup "
            "refunds 100%; 12 hours or more but less than 48 hours refunds 75%; "
            "2 hours or more but less than 12 hours refunds 25%; less than 2 "
            "hours refunds 0%. RideWise cancellations receive 100%; no-shows "
            "receive no refund."
        ),
    },
    {
        "source": "04_Late_Return_and_Damage_Penalty_Schedule.pdf",
        "page": 3,
        "text": (
            "Annexure A late-return grace periods: STANDARD none; SILVER none; "
            "GOLD 30 minutes, inclusive. A GOLD return up to and including "
            "30 minutes late has no late fee. If later than 30 minutes, full "
            "lateness is charged from the first minute."
        ),
    },
)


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
    for filename in POLICY_DOCUMENTS:
        path = POLICY_DIR / filename
        if not path.is_file():
            raise FileNotFoundError(f"Required policy document is missing: {path}")
        reader = PdfReader(str(path))
        for page_no, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            for chunk in _chunks(text):
                chunks.append({"source": path.name, "page": page_no, "text": chunk})

    for supplement in SCANNED_ANNEXURES:
        for chunk in _chunks(supplement["text"]):
            chunks.append({
                "source": supplement["source"],
                "page": supplement["page"],
                "text": chunk,
            })

    return chunks


class PolicyRetriever:
    def __init__(self):
        self.chunks = load_policy_chunks()
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=30000)
        self.matrix = self.vectorizer.fit_transform([c["text"] for c in self.chunks]) if self.chunks else None

    def search(self, question, k=5, source_filter=None):
        if not self.chunks or self.matrix is None:
            return []
        q = self.vectorizer.transform([question])
        scores = cosine_similarity(q, self.matrix).ravel()
        indices = [
            i for i, chunk in enumerate(self.chunks)
            if source_filter is None or chunk["source"] in source_filter
        ]
        indices.sort(key=lambda i: scores[i], reverse=True)
        indices = indices[:k]
        return [
            dict(self.chunks[i], score=float(scores[i]))
            for i in indices
            if scores[i] >= MIN_RELEVANCE_SCORE
        ]
