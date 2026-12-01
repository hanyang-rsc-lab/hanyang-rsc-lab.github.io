"""Create and edit the static site's plain-text notices from the local editor."""

from contextlib import contextmanager
from datetime import date
from difflib import unified_diff
import errno
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from textwrap import indent
import time
from xml.etree import ElementTree as ET


DEFAULT_BOARD = Path(__file__).resolve().parent / "docs" / "notices.html"
TITLE_LIMIT = 200
BODY_LIMIT = 20_000
MARKER = "<!-- newest-notice -->"
MONTHS = "January February March April May June July August September October November December".split()
WEEKDAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
PARAGRAPH_BREAK = re.compile(r"\n(?:[^\S\n]*\n)+")


class StaleNoticeError(ValueError):
    """Another editor saved a change after the editing form was opened."""


class _PostLookup(HTMLParser):
    def __init__(self, post_id, source):
        super().__init__()
        self.post_id = post_id
        self.source = source
        self.lines = [0] + [line.end() for line in re.finditer("\n", source)]
        self.matches = []
        self.start = self.end = None
        self.depth = 0
        self.feed(source)
        self.close()

    def _offset(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.depth and tag == "details":
            self.depth += 1
        if attrs.get("id") == self.post_id:
            is_post = tag == "details" and "notice-post" in (attrs.get("class") or "").split()
            self.matches.append(attrs if is_post else {})
            if is_post:
                self.start = self._offset()
                self.depth = 1

    def handle_endtag(self, tag):
        if tag == "details" and self.depth:
            self.depth -= 1
            if not self.depth:
                self.end = self.source.index(">", self._offset()) + 1


@contextmanager
def _board_lock(board):
    # Replacing the HTML changes its inode. All editors lock this stable file
    # instead, outside the public docs directory. Closing releases the OS lock.
    public_root = next((folder for folder in board.parents if folder.name == "docs"), None)
    lock_dir = public_root.parent if public_root else board.parent
    with (lock_dir / ".notice-board.lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            deadline = time.monotonic() + 10
            while True:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if exc.errno != errno.EACCES or time.monotonic() >= deadline:
                        raise
                    time.sleep(.025)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _clean_text(value, field, limit):
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text.")
    value = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not value:
        raise ValueError(f"{field} is required.")
    if len(value) > limit:
        raise ValueError(f"{field} must be {limit:,} characters or fewer.")
    if re.search(r"[\x00-\x08\x0b-\x1f\x7f]", value):
        raise ValueError(f"{field} contains an unsupported control character.")
    return value


def _event_day(value):
    if not isinstance(value, str):
        raise ValueError("Event date must be text.")
    value = value.strip()
    if not value:
        return None
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Use YYYY-MM-DD for the event date.")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError("Enter a valid event date.") from None


def _paragraphs(body, event, lang):
    paragraphs = []
    if event:
        if lang == "ko":
            label = "행사일"
            event_text = f"{event.year}년 {event.month}월 {event.day}일 {'월화수목금토일'[event.weekday()]}요일"
        else:
            label = "Event date"
            event_text = f"{WEEKDAYS[event.weekday()]}, {MONTHS[event.month - 1]} {event.day}, {event.year}"
        paragraphs.append(
            f'<p class="event-date"><span>{label}</span> '
            f'<time datetime="{event.isoformat()}">{event_text}</time></p>'
        )
    for paragraph in PARAGRAPH_BREAK.split(body):
        lines = "<br>".join(escape(line) for line in paragraph.split("\n"))
        paragraphs.append(f"<p>{lines}</p>")
    return "\n".join(paragraphs)


def _render_post(post_id, content_hash, title, body, event, posted, *, title_ko="", body_ko="", previous=""):
    posted_text = f"{MONTHS[posted.month - 1][:3]} {posted.day}, {posted.year}"
    attributes = f'class="notice-post" id="{escape(post_id)}"'
    if content_hash:
        # Kept for idempotent retries of the original create request, even after edits.
        attributes += f' data-content-hash="{escape(content_hash)}"'
    if previous:
        attributes += f' data-previous-revision="{previous}"'
    if title_ko:
        title_markup = (
            '<span class="notice-title bilingual-title">\n'
            f'  <span lang="ko">{escape(title_ko)}</span>\n'
            f'  <span lang="en">{escape(title)}</span>\n'
            '</span>'
        )
        languages = []
        for lang, text in (("ko", body_ko), ("en", body)):
            languages.append(f'<div class="notice-language" lang="{lang}">\n'
                             + indent(_paragraphs(text, event, lang), '  ') + '\n</div>')
        body_markup = '<div class="notice-body bilingual-body">\n' + indent("\n".join(languages), '  ') + '\n</div>'
    else:
        title_markup = f'<span class="notice-title">{escape(title)}</span>'
        body_markup = '<div class="notice-body">\n' + indent(_paragraphs(body, event, 'en'), '  ') + '\n</div>'
    return "\n".join([
        f'<details {attributes}>',
        '  <summary>',
        indent(title_markup, '    '),
        f'    <span class="notice-posted">Posted <time datetime="{posted.isoformat()}">{posted_text}</time></span>',
        '  </summary>',
        indent(body_markup, '  '),
        '</details>',
    ])


def _replace_board(board, html):
    mode = stat.S_IMODE(board.stat().st_mode) if board.exists() else 0o644
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=board.parent, prefix=".notice-", suffix=".tmp", delete=False
        ) as handle:
            temporary = Path(handle.name)
            handle.write(html.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        # Windows readers can briefly deny replacement even after the writing
        # process has acquired the editor lock.
        for attempt in range(10):
            try:
                os.replace(temporary, board)
                break
            except PermissionError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == 9:
                    raise
                time.sleep(.025 * (attempt + 1))
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def add_notice(title, body, event_date="", *, board_path=DEFAULT_BOARD, submission_id):
    """Prepend a notice and return its ID. Replaying the same submission is safe."""
    title = " ".join(_clean_text(title, "Title", TITLE_LIMIT).split())
    body = _clean_text(body, "Body", BODY_LIMIT)
    event = _event_day(event_date)
    if not isinstance(submission_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", submission_id):
        raise ValueError("Invalid submission ID.")
    post_id = "notice-" + sha256(submission_id.encode("ascii")).hexdigest()[:32]
    fields = [title, body, event.isoformat() if event else ""]
    content_hash = sha256(json.dumps(fields, ensure_ascii=False).encode("utf-8")).hexdigest()
    board = Path(board_path).resolve(strict=True)

    with _board_lock(board):
        source = board.read_bytes().decode("utf-8")
        marker_line = re.search(r"^([ \t]*)" + re.escape(MARKER) + r"[ \t]*(\r?\n)", source, re.MULTILINE)
        if source.count(MARKER) != 1 or marker_line is None:
            raise RuntimeError("The notice board must have exactly one insertion marker on its own line.")
        if post_id in source:
            lookup = _PostLookup(post_id, source)
            if len(lookup.matches) == 1 and lookup.matches[0].get("data-content-hash") == content_hash:
                return post_id
            if lookup.matches:
                raise ValueError("This submission ID already belongs to another notice.")
        post = _render_post(post_id, content_hash, title, body, event, date.today())
        newline = marker_line.group(2)
        addition = indent(post, marker_line.group(1)).replace("\n", newline) + newline
        index = marker_line.end()
        _replace_board(board, source[:index] + addition + source[index:])
    return post_id


def _notice_content(section):
    paragraphs = []
    event_date = ""
    for node in section:
        if node.tag != "p":
            raise RuntimeError("The notice has an unsupported body element.")
        if "event-date" in node.get("class", "").split():
            event_date = node.find("time").attrib["datetime"]
        else:
            for line_break in node.iter("br"):
                line_break.text = "\n"
            paragraphs.append("".join(node.itertext()).strip())
    return "\n\n".join(paragraphs), event_date


def _read_notice(post_id, source):
    if not isinstance(post_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", post_id):
        raise KeyError("Notice not found.")
    lookup = _PostLookup(post_id, source)
    if not lookup.matches:
        raise KeyError("Notice not found.")
    if len(lookup.matches) != 1 or lookup.start is None or lookup.end is None:
        raise RuntimeError("The notice does not have a unique, complete entry.")
    fragment = source[lookup.start:lookup.end]
    # The two board layouts use XML-compatible HTML except for the HTML void
    # element <br>. Parse only this post, leaving the surrounding source intact.
    try:
        root = ET.fromstring(re.sub(r"<br\s*>", "<br/>", fragment, flags=re.I))
        summary = root.find("summary")
        title_node = next(e for e in summary if "notice-title" in e.get("class", "").split())
        posted_node = next(e for e in summary if "notice-posted" in e.get("class", "").split())
        posted_date = date.fromisoformat(posted_node.find("time").attrib["datetime"]).isoformat()
        body_node = next(e for e in root if "notice-body" in e.get("class", "").split())
        bilingual = "bilingual-title" in title_node.get("class", "").split()
        if bilingual:
            titles = {node.attrib["lang"]: node.text for node in title_node}
            sections = {node.attrib["lang"]: node for node in body_node}
            title, title_ko = titles["en"], titles["ko"]
            body, event_date = _notice_content(sections["en"])
            body_ko, event_ko = _notice_content(sections["ko"])
            if event_date != event_ko or len(titles) != 2 or len(sections) != 2:
                raise RuntimeError("The bilingual notice has inconsistent fields.")
        else:
            title = title_node.text
            body, event_date = _notice_content(body_node)
            title_ko = body_ko = ""
        _event_day(event_date)
        if not title or not body or (bilingual and (not title_ko or not body_ko)):
            raise RuntimeError("The notice has an empty title or body.")
    except (ET.ParseError, AttributeError, KeyError, StopIteration, TypeError, ValueError) as exc:
        raise RuntimeError("The notice could not be read in its existing format.") from exc
    record = dict(id=post_id, title=title, body=body, event_date=event_date, bilingual=bilingual,
                  title_ko=title_ko, body_ko=body_ko, posted_date=posted_date,
                  revision=sha256(fragment.encode("utf-8")).hexdigest())
    return record, lookup


def get_notice(post_id, *, board_path=DEFAULT_BOARD):
    """Read both language versions, the original posting date, and the edit revision."""
    source = Path(board_path).read_bytes().decode("utf-8")
    record, _ = _read_notice(post_id, source)
    return record


_REVIEW_POST = re.compile(
    r'^(?P<indent>[ \t]*)<details class="notice-post" id="(?P<id>[A-Za-z0-9_-]{1,128})"'
    r'(?=[ >]).*?</details>(?P<eol>\r?\n|$)', re.MULTILINE | re.DOTALL,
)


def _review_post(match):
    record, lookup = _read_notice(match["id"], match[0])
    attrs = lookup.matches[0]
    previous = attrs.get("data-previous-revision", "")
    digest = attrs.get("data-content-hash", "")
    if any(value and not re.fullmatch(r"[a-f0-9]{64}", value) for value in (previous, digest)):
        raise ValueError("Unexpected notice metadata.")
    post = _render_post(record["id"], digest, record["title"], record["body"],
                        _event_day(record["event_date"]), date.fromisoformat(record["posted_date"]),
                        title_ko=record["title_ko"], body_ko=record["body_ko"], previous=previous)
    newline = "\r\n" if "\r\n" in match[0] else "\n"
    if indent(post, match["indent"]).replace("\n", newline) + match["eol"] != match[0]:
        raise ValueError("Notice markup differs from the editor format.")
    return record, attrs


def summarize_notice_changes(before, after):
    """Describe saved fields only when every change is covered by the notice editor format."""
    old_posts = {m["id"]: m for m in _REVIEW_POST.finditer(before)}
    marker = re.search(r"^([ \t]*)" + re.escape(MARKER) + r"[ \t]*(\r?\n)", after, re.MULTILINE)
    if marker is None or after.count(MARKER) != 1:
        return None
    insertion = marker.end()
    cursor = 0
    restored, reviews = [], []
    seen = set()
    labels = (("title_ko", "한글 제목"), ("title", "영문 제목"), ("event_date", "행사일"),
              ("body_ko", "한글 본문"), ("body", "영문 본문"))
    for match in _REVIEW_POST.finditer(after):
        old = old_posts.pop(match["id"], None)
        if match["id"] in seen:
            return None
        seen.add(match["id"])
        restored.extend((after[cursor:match.start()], old[0] if old else ""))
        cursor = match.end()
        if old and old[0] == match[0]:
            continue
        try:
            record, attrs = _review_post(match)
            digest = attrs.get("data-content-hash")
            if old:
                prior, old_attrs = _review_post(old)
                if (not attrs.get("data-previous-revision") or digest != old_attrs.get("data-content-hash")
                        or prior["posted_date"] != record["posted_date"] or prior["bilingual"] != record["bilingual"]
                        or old["indent"] != match["indent"] or old["eol"] != match["eol"]):
                    return None
            else:
                if (match.start() != insertion or match["indent"] != marker[1] or match["eol"] != marker[2]
                        or record["bilingual"] or not digest or not re.fullmatch(r"notice-[a-f0-9]{32}", match["id"])):
                    return None
                if not attrs.get("data-previous-revision"):
                    fields = [record[key] for key in ("title", "body", "event_date")]
                    if sha256(json.dumps(fields, ensure_ascii=False).encode("utf-8")).hexdigest() != digest:
                        return None
                insertion = match.end()
        except (KeyError, ValueError, RuntimeError):
            return None

        lines = [f"{'수정한' if old else '추가한'} 공지 · {record['title_ko'] or record['title']}"]
        for field, label in labels:
            value = record[field]
            if old:
                if value == prior[field]:
                    continue
                lines.append(label)
                diff = unified_diff(prior[field].splitlines(), value.splitlines(), n=0, lineterm="")
                lines.extend(row for row in list(diff)[2:] if not row.startswith("@@"))
            elif value:
                lines.extend((label, value))
        if len(lines) == 1:
            return None
        if not old:
            lines.append("게시일 " + record["posted_date"])
        reviews.append("\n".join(lines))
    restored.append(after[cursor:])
    return "\n\n".join(reviews) if reviews and not old_posts and "".join(restored) == before else None


def update_notice(post_id, title, body, event_date="", *, revision, title_ko="", body_ko="", board_path=DEFAULT_BOARD):
    """Save an existing post in place, or reject a conflicting edit."""
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{64}", revision):
        raise ValueError("Invalid edit revision.")
    board = Path(board_path).resolve(strict=True)
    with _board_lock(board):
        source = board.read_bytes().decode("utf-8")
        current, lookup = _read_notice(post_id, source)
        event = _event_day(event_date)
        fields = {"event_date": event.isoformat() if event else ""}
        languages = [("", title, body)]
        if current["bilingual"]:
            languages.append(("_ko", title_ko, body_ko))
        elif title_ko or body_ko:
            raise ValueError("This notice uses English fields only.")
        for suffix, name, text in languages:
            locale = "Korean" if suffix else "English"
            fields["title" + suffix] = " ".join(_clean_text(name, locale + " title", TITLE_LIMIT).split())
            paragraphs = PARAGRAPH_BREAK.split(_clean_text(text, locale + " body", BODY_LIMIT))
            fields["body" + suffix] = "\n\n".join(p.strip() for p in paragraphs)
        if all(current[key] == value for key, value in fields.items()):
            return post_id
        if revision != current["revision"]:
            raise StaleNoticeError("다른 편집에서 이 공지를 수정했습니다. 공지를 다시 열어 최신 내용을 확인해 주세요.")
        post = _render_post(post_id, lookup.matches[0].get("data-content-hash"), fields["title"], fields["body"],
                            event, date.fromisoformat(current["posted_date"]), title_ko=fields.get("title_ko", ""),
                            body_ko=fields.get("body_ko", ""), previous=revision)
        start, end = lookup.start, lookup.end
        line_prefix = source[source.rfind("\n", 0, start) + 1:start]
        indentation = line_prefix if not line_prefix.strip() else ""
        newline = "\r\n" if "\r\n" in source[start:end] else "\n"
        replacement = post.replace("\n", newline + indentation)
        _replace_board(board, source[:start] + replacement + source[end:])
    return post_id
