"""Open the local research lab website without publishing it."""

import argparse
from functools import partial
from html import escape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import secrets
from urllib.parse import parse_qs, urlsplit
import webbrowser

from notice_board import StaleNoticeError, add_notice, get_notice, update_notice
from publish_web import PUBLISH_PATH, show_publish_review, submit_publish_review
from publication_editor import (
    CATEGORIES, StalePublicationError, add_publication, category_options,
    read_publications, update_publication,
)


ROOT = Path(__file__).resolve().parent
EDITOR_PATH = "/manage-notices/"
MANAGE_PATH = "/manage/"
PUBLICATION_PATH = "/manage-publications/"
EDIT_NOTICE = re.compile(r"/manage-notices/([a-zA-Z0-9_-]{1,128})/")
EDIT_PUBLICATION = re.compile(r"/manage-publications/([a-zA-Z0-9_-]{1,128})/")
MAX_FORM_BYTES = 512 * 1024
NOTICE_FORM = {"csrf_token", "submission_id", "title", "body", "event_date"}
PUBLICATION_FORM = {"csrf_token", "submission_id", "category", "title", "authors", "venue", "url", "support"}
PUBLICATION_EDIT_FORM = (PUBLICATION_FORM - {"submission_id", "category"}) | {"revision"}
PUBLISH_HINT = f'<a lang="ko" href="{PUBLISH_PATH}">변경사항 게시</a>'


def render_editor(template, values):
    def replace(match):
        key = match[1]
        return values[key] if key == "CATEGORY_OPTIONS" else escape(values[key], quote=True)

    return re.sub(r"\{\{([A-Z_]+)\}\}", replace, template)


def notice_list_for_editor(markup):
    tools = (f'<a lang="ko" href="{MANAGE_PATH}">관리 메뉴</a> '
             f'<a class="notice-compose-link" href="{EDITOR_PATH}">New notice</a> {PUBLISH_HINT}')
    markup = markup.replace("<!-- notice-admin-tools -->", tools, 1)
    # Each managed notice uses a stable ID on its details element.
    return re.sub(
        r'(<details class="notice-post" id="([a-zA-Z0-9_-]+)"[^>]*>\s*<summary>.*?</summary>)',
        lambda m: m[1] + f'<p><a href="{EDITOR_PATH}{m[2]}/">Edit notice</a></p>',
        markup, flags=re.S,
    )


def publication_list_for_editor(markup):
    parts = []
    offset = 0
    for paper in read_publications(markup):
        article = markup[paper.start:paper.end]
        paper_id = escape(paper.id, quote=True)
        opening, _, body = article.partition(">")
        if " id=" not in opening:
            opening += f' id="{paper_id}"'
        link = (f'<p lang="ko"><a href="{PUBLICATION_PATH}{paper_id}/" '
                f'aria-label="논문 수정 · {escape(paper.title, quote=True)}">논문 수정</a></p>')
        parts.extend((markup[offset:paper.start], opening, ">", body.removesuffix("</article>"),
                      link, "</article>"))
        offset = paper.end
    parts.append(markup[offset:])
    tools = (f'<p lang="ko"><a href="{MANAGE_PATH}">관리 메뉴</a> · '
             f'<a href="{PUBLICATION_PATH}">논문 추가</a> · {PUBLISH_HINT}</p>')
    return "".join(parts).replace("<!-- publication-admin-tools -->", tools, 1)


