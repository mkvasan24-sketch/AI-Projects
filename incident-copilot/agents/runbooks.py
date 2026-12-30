"""Finds the runbooks that mention the errors we are seeing (plain keyword search)."""

from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "runbooks"


def search_runbooks(terms: list[str], limit: int = 2) -> dict:
    scored = []
    for path in sorted(FOLDER.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        score = sum(text.lower().count(term.lower()) for term in terms)
        if score:
            scored.append((score, path.name, text))
    scored.sort(reverse=True)
    return {"matches": [{"file": name, "text": text} for _, name, text in scored[:limit]]}
