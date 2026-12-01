"""Review and publish saved notices and publications together to origin/main."""

from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys

from notice_board import _board_lock, summarize_notice_changes
from publication_editor import (
    CATEGORIES, ENTRY, _slots, read_publications, render_publication_add, render_publication_edit,
)


ROOT = Path(__file__).resolve().parent
NOTICES = "docs/notices.html"
PUBLICATIONS = "docs/archive/publications.html"
MANAGED = (NOTICES, PUBLICATIONS)
# Keep the original ref so unfinished commits made by the paper-only tool can be retried.
PENDING = "refs/rsc/pending-publications"
REVIEW_FIELDS = {
    "title": "Title", "authors": "Authors", "venue": "게재·발표 정보", "support": "Support", "url": "URL",
}
REMOTE_GUIDANCE = (
    "로컬과 GitHub의 커밋이 다릅니다. GitHub Desktop에서 History와 Fetch origin을 "
    "확인하세요. 원격 변경을 받아 검토하고, 기존 미전송 커밋은 내용을 확인한 뒤 "
    "별도로 게시하세요. 그런 다음 이 도구를 다시 실행하세요."
)


def git(*args, keep_newlines=False):
    output = subprocess.run(
        ["git", "--no-pager", *args], cwd=ROOT, check=True,
        stdout=subprocess.PIPE, encoding="utf-8", errors="replace",
    ).stdout
    return output if keep_newlines else output.rstrip("\r\n")


def check_workspace():
    git_dir = Path(git("rev-parse", "--absolute-git-dir"))
    operations = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply", "rebase-merge", "sequencer")
    if any((git_dir / operation).exists() for operation in operations):
        raise ValueError("진행 중인 Git 작업이 있습니다. git status를 확인하고 현재 작업을 마친 뒤 게시하세요.")
    if git("branch", "--show-current") != "main":
        raise ValueError("GitHub Desktop에서 운영 저장소의 main 브랜치를 선택하세요.")
    if git("ls-files", "--unmerged"):
        raise ValueError("충돌 표시가 있는 파일을 먼저 확인하고 병합을 마치세요.")


def verify_commit(parent, commit, pages):
    paths = git("diff", "--name-only", "-z", parent, commit).split("\0")[:-1]
    if (not pages or set(paths) != set(pages)
            or git("rev-list", "--parents", "-n", "1", commit).split() != [commit, parent]):
        raise ValueError(REMOTE_GUIDANCE)


def changes(*revisions):
    patches = {}
    for page in MANAGED:
        patch = git("diff", "--no-color", "--no-ext-diff", "--no-textconv", *revisions, "--", page)
        if patch:
            patches[page] = patch
    return patches


def summarize_changes(before, after):
    """Show field-level changes only if they explain the complete diff."""
    try:
        old_by_id = {paper.id: paper for paper in read_publications(before)}
        papers = read_publications(after)
        insert_at = {key: slot.start("entries") for key, slot in _slots(after).items()}
    except (KeyError, RuntimeError, ValueError):
        return None

    additions, edits, restored = [], [], []
    cursor = 0
    for paper in papers:
        article = after[paper.start:paper.end]
        old = old_by_id.pop(paper.id, None)
        original = before[old.start:old.end] if old else ""
        restored.extend((after[cursor:paper.start], original))
        cursor = paper.end
        if original == article:
            continue
        fields = {key: getattr(paper, key) for key in REVIEW_FIELDS}
        lines = [f"[{CATEGORIES[paper.category]}] {paper.number}. {paper.title}"]
        try:
            if old is None:
                entry = ENTRY.fullmatch(article)
                if not entry or paper.start != insert_at[paper.category]:
                    return None
                expected = render_publication_add(paper.id, paper.number, paper.category,
                                                  **fields, submission_digest=entry["submission"])
                insert_at[paper.category] = paper.end
                lines.extend(f"  {REVIEW_FIELDS[key]}: {value}" for key, value in fields.items()
                             if value and key != "title")
                additions.append("\n".join(lines))
            else:
                if old.category != paper.category or old.number != paper.number:
                    return None
                expected = render_publication_edit(before, old, **fields)
                for key, value in fields.items():
                    previous = getattr(old, key)
                    if previous != value:
                        lines.append(f"  {REVIEW_FIELDS[key]}: {previous or '(비어 있음)'} → {value or '(비어 있음)'}")
                if len(lines) == 1:
                    return None
                edits.append("\n".join(lines))
        except (RuntimeError, ValueError):
            return None
        if article != expected:
            return None

    restored.append(after[cursor:])
    if old_by_id or "".join(restored) != before:
        return None
    groups = [f"{label} 논문 {len(items)}건\n\n" + "\n\n".join(items)
              for label, items in (("추가한", additions), ("수정한", edits)) if items]
    return "\n\n".join(groups) or None


@dataclass(frozen=True)
class PublishPlan:
    head: str
    remote: str
    patches: tuple[tuple[str, str], ...]
    review: str

    @property
    def retry(self):
        return self.head != self.remote


def fetch_remote_head():
    git("fetch", "--no-tags", "origin", "refs/heads/main")
    return git("rev-parse", "FETCH_HEAD")


