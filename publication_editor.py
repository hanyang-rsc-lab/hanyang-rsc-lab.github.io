"""Add and edit papers in the existing categories of the static bibliography."""

from dataclasses import dataclass
from hashlib import sha256
from html import escape, unescape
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
    r'data-content-hash="(?P<digest>[a-f0-9]{64})"(?: data-submission-hash="(?P<submission>[a-f0-9]{64})")?>'
    r'<h3>(?P<number>[0-9]+)\. .*?</article>',
    re.DOTALL
)
ARTICLE = re.compile(
    r'<article class="pub-entry" data-item(?: id="(?P<id>[^"]+)" '
    r'data-(?:content-hash|original-hash)="(?P<hash>[a-f0-9]{64})"(?: data-submission-hash="(?P<submission>[a-f0-9]{64})")?)?>'
    r'<h3>(?P<number>[0-9]+)\. (?P<title>.*?)</h3><dl>(?P<details>.*?)</dl></article>', re.DOTALL
)
DETAIL = re.compile(r'<div><dt>(Authors|Support|Appears in|Submitted to|Publication details)</dt><dd>(.*?)</dd></div>', re.DOTALL)
LINK = re.compile(r'<a href="([^"<>]+)">([^<>]+)</a>')


@dataclass(frozen=True)
class Publication:
    id: str
    category: str
    number: int
    title: str
    authors: str
    venue: str
    url: str
    support: str
    revision: str
    start: int
    end: int


class StalePublicationError(ValueError):
    """The record changed since the editor loaded its form."""


def _plain(markup):
    return unescape(LINK.sub(r"\2", markup))


def read_publications(source):
    """Read editable categories in display order. Offsets refer to the supplied source."""
    papers = []
    seen = set()
    for category, slot in _slots(source).items():
        section_end = source.index("</section>", slot.end())
        # New submissions live in the marker. Imported records follow it in the same section.
        for start, end, local in ((slot.start("entries"), slot.end("entries"), True),
                                  (slot.end(), section_end, False)):
            for match in ARTICLE.finditer(source, start, end):
                number = int(match["number"])
                key = match["id"] if local else f"archive-{category}-{number}"
                if ((local and not re.fullmatch(r"publication-[a-f0-9]{32}", key or ""))
                        or key in seen or (match["id"] and key != match["id"])):
                    raise RuntimeError(f"Invalid publication ID in {category}: {number}.")
                seen.add(key)
                details = dict(DETAIL.findall(match["details"]))
                if "Authors" not in details:
                    raise ValueError(f"Missing authors field in {category}: {number}.")
                venue = next((details[label] for label in ("Appears in", "Submitted to", "Publication details")
                              if label in details), "")
                title_link = LINK.fullmatch(match["title"])
                papers.append(Publication(
                    key, category, number, _plain(match["title"]), _plain(details["Authors"]),
                    _plain(venue), unescape(title_link[1]) if title_link else "", _plain(details.get("Support", "")),
                    sha256(match[0].encode("utf-8")).hexdigest(), match.start(), match.end(),
                ))
    return papers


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
            if 'data-original-hash="' in previous:
                edited = {p.id: previous[p.start:p.end] for p in read_publications(previous)
                          if previous.startswith('<article class="pub-entry" data-item id="archive-', p.start)}
                for paper in reversed(read_publications(generated)):
                    if paper.id in edited:
                        article = edited.pop(paper.id)
                        if ARTICLE.fullmatch(article)["hash"] != paper.revision:
                            raise ValueError(f"The migration source for edited publication {paper.id} has changed.")
                        generated = generated[:paper.start] + article + generated[paper.end:]
                if edited:
                    raise ValueError("The migration source is missing an edited publication: " + ", ".join(edited))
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


def publication_digest(category, title, authors, venue, url, support=""):
    content = [category, title, authors, venue, url]
    if support:  # Keep the original digest for submissions without funding information.
        content.append(support)
    return sha256(json.dumps(content, ensure_ascii=False).encode("utf-8")).hexdigest()


def render_publication_add(paper_id, number, category, title, authors, venue, url, support, *, submission_digest=None):
    if category not in CATEGORIES or not re.fullmatch(r"publication-[a-f0-9]{32}", paper_id):
        raise ValueError("Invalid publication category or ID.")
    if not isinstance(number, int) or number < 1:
        raise ValueError("Invalid publication number.")
    title = _field(title, "Title", 500)
    authors = _field(authors, "Authors", 2000)
    venue = _field(venue, "Publication details", 2000, optional=True)
    url = _link(url)
    support = _field(support, "Support", 2000, optional=True)
    digest = publication_digest(category, title, authors, venue, url, support)
    submission = ""
    if submission_digest is not None and submission_digest != digest:
        if not re.fullmatch(r"[a-f0-9]{64}", submission_digest):
            raise ValueError("Invalid original submission digest.")
        submission = f' data-submission-hash="{submission_digest}"'
    heading = escape(title)
    if url:
        heading = f'<a href="{escape(url, quote=True)}">{heading}</a>'
    detail = f'<div><dt>Authors</dt><dd>{escape(authors)}</dd></div>'
    if venue:
        label = "Submitted to" if category == "work-in-progress" else "Publication details"
        detail += f'<div><dt>{label}</dt><dd>{escape(venue)}</dd></div>'
    if support:
        detail += f'<div><dt>Support</dt><dd>{escape(support)}</dd></div>'
    return (f'<article class="pub-entry" data-item id="{paper_id}" data-content-hash="{digest}"{submission}>'
            f'<h3>{number}. {heading}</h3><dl>{detail}</dl></article>')


