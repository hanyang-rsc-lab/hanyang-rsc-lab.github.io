# RSC Lab. 홈페이지 관리

[HTML 운영 가이드](운영가이드.html)에서 사이트 구성, 역할별 작업, 파일 위치, 백업·복구와 인계 절차를 볼 수 있습니다. 내려받은 HTML 파일은 브라우저에서 직접 열 수 있습니다.

논문과 공지는 Windows PC에 복제한 운영 저장소에서 `홈페이지 관리.cmd`를 열어 수정합니다. **관리 화면에서 저장하면 그 PC의 파일이 바뀝니다.** 미리보기로 확인한 뒤 변경을 커밋하고 `main`에 푸시하면 GitHub Pages가 `docs/`를 게시합니다.

[연구실 홈페이지](https://hanyang-rsc-lab.github.io/) · [운영 저장소](https://github.com/hanyang-rsc-lab/hanyang-rsc-lab.github.io) · [배포 진행 상황](https://github.com/hanyang-rsc-lab/hanyang-rsc-lab.github.io/actions)

## PC에서 논문과 공지 관리하기

1. **처음 쓰는 PC**에서는 터미널에서 `python --version`을 실행해 Python 3 버전을 확인합니다. 작업 PC에서 확인한 버전은 `Python 3.12.6`입니다. 관리 도구는 Python 표준 라이브러리만 사용합니다.
2. 매번 편집을 시작하기 전에 GitHub Desktop에서 연구실 저장소와 `main` 브랜치를 선택합니다. **Fetch origin**을 누르고, **Pull origin**이 나타나면 눌러 다른 관리자의 변경을 받습니다.
3. 탐색기에서 이 프로젝트의 **홈페이지 관리.cmd**를 두 번 클릭합니다. 열린 브라우저의 관리자 메뉴(`/manage/`)에서 아래 작업을 선택합니다. 작업하는 동안 명령 창을 열어 둡니다.

| 하려는 일 | 관리자 메뉴에서 할 일 | 저장되는 파일 |
| --- | --- | --- |
| 준비·투고 중인 논문 추가 | **Work in Progress 추가** → 제목·저자 입력 → 목표 학술지와 투고 상태가 있으면 입력 → **논문 추가** | `docs/archive/publications.html` |
| 국제 저널 게재 논문 추가 | **International Journals 추가** → 제목·저자 입력 → 학술지명·연도·권(호)·쪽수 또는 논문번호 입력 → DOI가 있으면 `https://doi.org/…` 전체 주소 입력 → **논문 추가** | `docs/archive/publications.html` |
| 기존 논문 수정 | **기존 논문 수정** → 제목 검색 → 해당 항목의 **논문 수정** → 필요한 항목을 고친 뒤 **수정 저장** | `docs/archive/publications.html` |
| 새 공지 작성 | **새 공지 작성** → 제목·본문 입력 → 행사일이 있는 경우 날짜 선택 → 저장 | `docs/notices.html` |
| 기존 공지 수정 | **기존 공지 수정** → 목록에서 제목을 눌러 글을 펼침 → **Edit notice** → 수정 후 저장. 한영 퇴임식 공지는 한 폼에서 두 언어의 제목·본문과 공통 행사일을 수정 | `docs/notices.html` |

두 논문 분류 모두 제목과 저자가 필수입니다. 저자는 원문 순서대로 입력합니다. **연구비 지원**은 선택 항목으로, 입력하면 공개 논문 상세 정보의 **Support**에 표시됩니다. 국내 저널이나 학회 발표는 **논문 실적 추가**에서 분류를 선택합니다.

저장 후 이 PC의 **Publications**에서 논문 분류, 서지정보, 원문 링크를 확인합니다. 공지는 **Notices**에서 제목을 펼쳐 본문과 행사일을 확인합니다.

공개하려면 관리 메뉴나 미리보기에서 **변경사항 게시**를 누릅니다. 저장한 논문과 공지의 변경 내역을 함께 검토한 뒤 **GitHub에 게시**를 누르면 변경된 게시판 파일을 한 번에 커밋하고 `origin/main`에 푸시합니다. GitHub Pages 배포가 끝나면 공개 홈페이지에서 확인합니다. [공개 공지 목록](https://hanyang-rsc-lab.github.io/notices.html) · [공개 논문 목록](https://hanyang-rsc-lab.github.io/archive/publications.html) · [배포 진행 상황](https://github.com/hanyang-rsc-lab/hanyang-rsc-lab.github.io/actions)

관리 화면을 닫았다면 같은 폴더의 **홈페이지 게시.cmd**를 두 번 클릭해 저장한 변경 내역을 확인하고 `y`와 Enter를 눌러 게시할 수 있습니다.

수정 중 다른 관리자가 같은 공지를 저장했다는 메시지가 나오면 해당 공지를 다시 열어 최신 내용에 변경을 적용합니다.

## 검토와 테스트

- **홈페이지 미리보기**는 관리 메뉴에서 엽니다. `127.0.0.1`은 브라우저를 실행한 기기 자신을 가리킵니다. 원격 데스크톱으로 작업 PC에 접속했다면 그 안의 브라우저에서 확인합니다. 휴대전화로 함께 검토할 때는 작업 PC 화면을 공유하거나 대화에 제공된 모바일 미리보기를 엽니다.
- **글쓰기 연습**은 프로젝트를 별도 폴더에 복사하고 그 복사본의 `홈페이지 관리.cmd`에서 합니다. 복사할 범위는 아래 운영 파일 목록과 같습니다. 대화 안의 미리보기에서 **Add to preview**로 추가한 글은 그 미리보기에서만 보입니다.

## 연구실 이름으로 처음 게시하기

1. 연구실 **GitHub Organization**을 만들고 저장소의 소유자로 연구실 조직을 선택합니다. 교수님과 연구실 홈페이지 담당자 등 두 사람에게 **Owner** 역할을 두고, 각자 본인의 GitHub 계정으로 로그인합니다. 일반 편집 담당자에게는 저장소 쓰기 권한을 줄 수 있습니다. [GitHub의 조직 소유권 유지 안내](https://docs.github.com/en/organizations/managing-peoples-access-to-your-organization-with-roles/maintaining-ownership-continuity-for-your-organization) · [조직과 개인 계정](https://docs.github.com/en/organizations/managing-membership-in-your-organization/can-i-create-accounts-for-people-in-my-organization)
2. 조직의 **Repositories → New repository**에서 홈페이지 저장소를 만들고 README로 초기화합니다. GitHub Desktop의 **File → Clone repository**에서 이 저장소를 PC로 받습니다. 처음 인계받은 `rsc-github-ready.zip`을 복제한 폴더 안에 풀거나, 아래 운영 파일을 현재 작업본에서 원래 구조대로 복사합니다. 저장소를 열었을 때 `docs/`와 `홈페이지 관리.cmd`가 바로 보여야 합니다. GitHub Desktop의 **Changes**에서 업로드할 파일 목록을 검토합니다.

   | 위치 | 저장소에 포함할 운영 파일 |
   | --- | --- |
   | `docs/` | 홈페이지 전체. 사진, 논문 첨부파일, 폰트와 라이선스까지 포함 |
   | 최상위 실행 파일 | `홈페이지 관리.cmd`, `홈페이지 게시.cmd` |
   | 최상위 관리 코드 | `preview.py`, `manage_home.html`, `publication_editor.py`, `publication_editor.html`, `publish_papers.py`, `publish_web.py`, `notice_board.py`, `notice_editor.html` |
   | 최상위 안내·설정·포장 도구 | `운영가이드.html`, `README.md`, `.gitignore`, `package_site.py` |

   원본 백업과 비공개 연락처·개인 명단은 연구실의 별도 보관 공간에 둡니다. `backup/`은 `.gitignore`의 제외 대상입니다. 공개 저장소에서는 사이트로 배포하는 `docs/` 바깥의 파일도 GitHub에서 열람할 수 있으므로, 별도 보관 자료를 저장소로 복사하거나 커밋하지 않습니다.

3. 게시가 결정되면 운영 파일을 아래의 커밋·업로드 순서로 조직 저장소의 `main`에 올립니다. 저장소의 **Settings → Pages → Build and deployment**에서 **Deploy from a branch → main → /docs → Save**를 선택합니다. **Settings → Pages**에 표시된 주소는 휴대전화에서도 열 수 있는 읽기용 홈페이지입니다. 이 주소에서 첫 화면과 메뉴를 확인합니다. GitHub Free 조직에서는 공개 저장소에서 Pages를 이용할 수 있습니다. [GitHub Pages 게시 폴더 설정](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)

## 다음 변경부터 게시하기

### 논문과 공지를 Git CMD에서 직접 게시할 때

운영 저장소 폴더에서 편집을 시작하기 전에 아래 명령을 실행합니다. `git status`에서 현재 브랜치가 `main`인지, 이전 작업에서 게시를 기다리는 변경이나 커밋이 있는지 확인합니다.

```bat
git fetch origin
git status -sb
git pull --ff-only origin main
```

관리 메뉴에서 논문이나 공지를 저장하고 미리보기를 검토한 뒤 같은 폴더에서 실행합니다.

```bat
git diff -- docs/archive/publications.html docs/notices.html
git commit --only -m "연구실 홈페이지 게시판 갱신" -- docs/archive/publications.html docs/notices.html
git push origin main
```

**홈페이지 게시.cmd**는 다른 파일을 편집 중이거나 이미 스테이징한 상태에서도 사용할 수 있습니다. 다른 작업의 미전송 커밋이 있으면 그 내용을 검토해 별도로 처리합니다. 다른 관리자가 먼저 게시했다면 원격 변경을 받아 게시판 내용을 확인한 뒤 다시 게시합니다.

Git이 작성자 정보를 요청하면 이 저장소에서 `git config user.name "본인 이름"`과 `git config user.email "본인 Git 이메일"`을 설정합니다.

### GitHub Desktop에서 변경 게시하기

1. GitHub Desktop에서 **Changes**를 열고, 수정한 논문 또는 공지 파일을 선택해 변경 내용을 확인합니다.
2. **Summary**에 `국제 저널 논문 1건 추가`처럼 변경 이유를 적고 **Commit to main**을 누릅니다. 여기까지는 해당 PC에 이력을 남기는 단계입니다.
3. 공개할 준비가 되면 **Push origin**을 누릅니다. Pages 배포가 끝나면 공개 주소에서 방금 수정한 글을 확인합니다. [GitHub Desktop 변경 검토와 업로드](https://docs.github.com/en/desktop/making-changes-in-a-branch/committing-and-reviewing-changes-to-your-project-in-github-desktop)

## 담당자 교체

최신 운영 ZIP이 필요하면 프로젝트 폴더에서 `python -B package_site.py`를 실행합니다. 도구가 같은 프로젝트의 운영 파일과 사이트가 참조하는 자산을 묶고 검사한 뒤 상위 폴더의 `rsc-github-ready.zip`을 갱신합니다. 원본 사이트 수집본과 이전 스크립트는 별도 백업에서 인계합니다.

기존 Owner가 후임자의 개인 GitHub 계정을 조직에 초대하고 역할을 지정합니다. 후임자는 자신의 PC에서 GitHub Desktop의 **File → Clone repository**로 조직 저장소를 받아 로컬 미리보기와 관리자 메뉴를 확인합니다. 게시 담당자라면 저장소 쓰기 권한도 확인합니다. 후임자의 접근을 확인한 뒤 이전 담당자의 권한을 조정하고 조직 Owner가 두 명 이상 남도록 합니다. 인계할 때는 조직·저장소 주소, 공개 홈페이지 주소, 원본 백업의 보관 위치를 함께 전달합니다. [GitHub 조직 소유권 인계](https://docs.github.com/en/organizations/managing-organization-settings/transferring-organization-ownership)