def prepare_publish():
    """Snapshot the managed changes and render their review without publishing."""
    if Path(git("rev-parse", "--show-toplevel")).resolve() != ROOT:
        raise ValueError("GitHub에서 복제한 운영 저장소 폴더의 홈페이지 게시.cmd를 실행하세요.")
    check_workspace()
    remote = fetch_remote_head()
    review = []
    with _board_lock(ROOT / NOTICES):
        head = git("rev-parse", "HEAD")
        pending = git("for-each-ref", "--format=%(objectname)", PENDING)
        if head != remote:
            if head != pending:
                raise ValueError(REMOTE_GUIDANCE)
            patches = changes(remote, head)
            verify_commit(remote, head, patches)
            review.append("지난번 미전송 커밋을 다시 게시합니다. 이후 로컬 편집은 다음 실행에서 게시할 수 있습니다.")
        else:
            if pending:
                git("update-ref", "-d", PENDING, pending)
            patches = changes(head)
            if not patches:
                return None

        for page, patch in patches.items():
            if head == remote and not (ROOT / page).is_file():
                raise ValueError(f"게시할 파일을 찾을 수 없습니다. GitHub Desktop에서 {page}의 상태를 확인하세요.")
            before = git("show", f"{remote}:{page}", keep_newlines=True)
            after = (git("show", f"{head}:{page}", keep_newlines=True) if head != remote
                     else (ROOT / page).read_text(encoding="utf-8"))
            summarize = summarize_notice_changes if page == NOTICES else summarize_changes
            review.append(f"게시할 파일: {page}\n{summarize(before, after) or patch}")
    return PublishPlan(head, remote, tuple(patches.items()), "\n\n".join(review))


def publish_reviewed(plan):
    """Recheck a confirmed snapshot, commit its files and return the pushed commit ID."""
    if fetch_remote_head() != plan.remote:
        raise ValueError("확인하는 동안 GitHub의 main이 변경되었습니다. 변경 사항을 다시 검토하세요.")
    with _board_lock(ROOT / NOTICES):
        check_workspace()
        if git("rev-parse", "HEAD") != plan.head:
            raise ValueError("확인하는 동안 main이 변경되었습니다. 다시 실행해 변경 내용을 확인하세요.")
        patches = dict(plan.patches)
        commit = plan.head
        if plan.retry:
            if git("for-each-ref", "--format=%(objectname)", PENDING) != commit:
                raise ValueError(REMOTE_GUIDANCE)
            verify_commit(plan.remote, commit, patches)
        else:
            if changes(plan.head) != patches:
                raise ValueError("확인하는 동안 공지·논문 파일이 변경되었습니다. 다시 실행해 검토하세요.")
            kinds = ["notices" if page == NOTICES else "publications" for page in patches]
            git("commit", "--only", "-m", "Update lab " + " and ".join(kinds), "--", *patches)
            commit = git("rev-parse", "HEAD")
            verify_commit(plan.head, commit, patches)
            if changes(plan.head, commit) != patches:
                raise ValueError("커밋 내용이 검토한 변경과 다릅니다. GitHub Desktop의 History를 확인하세요.")
            git("update-ref", PENDING, commit)

    try:
        git("push", "--no-follow-tags", "origin", f"{commit}:refs/heads/main")
    except subprocess.CalledProcessError:
        raise ValueError(
            "전송하지 못했습니다. 인터넷 연결과 GitHub 로그인 및 쓰기 권한을 확인하고 "
            "다시 실행하세요. 원격 변경이 있으면 GitHub Desktop에서 먼저 확인하세요."
        ) from None
    with _board_lock(ROOT / NOTICES):
        if git("for-each-ref", "--format=%(objectname)", PENDING) == commit:
            git("update-ref", "-d", PENDING, commit)
    return commit


def publish():
    print("GitHub의 main 브랜치를 확인합니다.", flush=True)
    plan = prepare_publish()
    if plan is None:
        print("게시할 공지·논문 변경이 없습니다.")
        return
    print(f"\n{plan.review}\n\n대상: origin/main")
    if input("이 변경을 GitHub에 게시할까요? [y/N] ").strip().lower() not in {"y", "yes"}:
        print("게시를 취소했습니다.")
        return
    print("검토한 변경을 GitHub로 전송합니다.", flush=True)
    publish_reviewed(plan)
    print("GitHub에 커밋을 전송했습니다. Pages 배포 후 다음 주소에서 확인하세요.")
    print("배포 진행 상황  https://github.com/hanyang-rsc-lab/hanyang-rsc-lab.github.io/actions")
    for page, _ in plan.patches:
        print("https://hanyang-rsc-lab.github.io/" + page.removeprefix("docs/"))


if __name__ == "__main__":
    try:
        publish()
    except (KeyboardInterrupt, EOFError):
        sys.exit("게시 작업이 중단되었습니다. 다시 실행해 상태를 확인하세요.")
    except FileNotFoundError:
        sys.exit("Git을 실행할 수 없습니다. Git for Windows 설치를 확인하세요.")
    except subprocess.CalledProcessError:
        sys.exit("Git 명령에 실패했습니다. 위 메시지를 확인한 뒤 다시 실행하세요.")
    except ValueError as exc:
        sys.exit(str(exc))