def _edited_text(original, text):
    """Preserve the original markup and any inline links whose labels survive an edit."""
    if text == _plain(original):
        return original
    parts = []
    pos = 0
    for link in LINK.finditer(original):
        label = unescape(link[2])
        start = text.find(label, pos)
        if start >= 0:
            parts.extend((escape(text[pos:start]), link[0]))
            pos = start + len(label)
    return "".join(parts) + escape(text[pos:])


def render_publication_edit(source, paper, *, title, authors, venue, url, support):
    """Return the edited article, preserving its identifier, labels, links and publication number."""
    original = source[paper.start:paper.end]
    article = ARTICLE.fullmatch(original)
    if title != paper.title:
        title = _field(title, "Title", 500)
    if authors != paper.authors:
        authors = _field(authors, "Authors", 2000)
    if venue != paper.venue:
        venue = _field(venue, "Publication details", 2000, optional=True)
    if support != paper.support:
        support = _field(support, "Support", 2000, optional=True)
    # Historical entries can link to a PDF in the archive. Preserve their existing relative URL.
    if url != paper.url:
        url = _link(url)
    if (title, authors, venue, url, support) == (paper.title, paper.authors, paper.venue, paper.url, paper.support):
        return original

    if paper.id.startswith("publication-"):
        return render_publication_add(paper.id, paper.number, paper.category, title, authors, venue, url, support,
                                      submission_digest=article["submission"] or article["hash"])
    attribute = f'data-original-hash="{article["hash"] or paper.revision}"'

    if url == paper.url and title == paper.title:
        heading = article["title"]
    elif url:
        heading = f'<a href="{escape(url, quote=True)}">{escape(title)}</a>'
    elif paper.url:
        heading = escape(title)
    else:
        heading = _edited_text(article["title"], title)

    original_details = list(DETAIL.finditer(article["details"]))
    if "".join(detail[0] for detail in original_details) != article["details"]:
        raise ValueError("The existing publication has unsupported detail fields.")
    details = {row[1]: row[2] for row in original_details}
    default_label = "Submitted to" if paper.category == "work-in-progress" else "Publication details"
    venue_label = next((label for label in details if label not in {"Authors", "Support"}), default_label)
    rows = []
    for label, value in (("Authors", authors), (venue_label, venue), ("Support", support)):
        if value or label in details:
            rows.append(f"<div><dt>{label}</dt><dd>{_edited_text(details.get(label, ''), value)}</dd></div>")
    return (f'<article class="pub-entry" data-item id="{paper.id}" {attribute}><h3>{paper.number}. '
            f'{heading}</h3><dl>{"".join(rows)}</dl></article>')


def update_publication(paper_id, revision, title, authors, venue="", url="", *, support="", board_path=DEFAULT_BOARD):
    """Apply a form edit under the archive lock. A stale form cannot overwrite someone else's edit."""
    board = Path(board_path).resolve(strict=True)
    with _board_lock(board):
        source = board.read_bytes().decode("utf-8")
        paper = next((p for p in read_publications(source) if p.id == paper_id), None)
        if paper is None:
            raise KeyError(paper_id)
        updated = render_publication_edit(source, paper, title=title, authors=authors, venue=venue,
                                          url=url, support=support)
        if updated != source[paper.start:paper.end]:
            if paper.revision != revision:
                raise StalePublicationError("다른 창에서 이 논문을 수정했습니다. 최신 내용을 열어 다시 수정해 주세요.")
            _replace_board(board, source[:paper.start] + updated + source[paper.end:])
    return paper_id


def add_publication(category, title, authors, venue="", url="", *, support="", board_path=DEFAULT_BOARD, submission_id):
    """Prepend one paper and return its HTML ID. Replaying the same submission is safe."""
    if category not in CATEGORIES:
        raise ValueError("Select an existing paper category.")
    if not isinstance(submission_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", submission_id):
        raise ValueError("Invalid submission ID.")
    paper_id = "publication-" + sha256(submission_id.encode("ascii")).hexdigest()[:32]
    board = Path(board_path).resolve(strict=True)
    with _board_lock(board):
        source = board.read_bytes().decode("utf-8")
        slots = _slots(source)
        saved = {key: _entries(slot) for key, slot in slots.items()}
        slot = slots[category]
        number = int(slot["base"]) + len(saved[category]) + 1
        article = render_publication_add(paper_id, number, category, title, authors, venue, url, support)
        digest = ENTRY.fullmatch(article)["digest"]
        for group in saved.values():
            for entry in group:
                if entry["id"] == paper_id:
                    if (entry["submission"] or entry["digest"]) == digest:
                        return paper_id
                    raise ValueError("This submission ID already belongs to another publication.")
        index = slot.start("entries")
        _replace_board(board, source[:index] + article + source[index:])
    return paper_id
