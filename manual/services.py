"""매뉴얼 뷰어 서비스 로직 - doc/**/*.md를 스캔·식별·렌더링한다.

이 앱은 어떤 도메인 앱의 모델도 참조하지 않는다 - 파일시스템(doc/)만 읽는
순수 읽기 전용 계층이다. 캐시하지 않는다(설계안 §7 - 문서 24개 수준에서는
매 요청 스캔이 체감 지연이 없다고 판단, 근거 없이 먼저 최적화하지 않는다는
이 프로젝트의 반복된 원칙과 동일).

설계 근거: doc/design/manual-viewer-design-proposal.md.
"""

import posixpath
from dataclasses import dataclass
from pathlib import Path

import markdown
from django.conf import settings
from django.utils.html import format_html
from markdown.extensions import Extension
from markdown.treeprocessors import Treeprocessor

DOC_ROOT = settings.BASE_DIR / 'doc'
SEARCH_SNIPPET_RADIUS = 60

# project-doc-convention 메모리/environment.md §8의 카테고리 이름과 순서를 그대로 따른다.
GROUP_LABELS = {
    'dev-environment': '개발환경',
    'design': '설계서',
    'prompts': '구현 프롬프트',
    'data-model': '데이터 모델',
    'frontend-ui-ux': '프론트엔드 UI/UX',
    'test-cases': '테스트 케이스',
}
GROUP_ORDER = list(GROUP_LABELS)


@dataclass(frozen=True)
class ManualDocument:
    file_id: str  # doc/ 기준 상대경로(posix, 슬래시) - 예: 'data-model/erd/README.md'
    title: str
    group: str | None  # doc/ 바로 아래 파일이면 None
    path: Path


def _extract_title(path: Path) -> str:
    """파일의 첫 '# ' 줄을 제목으로 쓴다(파싱 실패/못 찾으면 파일명) - 참조 프로젝트
    ManualService.extractTitle()과 동일한 규칙. 이 프로젝트의 24개 파일 전부 첫 줄이
    '# ...'인 것을 직접 확인했지만, 방어적으로 폴백을 둔다."""
    try:
        with path.open('r', encoding='utf-8') as f:
            for line in f:
                if line.startswith('# '):
                    return line[2:].strip()
    except OSError:
        pass
    return path.name


def _sort_key(doc):
    is_readme = Path(doc.file_id).name.lower() == 'readme.md'
    return (0 if is_readme else 1, Path(doc.file_id).name.lower())


def list_documents() -> list[ManualDocument]:
    """doc/**/*.md 전수 스캔 - 이 결과가 곧 허용목록(allowlist)이다. get_document_path()가
    URL로 들어온 file_id를 직접 경로로 조합하지 않고 반드시 이 목록과 대조하는 이유는
    경로 순회 공격 방지(설계안 §3.2)."""
    docs = []
    for path in DOC_ROOT.rglob('*.md'):
        rel = path.relative_to(DOC_ROOT)
        file_id = rel.as_posix()
        group = rel.parts[0] if len(rel.parts) > 1 else None
        docs.append(ManualDocument(file_id=file_id, title=_extract_title(path), group=group, path=path))
    return sorted(docs, key=_sort_key)


def group_documents(docs):
    """(그룹표시이름 또는 None, [ManualDocument, ...]) 튜플 리스트를 만든다.
    doc/ 바로 아래 파일(그룹 없음)이 먼저, 그다음 GROUP_ORDER 순서. 파일이 하나도
    없는 그룹(예: 지금의 prompts/test-cases)은 아예 표시하지 않는다."""
    ungrouped = [d for d in docs if d.group is None]
    grouped: dict[str, list[ManualDocument]] = {}
    for d in docs:
        if d.group is not None:
            grouped.setdefault(d.group, []).append(d)

    result = []
    if ungrouped:
        result.append((None, ungrouped))
    for key in GROUP_ORDER:
        if key in grouped:
            result.append((GROUP_LABELS[key], grouped[key]))
    # GROUP_LABELS에 없는 새 폴더가 생기면 폴더명 그대로, 알파벳순으로 뒤에 붙인다.
    for key in sorted(grouped):
        if key not in GROUP_ORDER:
            result.append((key, grouped[key]))
    return result


def get_document_path(file_id: str) -> Path | None:
    """file_id가 허용목록에 있을 때만 실제 Path를 반환한다 - 없으면 None(호출부가 404 처리)."""
    for doc in list_documents():
        if doc.file_id == file_id:
            return doc.path
    return None


