"""Retrieval and grounded-answer logic.

Access control is applied BEFORE scoring: a document a role may not read is never
vectorised for that request, so it cannot influence ranking or leak through scores.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Sensitivity tier -> roles allowed to read it.
TIER_ROLES: dict[str, set[str]] = {
    "INTERNAL": {"admin", "analyst", "viewer"},
    "CONFIDENTIAL": {"admin", "analyst"},
    "RESTRICTED": {"admin"},
}


@dataclass
class Document:
    id: str
    title: str
    text: str
    allowed_roles: set[str]
    classification: str = "INTERNAL"
    tags: list[str] = field(default_factory=list)


def load_corpus(path: Path | None = None) -> list[Document]:
    """Load the synthetic demo corpus (fictional company, no real data)."""
    path = path or Path(__file__).resolve().parent.parent / "data" / "corpus.json"
    docs = []
    for row in json.loads(path.read_text(encoding="utf-8")):
        tier = row["classification"]
        docs.append(Document(row["id"], row["title"], row["text"], set(TIER_ROLES[tier]), tier))
    return docs


DOCUMENTS: list[Document] = load_corpus()


def retrieve(query: str, role: str, k: int = 3, documents: list[Document] | None = None):
    docs = DOCUMENTS if documents is None else documents
    allowed = [d for d in docs if role in d.allowed_roles]
    if not allowed:
        return []
    vectorizer = TfidfVectorizer(stop_words="english")
    matrix = vectorizer.fit_transform([d.text for d in allowed])
    scores = cosine_similarity(vectorizer.transform([query]), matrix)[0]
    ranked = sorted(zip(allowed, scores), key=lambda x: x[1], reverse=True)
    return [
        {"id": d.id, "title": d.title, "text": d.text, "classification": d.classification, "score": float(s)}
        for d, s in ranked[:k]
    ]


def grounded_answer(hits: list[dict]) -> dict:
    evidence = [h for h in hits if h["score"] > 0]
    if not evidence:
        return {"answer": "I could not find authorized evidence for that question.", "sources": []}
    context = " ".join(h["text"] for h in evidence)
    return {"answer": f"Grounded answer: {context}", "sources": [h["id"] for h in evidence]}


def answer(query: str, role: str, k: int = 3):
    return grounded_answer(retrieve(query, role, k))
