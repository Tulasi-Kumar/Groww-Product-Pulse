"""Code-owned full-corpus theme counts and quote selection."""

from collections import Counter
import re

import pandas as pd

from config import (
    MAX_THEME_KEYWORDS, PII_PATTERNS, QUOTE_EXCLUDE_PATTERNS, QUOTE_MAX_WORDS,
    QUOTE_MIN_WORDS,
)

TOKEN_RE = re.compile(r"[a-z][a-z'-]+")
PII_RE = re.compile("|".join(f"(?:{p})" for p in PII_PATTERNS), re.I)
EXCLUDE_RE = re.compile("|".join(QUOTE_EXCLUDE_PATTERNS), re.I)
STOPWORDS = {
    "a", "and", "app", "application", "are", "but", "for", "from", "get", "got",
    "has", "have", "high", "how", "in", "is", "it", "its", "make", "made", "my",
    "of", "on", "one", "or", "our", "out", "so", "that", "the", "their", "them",
    "there", "this", "to", "use", "used", "user", "users", "using", "was", "we",
    "were", "what", "when", "why", "will", "with", "would", "you", "your",
}


def stem(word: str) -> str:
    """Normalize simple plurals and verb endings for keyword matching."""
    for suffix in ("ings", "ing", "es", "ed", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            return word[:-len(suffix)]
    return word


def tokens(text: str) -> list[str]:
    """Return cleaned lowercase tokens from review text."""
    return [
        token for token in (stem(item) for item in TOKEN_RE.findall(str(text).lower()))
        if token not in STOPWORDS and len(token) > 2
    ]


def theme_terms(items: list[dict], frame: pd.DataFrame) -> dict[str, list[str]]:
    """Derive dynamic keywords from model labels and representative reviews."""
    by_id = frame.set_index("review_id")
    doc_freq = Counter(token for text in frame["text"] for token in set(tokens(text)))
    terms = {}
    for item in items:
        label_terms = set(tokens(item["label"]))
        sample_texts = [
            str(by_id.at[rid, "text"]) for rid in item["review_ids"] if rid in by_id.index
        ]
        sample_counts = Counter(token for text in sample_texts for token in tokens(text))
        scored = sorted(
            sample_counts,
            key=lambda token: (-sample_counts[token] / (1 + doc_freq[token]), token),
        )
        picked = list(label_terms) + scored[:MAX_THEME_KEYWORDS]
        terms[item["theme_id"]] = list(dict.fromkeys(picked))[:MAX_THEME_KEYWORDS]
    return terms


def assign_themes(frame: pd.DataFrame, items: list[dict]) -> dict[str, list[str]]:
    """Assign every matching analyzed review to exactly one theme."""
    terms = theme_terms(items, frame)
    assignments = {theme_id: [] for theme_id in terms}
    for row in frame.itertuples(index=False):
        doc_tokens = set(tokens(row.text))
        scores = {
            theme_id: sum(1 for term in keywords if term in doc_tokens)
            for theme_id, keywords in terms.items()
        }
        best = sorted(terms, key=lambda theme_id: (-scores[theme_id], theme_id))[0]
        if scores[best] > 0:
            assignments[best].append(str(row.review_id))
    return assignments


def eligible_quote(text: str) -> bool:
    """Reject PII, third-party names, and legal-case references."""
    value = str(text)
    return not PII_RE.search(value) and not EXCLUDE_RE.search(value)


def choose_quotes(frame: pd.DataFrame, assignments: dict[str, list[str]],
                  top_ids: list[str]) -> list[dict]:
    """Pick one short, on-topic quote per top theme from all analyzed reviews."""
    quotes = []
    for theme_id in top_ids:
        candidates = frame[frame["review_id"].isin(assignments.get(theme_id, []))]
        candidates = candidates[candidates["text"].map(eligible_quote)]
        if candidates.empty:
            raise ValueError(f"No eligible quote for theme {theme_id}.")
        pool = candidates.assign(
            _words=candidates["text"].map(lambda text: len(str(text).split()))
        )
        preferred = pool[(pool["_words"] >= QUOTE_MIN_WORDS) & (pool["_words"] < QUOTE_MAX_WORDS)]
        if not preferred.empty:
            pool = preferred
        row = pool.sort_values(["_words", "review_date"], ascending=[True, False]).iloc[0]
        quotes.append({
            "review_id": str(row.review_id),
            "theme_id": theme_id,
            "text": str(row.text),
            "rating": int(row.rating),
            "review_date": str(row.review_date),
        })
    return quotes
