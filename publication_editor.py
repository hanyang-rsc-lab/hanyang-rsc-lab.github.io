"""Maintain editor-added papers in the existing categories of the static bibliography."""

from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from notice_board import _board_lock, _clean_text, _replace_board


DEFAULT_BOARD = Path(__file__).resolve().parent / "docs" / "archive" / "publications.html"
CATEGORIES = {
    "international-journals": "International Journals",
    "domestic-journals": "Domestic Journals",
    "international-conferences": "International Conferences",
    "domestic-conferences": "Domestic Conferences",
    "work-in-progress": "Work in Progress",
}
SLOT = re.compile(
    r"<!-- local-publications:(?P<key>[a-z-]+) base=(?P<base>[0-9]+) -->"
    r"(?P<entries>.*?)<!-- /local-publications -->", re.DOTALL
)
ENTRY = re.compile(
    r'<article class="pub-entry" data-item id="(?P<id>publication-[a-f0-9]{32})" '
    r'data-content-hash="(?P<digest>[a-f0-9]{64})"><h3>(?P<number>[0-9]+)\. .*?</article>',
    re.DOTALL
)


def category_options(selected="international-journals"):
    """Return fixed select options. Submitted text is never interpolated into HTML."""
    return "".join(
        f'<option value="{key}"' + (" selected" if key == selected else "") + f'>{label}</option>'
        for key, label in CATEGORIES.items()
    )


def empty_publication_slot(label, original_entries):
    """Record the highest original number, which can differ from the number of entries."""
    key = next((key for key, name in CATEGORIES.items() if name == label), None)
    if key is None:
        return ""
    original_numbers = re.findall(r'<article class="pub-entry" data-item><h3>([0-9]+)\.', original_entries)
    if original_entries and not original_numbers:
        raise ValueError(f"Original numbering unavailable for {label}.")
    base = max(map(int, original_numbers), default=0)
    return f"<!-- local-publications:{key} base={base} --><!-- /local-publications -->"


def _slots(source):
    slots = {match["key"]: match for match in SLOT.finditer(source)}
    if (slots.keys() != CATEGORIES.keys() or source.count("<!-- local-publications:") != len(slots)
            or source.count("<!-- /local-publications -->") != len(slots)):
        raise RuntimeError("The publication archive has missing or repeated editor markers.")
    return slots


def _entries(slot):
    markup = slot["entries"]
    entries = list(ENTRY.finditer(markup))
    if "".join(entry[0] for entry in entries) != markup:
        raise RuntimeError("The publication archive contains an unreadable local entry.")
    return entries


def _renumber(entry, number):
    start, end = entry.span("number")
    return entry[0][:start - entry.start()] + str(number) + entry[0][end - entry.start():]


def save_regenerated_publications(board_path, generated):
    """Merge saved local entries into a fresh migration while holding the editor's write lock."""
    board = Path(board_path)
    with _board_lock(board):
        previous = board.read_text(encoding="utf-8") if board.exists() else ""
        if "<!-- local-publications:" in previous or 'id="publication-' in previous:
            previous_slots = _slots(previous)
            _slots(generated)

            def restore(slot):
                saved = _entries(previous_slots[slot["key"]])
                if not saved:
                    return slot[0]
                highest = int(slot["base"]) + len(saved)
                entries = "".join(_renumber(entry, highest - i) for i, entry in enumerate(saved))
                return slot[0].replace("<!-- /local-publications -->", entries + "<!-- /local-publications -->", 1)

            generated = SLOT.sub(restore, generated)
        _replace_board(board, generated)


def _field(value, name, limit, *, optional=False):
    if optional and isinstance(value, str) and not value.strip():
        return ""
    return " ".join(_clean_text(value, name, limit).split())


def _link(value):
    url = _field(value, "URL", 2048, optional=True)
    if url:
        try:
            parts = urlsplit(url)
            valid = parts.scheme in {"http", "https"} and parts.hostname and parts.port != 0
        except ValueError:
            valid = False
        if not valid or re.search(r"[\s\\]", url):
            raise ValueError("Enter a full http:// or https:// URL.")
    return url


def add_publication(category, title, authors, venue="", url="", *, support="", board_path=DEFAULT_BOARD, submission_id):
    """Prepend one paper and return its HTML ID. Replaying the same submission is safe."""
    if category not in CATEGORIES:
        raise ValueError("Select an existing paper category.")
    title = _field(title, "Title", 500)
    authors = _field(authors, "Authors", 2000)
    venue = _field(venue, "Publication details", 2000, optional=True)
    url = _link(url)
    support = _field(support, "Support", 2000, optional=True)
    if not isinstance(submission_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", submission_id):
        raise ValueError("Invalid submission ID.")
    paper_id = "publication-" + sha256(submission_id.encode("ascii")).hexdigest()[:32]
    content = [category, title, authors, venue, url]
    if support:  # Keep the original digest for submissions without funding information.
        content.append(support)
    payload = json.dumps(content, ensure_ascii=False)
    digest = sha256(payload.encode("utf-8")).hexdigest()
    board = Path(board_path).resolve(strict=True)
    with _board_lock(board):
        source = board.read_bytes().decode("utf-8")
        slots = _slots(source)
        saved = {key: _entries(slot) for key, slot in slots.items()}
        for group in saved.values():
            for entry in group:
                if entry["id"] == paper_id:
                    if entry["digest"] == digest:
                        return paper_id
                    raise ValueError("This submission ID already belongs to another publication.")
        slot = slots[category]
        number = int(slot["base"]) + len(saved[category]) + 1
        heading = escape(title)
        if url:
            heading = f'<a href="{escape(url, quote=True)}">{heading}</a>'
        detail = f'<div><dt>Authors</dt><dd>{escape(authors)}</dd></div>'
        if venue:
            label = "Submitted to" if category == "work-in-progress" else "Publication details"
            detail += f'<div><dt>{label}</dt><dd>{escape(venue)}</dd></div>'
        if support:
            detail += f'<div><dt>Support</dt><dd>{escape(support)}</dd></div>'
        article = (
            f'<article class="pub-entry" data-item id="{paper_id}" data-content-hash="{digest}">'
            f'<h3>{number}. {heading}</h3><dl>{detail}</dl></article>'
        )
        index = slot.start("entries")
        _replace_board(board, source[:index] + article + source[index:])
    return paper_id