class _RelativeMarkdownLinkTreeprocessor(Treeprocessor):
    """상대경로 '*.md' 링크를 htmx 문서 전환 링크로 재작성한다 - 설계안 §4.2.
    문자열 정규식이 아니라 파싱된 엘리먼트 트리를 직접 고친다(Python-Markdown의
    공식 확장 지점이라 더 견고함). 현재 문서의 디렉터리를 기준으로 상대경로를
    resolve해서 허용목록과 대조하고, 목록에 없으면(오탈자·미작성 문서) 그대로 둔다
    - 깨진 링크를 숨기지 않는다."""

    def __init__(self, md, current_file_id, known_file_ids):
        super().__init__(md)
        self.current_dir = posixpath.dirname(current_file_id)
        self.known_file_ids = known_file_ids

    def run(self, root):
        for a in root.iter('a'):
            href = a.get('href', '')
            if not href or '://' in href or not href.endswith('.md'):
                continue
            resolved = posixpath.normpath(posixpath.join(self.current_dir, href))
            if resolved not in self.known_file_ids:
                continue
            a.set('href', '#')
            a.set('hx-get', f'/manual/{resolved}/')
            a.set('hx-target', '#manual-viewer')
            a.set('hx-swap', 'innerHTML')
            a.set('hx-push-url', f'?doc={resolved}')
        return root


class _RelativeMarkdownLinkExtension(Extension):
    def __init__(self, current_file_id, known_file_ids):
        super().__init__()
        self.current_file_id = current_file_id
        self.known_file_ids = known_file_ids

    def extendMarkdown(self, md):
        # priority 15: Python-Markdown의 기본 'inline' treeprocessor(20)가 링크를 실제
        # <a> 엘리먼트로 만든 '이후', 'prettify'(10)가 공백을 정리하기 '이전'에 실행되어야
        # <a> 태그가 이미 존재하는 트리를 손댈 수 있다.
        md.treeprocessors.register(
            _RelativeMarkdownLinkTreeprocessor(md, self.current_file_id, self.known_file_ids),
            'relative_md_links', 15,
        )


def render_document(file_id: str) -> str | None:
    """file_id 문서를 렌더링된 HTML로 반환한다. 허용목록에 없으면 None.

    Mermaid 코드블록(````mermaid`)은 여기서 손대지 않는다 - fenced_code 확장이 만드는
    <pre><code class="language-mermaid">를 그대로 클라이언트에 보내고, 실제 다이어그램
    렌더링은 클라이언트 JS(mermaid.js)가 담당한다(설계안 §4.3 - 서버는 마크다운→HTML
    변환까지만).
    """
    docs = list_documents()
    known_ids = {d.file_id for d in docs}
    path = next((d.path for d in docs if d.file_id == file_id), None)
    if path is None:
        return None
    text = path.read_text(encoding='utf-8')
    return markdown.markdown(
        text,
        extensions=['extra', 'sane_lists', _RelativeMarkdownLinkExtension(file_id, known_ids)],
    )


def _make_snippet(text: str, match_start: int, match_len: int):
    """매치 위치 앞뒤로 SEARCH_SNIPPET_RADIUS자만큼 잘라 <mark>로 감싼 안전한 HTML을
    반환한다(설계안 §8.1/§8.3). 원문 그대로 자르므로 개행/마크다운 문법이 섞여 있을 수
    있어 한 줄로 접는다. format_html이 세 조각을 각각 이스케이프하므로 원문에 '<'/'&' 등이
    있어도 안전하다 - <mark> 태그 자체만 format 문자열 리터럴로 삽입한다."""
    start = max(0, match_start - SEARCH_SNIPPET_RADIUS)
    end = min(len(text), match_start + match_len + SEARCH_SNIPPET_RADIUS)
    prefix = ('…' if start > 0 else '') + text[start:match_start]
    matched = text[match_start:match_start + match_len]
    suffix = text[match_start + match_len:end] + ('…' if end < len(text) else '')
    return format_html(
        '{}<mark class="bg-yellow-300/70 text-black rounded px-0.5">{}</mark>{}',
        ' '.join(prefix.split()), ' '.join(matched.split()) or matched, ' '.join(suffix.split()),
    )


def search_documents(query: str):
    """제목·본문(원문 마크다운 텍스트) 전체를 대소문자 무관 부분일치로 스캔한다
    (설계안 §8.1/§8.2) - 27개 파일 수준이라 검색 인덱스 없이 매 요청 선형 스캔으로
    충분하다는 판단, §7이 캐싱에 대해 세운 것과 같은 기준. (ManualDocument, snippet_html)
    튜플 리스트를 제목 기준 정렬해 반환한다. 빈 검색어는 빈 리스트."""
    query = query.strip()
    if not query:
        return []
    query_lower = query.lower()
    results = []
    for doc in list_documents():
        text = doc.path.read_text(encoding='utf-8')
        idx = text.lower().find(query_lower)
        if idx == -1:
            continue
        results.append((doc, _make_snippet(text, idx, len(query))))
    return sorted(results, key=lambda pair: _sort_key(pair[0]))
