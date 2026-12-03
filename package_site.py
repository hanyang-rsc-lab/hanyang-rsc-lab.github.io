"""Build rsc-github-ready.zip in the directory containing this project."""

from collections import deque
from html.parser import HTMLParser
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import stat
import tempfile
import unicodedata
from urllib.parse import unquote, urlsplit
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo


OPERATIONS = (
    "README.md", "운영가이드.html", ".gitignore", "홈페이지 관리.cmd", "홈페이지 게시.cmd",
    "preview.py", "manage_home.html", "notice_board.py", "notice_editor.html",
    "publication_editor.py", "publication_editor.html", "publish_papers.py", "publish_web.py", "package_site.py",
)
PUBLIC_PAGES = (
    "docs/index.html", "docs/member.html", "docs/archive/publications.html",
    "docs/archive/alumni.html", "docs/notices.html",
    "docs/google2c14b93fe8e4f099.html",
)
PUBLIC_EXCEPTIONS = {"docs/.nojekyll", "docs/assets/fonts/OFL.txt", "docs/robots.txt", "docs/sitemap.xml"}
PUBLIC_SUFFIXES = {".html", ".css", ".js", ".jpg", ".png", ".webp", ".pdf", ".woff2"}
CSS_URL = re.compile(r"""\burl\(\s*["']?([^)"']+?)["']?\s*\)""", re.IGNORECASE)


class _PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        self.urls.extend(value for key, value in attrs if key in ("href", "src") and value)


def _public_links(name, data):
    suffix = PurePosixPath(name).suffix.lower()
    if suffix == ".html":
        parser = _PageLinks()
        parser.feed(data.decode("utf-8"))
        parser.close()
        urls = parser.urls
    elif suffix == ".css":
        urls = CSS_URL.findall(data.decode("utf-8"))
    else:
        return
    for url in urls:
        link = urlsplit(url)
        if link.scheme or link.netloc or not link.path:
            continue
        path = unquote(link.path)
        if "\\" in path or ":" in path or "\0" in path:
            raise ValueError(f"Invalid local link in {name}: {url}")
        if path.endswith("/"):
            path += "index.html"
        if path.startswith("/"):
            candidate = posixpath.join("docs", path.lstrip("/"))
        else:
            candidate = posixpath.join(posixpath.dirname(name), path)
        candidate = posixpath.normpath(candidate)
        parts = PurePosixPath(candidate).parts
        if not parts or parts[0] != "docs":
            raise ValueError(f"Link outside the published site in {name}: {url}")
        if candidate not in PUBLIC_EXCEPTIONS:
            excluded = any(p.startswith(".") or p.casefold() in {"backup", "__pycache__"} for p in parts)
            if excluded or PurePosixPath(candidate).suffix.lower() not in PUBLIC_SUFFIXES:
                raise ValueError(f"Unsupported public file linked by {name}: {url}")
        yield candidate


def _checked_stat(path):
    status = path.lstat()
    # A Windows junction is a directory reparse point rather than a symlink.
    if stat.S_ISLNK(status.st_mode) or getattr(status, "st_reparse_tag", 0) == 0xA0000003:
        raise ValueError(f"Symbolic link or junction in package source: {path}")
    return status


def _read_regular(project, name):
    path = project
    for part in PurePosixPath(name).parts:
        path = path / part
        status = _checked_stat(path)
    if not stat.S_ISREG(status.st_mode):
        raise ValueError(f"Expected a regular file: {path}")
    return path.read_bytes()


def _write_package(project, output):
    pending = deque((*OPERATIONS, *PUBLIC_PAGES, *sorted(PUBLIC_EXCEPTIONS)))
    included = {}
    with ZipFile(output, "w") as archive:
        while pending:
            name = pending.popleft()
            key = unicodedata.normalize("NFC", name).casefold()
            if key in included:
                if included[key] != name:
                    raise ValueError(f"Conflicting archive names: {included[key]} and {name}")
                continue
            data = _read_regular(project, name)
            included[key] = name
            # Stable metadata makes the same sources produce the same ZIP across runs.
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            entry.compress_type = ZIP_DEFLATED
            archive.writestr(entry, data)
            if name.startswith("docs/"):
                pending.extend(_public_links(name, data))
    with ZipFile(output) as archive:
        if archive.namelist() != list(included.values()) or archive.testzip() is not None:
            raise BadZipFile("The package failed verification.")
    return len(included)


def build_package(project):
    project = Path(project).absolute()
    if not stat.S_ISDIR(_checked_stat(project).st_mode):
        raise ValueError(f"Expected a project directory: {project}")
    destination = project.parent / "rsc-github-ready.zip"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".rsc-package-", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
        count = _write_package(project, temporary)
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return destination, count


if __name__ == "__main__":
    try:
        destination, count = build_package(Path(__file__).parent)
    except (OSError, ValueError, BadZipFile) as exc:
        raise SystemExit(f"Could not build the site ZIP: {exc}") from None
    print(f"{destination} ({count} files)")
