"""Extractive summarizer: TF-IDF sentence vectors + TextRank (PageRank on a
sentence-similarity graph). No API calls and no model downloads, so it runs in
milliseconds and fits Render's free tier."""
import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# (share of sentences kept, minimum, maximum)
LENGTHS = {"short": (0.10, 2, 8), "medium": (0.20, 3, 15), "long": (0.35, 5, 30)}
MAX_SENTENCES = 1500
_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])")


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    return [s.strip() for s in _SPLIT.split(text) if len(s.split()) >= 5]


def _textrank(sim: np.ndarray, damping: float = 0.85, iters: int = 60) -> np.ndarray:
    n = len(sim)
    np.fill_diagonal(sim, 0)
    rows = sim.sum(axis=1, keepdims=True)
    rows[rows == 0] = 1
    m = sim / rows
    rank = np.full(n, 1 / n)
    for _ in range(iters):
        new = (1 - damping) / n + damping * (m.T @ rank)
        if np.abs(new - rank).sum() < 1e-6:
            return new
        rank = new
    return rank


def summarize(text: str, length: str = "medium") -> dict:
    ratio, lo, hi = LENGTHS.get(length, LENGTHS["medium"])
    sentences = split_sentences(text)
    total = len(sentences)
    if total == 0:
        return {"sentences": [], "keywords": [], "total_sentences": 0}
    if total <= lo:
        return {"sentences": sentences, "keywords": [], "total_sentences": total}

    k = min(hi, max(lo, round(total * ratio)))
    try:
        vec = TfidfVectorizer(stop_words="english", sublinear_tf=True)
        x = vec.fit_transform(sentences)
    except ValueError:  # nothing but stop words
        return {"sentences": sentences[:k], "keywords": [], "total_sentences": total}

    # Very long documents: keep only the most informative sentences for the graph.
    idx = np.arange(total)
    if total > MAX_SENTENCES:
        weight = np.asarray(x.sum(axis=1)).ravel()
        idx = np.sort(np.argsort(weight)[-MAX_SENTENCES:])
        x = x[idx]

    rank = _textrank(cosine_similarity(x))
    rank = rank / (rank.max() or 1)
    position = 1 - idx / total  # earlier sentences usually carry the main idea
    score = 0.85 * rank + 0.15 * position
    chosen = np.sort(idx[np.argsort(score)[-k:]])

    terms = np.asarray(x.sum(axis=0)).ravel()
    names = vec.get_feature_names_out()
    keywords = [names[i] for i in np.argsort(terms)[::-1][:8]]
    return {
        "sentences": [sentences[i] for i in chosen],
        "keywords": keywords,
        "total_sentences": total,
    }