class NoticeManager(SimpleHTTPRequestHandler):
    """The opt-in, loopback-only editing mode of the ordinary site preview."""

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def local_host(self):
        return f"127.0.0.1:{self.server.server_port}"

    def send_html(self, markup, status=200, *, head_only=False):
        data = markup.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        if not head_only:
            self.wfile.write(data)

    def editor(self, path, fields=None, error="", status=200, *, notice=None, publication=None, head_only=False):
        fields = fields or {}
        values = {
            "ACTION": path,
            "TOKEN": self.server.csrf_token,
            "SUBMISSION_ID": fields.get("submission_id") or secrets.token_hex(16),
            "TITLE": fields.get("title", ""),
            "ERROR": error,
        }
        if path == PUBLICATION_PATH or publication:
            template = (ROOT / "publication_editor.html").read_text(encoding="utf-8")
            omit = "add" if publication else "edit"
            template = re.sub(rf"<!-- {omit}-fields-start -->.*?<!-- {omit}-fields-end -->", "", template, flags=re.S)
            values.update(
                HEADING="논문 수정" if publication else "논문 추가",
                INTRO=(f"{CATEGORIES[publication.category]} · {publication.number}번" if publication else
                       "저장하면 이 작업 폴더의 논문 목록에서 선택한 분류의 맨 위에 표시됩니다."),
                BACK="/archive/publications.html" + (f"#{publication.id}" if publication else ""),
                SUBMIT_LABEL="수정 저장" if publication else "논문 추가",
                CATEGORY_OPTIONS=category_options(fields.get("category", "international-journals")),
                REVISION=fields.get("revision", ""), AUTHORS=fields.get("authors", ""),
                VENUE=fields.get("venue", ""), URL=fields.get("url", ""), SUPPORT=fields.get("support", ""),
                URL_TYPE="text" if publication else "url",
            )
        else:
            template = (ROOT / "notice_editor.html").read_text(encoding="utf-8")
            for group, show in (("edit", notice), ("korean", notice and notice["bilingual"])):
                if not show:
                    template = re.sub(rf"<!-- {group}-fields-start -->.*?<!-- {group}-fields-end -->", "", template, flags=re.S)
            values.update(
                HEADING="공지 수정" if notice else "새 공지 작성",
                SUBMIT_LABEL="수정 저장" if notice else "공지 추가",
                BODY=fields.get("body", ""), EVENT_DATE=fields.get("event_date", ""),
                TITLE_KO=fields.get("title_ko", ""), BODY_KO=fields.get("body_ko", ""), REVISION=fields.get("revision", ""),
            )
        self.send_html(render_editor(template, values), status, head_only=head_only)

    def load_notice(self, post_id):
        return get_notice(post_id, board_path=Path(self.directory) / "notices.html")

    def load_publication(self, paper_id):
        markup = (Path(self.directory) / "archive/publications.html").read_text(encoding="utf-8")
        for paper in read_publications(markup):
            if paper.id == paper_id:
                return paper
        raise KeyError(paper_id)

    def manager_page(self, *, head_only=False):
        if self.headers.get("Host") != self.local_host():
            self.send_error(403)
            return True
        request_url = urlsplit(self.path)
        path = request_url.path
        if path == PUBLISH_PATH:
            show_publish_review(self, head_only=head_only)
            return True
        if path == MANAGE_PATH:
            self.send_html((ROOT / "manage_home.html").read_text(encoding="utf-8"), head_only=head_only)
            return True
        if path == "/manage/guide/":
            guide = (ROOT / "운영가이드.html").read_text(encoding="utf-8")
            # The standalone guide sits beside docs/; the preview serves docs/ at /.
            self.send_html(guide.replace('url("docs/assets/', 'url("/assets/'), head_only=head_only)
            return True
        if path in (EDITOR_PATH, PUBLICATION_PATH):
            fields = {}
            if path == PUBLICATION_PATH:
                categories = parse_qs(request_url.query, keep_blank_values=True).get("category", [])
                if len(categories) == 1 and categories[0] in CATEGORIES:
                    fields["category"] = categories[0]
            self.editor(path, fields, head_only=head_only)
            return True
        if match := EDIT_PUBLICATION.fullmatch(path):
            try:
                publication = self.load_publication(match[1])
            except KeyError:
                self.send_error(404)
                return True
            except (OSError, RuntimeError):
                self.send_error(503)
                return True
            fields = {key: getattr(publication, key) for key in PUBLICATION_EDIT_FORM - {"csrf_token"}}
            self.editor(path, fields, publication=publication, head_only=head_only)
            return True
        if match := EDIT_NOTICE.fullmatch(path):
            try:
                notice = self.load_notice(match[1])
            except KeyError:
                self.send_error(404)
                return True
            self.editor(path, notice, notice=notice, head_only=head_only)
            return True
        if path == "/notices.html":
            markup = (Path(self.directory) / "notices.html").read_text(encoding="utf-8")
            self.send_html(notice_list_for_editor(markup), head_only=head_only)
            return True
        if path == "/archive/publications.html":
            markup = (Path(self.directory) / "archive/publications.html").read_text(encoding="utf-8")
            self.send_html(publication_list_for_editor(markup), head_only=head_only)
            return True
        return False

    def do_GET(self):
        if not self.manager_page():
            super().do_GET()

    def do_HEAD(self):
        if not self.manager_page(head_only=True):
            super().do_HEAD()

    def do_POST(self):
        path = urlsplit(self.path).path
        if path == PUBLISH_PATH:
            return submit_publish_review(self)
        edit = EDIT_NOTICE.fullmatch(path)
        edit_paper = EDIT_PUBLICATION.fullmatch(path)
        if path not in (EDITOR_PATH, PUBLICATION_PATH) and not (edit or edit_paper):
            return self.send_error(404)
        host = self.local_host()
        if self.headers.get("Host") != host or self.headers.get("Origin", f"http://{host}") != f"http://{host}":
            return self.send_error(403)
        if self.headers.get_content_type() != "application/x-www-form-urlencoded":
            return self.send_error(415)
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self.send_error(400)
        if not 0 < length <= MAX_FORM_BYTES:
            return self.send_error(413)
        try:
            pairs = parse_qs(self.rfile.read(length).decode(), keep_blank_values=True,
                             strict_parsing=True, errors="strict", max_num_fields=8)
        except ValueError:
            return self.send_error(400)
        if "csrf_token" not in pairs or any(len(v) != 1 for v in pairs.values()):
            return self.send_error(400)
        fields = {key: items[0] for key, items in pairs.items()}
        if not secrets.compare_digest(fields["csrf_token"].encode(), self.server.csrf_token.encode()):
            return self.send_error(403)
        if path == PUBLICATION_PATH:
            fields.setdefault("support", "")  # Forms opened before the funding field was added.
        notice = publication = None
        expected = PUBLICATION_FORM if path == PUBLICATION_PATH else NOTICE_FORM
        docs = Path(self.directory)
        try:
            if edit:
                notice = self.load_notice(edit[1])
                expected = NOTICE_FORM | {"revision"}
                if notice["bilingual"]:
                    expected |= {"title_ko", "body_ko"}
            elif edit_paper:
                publication = self.load_publication(edit_paper[1])
                expected = PUBLICATION_EDIT_FORM
            if set(fields) != expected:
                return self.send_error(400)
            if edit_paper:
                entry = update_publication(edit_paper[1], fields["revision"], fields["title"], fields["authors"],
                                           fields["venue"], fields["url"], support=fields["support"],
                                           board_path=docs / "archive/publications.html")
                location = f"/archive/publications.html#{entry}"
            elif path == PUBLICATION_PATH:
                entry = add_publication(fields["category"], fields["title"], fields["authors"], fields["venue"],
                                        fields["url"], support=fields["support"], submission_id=fields["submission_id"],
                                        board_path=docs / "archive/publications.html")
                location = f"/archive/publications.html#{entry}"
            elif edit:
                entry = update_notice(edit[1], fields["title"], fields["body"], fields["event_date"],
                                      revision=fields["revision"], title_ko=fields.get("title_ko", ""),
                                      body_ko=fields.get("body_ko", ""), board_path=docs / "notices.html")
                location = f"/notices.html#{entry}"
            else:
                entry = add_notice(fields["title"], fields["body"], fields["event_date"],
                                   board_path=docs / "notices.html", submission_id=fields["submission_id"])
                location = f"/notices.html#{entry}"
        except KeyError:
            return self.send_error(404)
        except StalePublicationError:
            return self.editor(path, fields, "다른 수정이 먼저 저장되었습니다. 입력한 내용을 복사한 뒤 목록에서 이 논문을 다시 열어 주세요.",
                               409, publication=publication)
        except StaleNoticeError:
            return self.editor(path, fields, "다른 수정이 먼저 저장되었습니다. 입력한 내용을 복사한 뒤 공지 목록에서 최신 글을 다시 열어 주세요.", 409, notice=notice)
        except ValueError as exc:
            return self.editor(path, fields, str(exc), 422, notice=notice, publication=publication)
        except (OSError, RuntimeError):
            if edit_paper and publication is None:
                return self.send_error(503)
            return self.editor(path, fields, "파일에 저장할 수 없습니다. 잠시 후 다시 시도해 주세요.", 503,
                               notice=notice, publication=publication)
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--manage-notices", action="store_true", help="Open the local notice editor")
    parser.add_argument("--manage", action="store_true", help="Open the local site management menu")
    args = parser.parse_args()
    handler_class = NoticeManager if args.manage_notices or args.manage else SimpleHTTPRequestHandler
    handler = partial(handler_class, directory=str(ROOT / "docs"))
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        start_path = EDITOR_PATH if args.manage_notices else "/"
        if args.manage:
            start_path = MANAGE_PATH
        if args.manage or args.manage_notices:
            server.csrf_token = secrets.token_urlsafe(32)
        url = f"http://127.0.0.1:{server.server_port}{start_path}"
        print(f"RSC Lab. local preview: {url}\nCtrl+C to close.", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
