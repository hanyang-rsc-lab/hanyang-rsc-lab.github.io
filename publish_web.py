"""Review and confirm a GitHub publication in the local management session."""

from html import escape
import secrets
import subprocess
from urllib.parse import parse_qs

from publish_papers import prepare_publish, publish_reviewed


PUBLISH_PATH = "/manage/publish/"


def _page(handler, content, status=200, *, head_only=False):
    handler.send_html(f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>변경사항 게시 | RSC Lab.</title><link rel="stylesheet" href="/styles.css">
<style>
main {{ max-width: 48rem; width: 90%; margin: 3rem auto; }}
h1 {{ margin: 1rem 0; font-size: clamp(1.9rem, 5vw, 3rem); }}
pre {{ white-space: pre-wrap; overflow-wrap: anywhere; padding: 1rem; border: 1px solid var(--line); font: inherit; }}
button {{ background: var(--accent); color: white; padding: .7rem 1.2rem; border: 0; border-radius: .3rem; font: inherit; cursor: pointer; }}
</style></head><body><main><a href="/manage/">← 관리 메뉴</a><h1>변경사항 게시</h1>
{content}</main></body></html>""", status, head_only=head_only)


def _error(handler, exc, *, head_only=False):
    if isinstance(exc, FileNotFoundError):
        message = "Git과 운영 저장소 파일을 찾을 수 있는지 확인하세요."
    elif isinstance(exc, subprocess.CalledProcessError):
        message = "Git 명령을 완료하지 못했습니다. 인터넷 연결, GitHub 로그인과 관리 명령창의 메시지를 확인하세요."
    else:
        message = str(exc)
    _page(handler, f'<p role="alert">{escape(message)}</p><a href="{PUBLISH_PATH}">변경사항 다시 확인</a>',
          409 if isinstance(exc, ValueError) else 503, head_only=head_only)


def show_publish_review(handler, *, head_only=False):
    try:
        plan = prepare_publish()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        return _error(handler, exc, head_only=head_only)
    if plan is None:
        handler.server.publish_review = None
        return _page(handler, "<p>게시할 공지·논문 변경이 없습니다.</p>", head_only=head_only)

    # The browser gets a token. The exact Git snapshot stays in this local server.
    previous = getattr(handler.server, "publish_review", None)
    if previous is None or previous[1] != plan:
        previous = (secrets.token_urlsafe(24), plan)
        handler.server.publish_review = previous
    _page(handler, f"""<p>연구실 GitHub 저장소의 <code>main</code>에 올릴 내용입니다.</p>
<pre>{escape(plan.review)}</pre><form method="post" action="{PUBLISH_PATH}">
<input type="hidden" name="csrf_token" value="{escape(handler.server.csrf_token, quote=True)}">
<input type="hidden" name="review_id" value="{previous[0]}">
<button type="submit">GitHub에 게시</button></form>""", head_only=head_only)


def submit_publish_review(handler):
    host = handler.local_host()
    if handler.headers.get("Host") != host or handler.headers.get("Origin", f"http://{host}") != f"http://{host}":
        return handler.send_error(403)
    if handler.headers.get_content_type() != "application/x-www-form-urlencoded":
        return handler.send_error(415)
    try:
        length = int(handler.headers.get("Content-Length", ""))
        if not 0 < length <= 1024:
            return handler.send_error(413)
        fields = parse_qs(handler.rfile.read(length).decode("ascii"), strict_parsing=True,
                          max_num_fields=2, keep_blank_values=True)
        if set(fields) != {"csrf_token", "review_id"} or any(len(values) != 1 for values in fields.values()):
            return handler.send_error(400)
    except ValueError:
        return handler.send_error(400)
    if not secrets.compare_digest(fields["csrf_token"][0].encode(), handler.server.csrf_token.encode()):
        return handler.send_error(403)
    reviewed = getattr(handler.server, "publish_review", None)
    if reviewed is None or not secrets.compare_digest(fields["review_id"][0].encode(), reviewed[0].encode()):
        return _error(handler, ValueError("게시할 변경사항을 다시 확인해 주세요."))
    try:
        commit = publish_reviewed(reviewed[1])
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        return _error(handler, exc)
    repository = "https://github.com/hanyang-rsc-lab/hanyang-rsc-lab.github.io"
    _page(handler, f'<p>GitHub에 게시했습니다. 커밋 <a href="{repository}/commit/{commit}">{commit[:7]}</a></p>'
          f'<p>GitHub Pages 배포가 끝나면 홈페이지에 반영됩니다. <a href="{repository}/actions">배포 상태 확인</a></p>')
