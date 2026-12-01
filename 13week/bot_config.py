"""✏️ 내 데이터 봇 설정 — 학칙 RAG + 계산·메모 MCP 봇

   이 봇(bot_graph.py · slack_agent_bot.py)은 «무엇을 찾아 답하는 봇인가» 를 전부 여기서 읽습니다.

   이 프로젝트에서 바꾼 것
     - 자료: my_data/학칙.pdf (동양미래대학교 규정집 제2편 학칙, 2024.07.01. 개정 Ver.41)
             → build_my_index.py → index_my/ (28쪽 → 청크 72개, 임베딩 qwen3-embedding:0.6b)
     - 소개 · 분류 예시 · 데모 질문을 학칙 + 평점·복학 계산 도구에 맞게 수정
     - source_label: PDF 청크에는 조문 metadata 가 없어서, 청크가 «제○조(…)» 로 시작하면 📚 근거 앞에 붙임
       (본문 첫 조문을 붙이던 첫 버전은 엉뚱한 조문 번호가 붙어서 고침 — README 6번)

   실행 순서
     ① python build_my_index.py --show   → 청크 · metadata 확인 (캡처 ①)
     ② python build_my_index.py          → index_my/
     ③ python bot_graph.py               → 터미널 확인 (--no-mcp 없이, 캡처 ②)
     ④ python slack_agent_bot.py         → 슬랙 (캡처 ③)

   ★ 인덱스를 만든 임베딩 모델과 .env 의 EMBED_MODEL 이 같아야 합니다 (다르면 차원이 달라 검색이 깨집니다).

  ⚠️ 아래 글자 안에 중괄호 를 쓰지 마세요 — 프롬프트 틀(ChatPromptTemplate)이 변수로 읽습니다.
"""

import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ── ✏️ ① 인덱스 — build_my_index.py 가 만든 index_my 를 읽는다 ─────────────────
INDEX = os.getenv("BOT_INDEX", "index_my")
INDEX_DIR = (HERE / INDEX).resolve()

# ── ✏️ ② 무엇을 하는 봇인가 ──────────────────────────────────────────────
USE_RAG = True   # 학칙 문서에서 찾아 답하는 갈래 (Agentic RAG)
USE_MCP = True   # 도구 갈래 (평점 계산 · 복학 학기 계산 · 메모) — RAG 만 볼 때는 --no-mcp

BOT_INTRO = "동양미래대학교 학칙 안내 봇 (+ 평점·복학 학기 계산, 메모)"   # 도움말 · 사용법 첫 줄
TOPIC = "학칙"                                    # 분류 갈래 이름
TOPIC_DESC = (
    "동양미래대학교 학칙(입학·휴학·복학·자퇴·제적·전과·성적·학사경고·수업연한·졸업·등록금 등 학사 규정)을 "
    "찾아봐야 답할 수 있는 질문. 단, 성적·학점을 주고 평점을 계산하거나 휴학 기간으로 복학 학기를 계산해 달라는 요청은 제외"
)
TOPIC_EXAMPLES = [                                # 분류 예시 — 구어체를 넣을수록 좋다
    "휴학은 몇 년까지 돼?",
    "몇 주 결석하면 제적이야?",
    "학교 잠깐 쉬고 싶은데 어떻게 해?",
    "학교 그만두려면 어떻게 해?",
    "다른 과로 옮길 수 있어?",
    "졸업하려면 학점 몇 점 들어야 돼?",
]
DOC_NAME = "동양미래대학교 학칙"                  # 프롬프트 속 «어디에서 찾나» · «…에서 찾지 못했습니다»
REWRITE_HINT = "규정 용어(휴학·복학·제적·자퇴·전과·학사경고·성적·졸업·수업연한 등)"   # 재작성할 때 쓰게 할 낱말
REWRITE_EXAMPLE = "'학교 잠깐 쉬고 싶어요' → '휴학 신청 절차와 기간은 어떻게 되나요?'"
CITE_EXAMPLE = "제29조"                            # 답 끝에 밝힐 출처의 예
TOPIC_HELP = (
    "휴학·복학·제적·전과·성적·졸업을 물으면 학칙 문서에서 찾아 근거 조항과 함께 답합니다. "
    "평점 계산(예: A+ 3, B0 2)이나 복학 학기 계산(예: 2026년 1학기부터 2학기 휴학)은 도구로 계산합니다"
)

# 터미널 데모 질문 — (스레드, 질문)
#   thread-A : 학칙 질문 + 같은 스레드 이어 묻기 (스레드별 기억 확인)
#   thread-B : 다른 스레드에서 «그럼…» → 앞 질문을 이어받지 못하는지 확인
#   thread-C : 인사(검색 안 함) · MCP 계산 도구 호출 (캡처 ②에 필요)
#   thread-D : 내가 만든 쓰기 도구 book_counsel → ⏸ 승인 요청 (추가 점수 «승인»)
DEMO = [
    ("thread-A", "몇 주를 결석하면 제적되나요?"),
    ("thread-A", "그럼 휴학은 최대 몇 년까지 할 수 있어요?"),
    ("thread-B", "그럼 복학은 언제 신청해요?"),
    ("thread-C", "안녕하세요!"),
    ("thread-C", "A+ 3학점, B0 2학점, C+ 3학점이면 평점 얼마야?"),
    ("thread-C", "2026년 1학기부터 2학기 동안 휴학하면 언제 복학해?"),
    ("thread-D", "휴학 상담 신청해줘: 금요일 3시"),
    ("thread-D", "내 상담 신청 내역 보여줘"),
]


# ── 출처 한 줄 — 슬랙 답 아래 «📚 근거» 에 쓰인다 ──────────────────────────────
ARTICLE_RE = re.compile(r"제\s*(\d+)\s*조(?:의\s*\d+)?\s*(\([^)]{1,20}\))?")
PAGE_HEADER_RE = re.compile(r"동양미래대학교\s*규정집[^\n/]*[\n/]\s*-\s*\d+\s*-")   # 쪽 머리말
LEAD_CHARS = 10   # 청크 맨 앞(머리말 제외) 몇 글자 안에서 시작하는 조문만 이름으로 쓴다


def _article_from_text(text: str) -> str:
    """PDF 청크가 «제○조(제목)» 으로 시작하면 그 조문 이름을, 아니면 빈 문자열을 돌려준다.

    학칙.pdf 는 쪽 단위로 읽고 글자 수로 잘라서 조문 metadata 가 없다.
    처음에는 본문에서 처음 나오는 조문 번호를 붙였는데, 청크가 앞 조문의 뒷부분으로 시작하면
    뒤에 나오는 다른 조문 번호가 붙어 📚 근거와 답의 인용이 틀렸다
    (예: 4주 결석 제적 사유가 든 13쪽 청크가 «제54조(등록금)» 으로 표시됨).
    그래서 청크 맨 앞에서 시작하는 조문만 이름으로 쓰고, 나머지는 쪽 번호만 보여 준다.
    """
    body = PAGE_HEADER_RE.sub("", text or "").lstrip(" /\n\t")
    m = ARTICLE_RE.search(body)
    if not m or m.start() > LEAD_CHARS:
        return ""
    title = (m.group(2) or "").replace(" ", "")
    return f"제{m.group(1)}조{title}"


def source_label(doc) -> str:
    """metadata 로 «어디서 왔나» 한 줄을 만든다.

    학칙 인덱스(10주차 build_index.py): article «제29조(제적)» · page
    내 데이터 인덱스(build_my_index.py): title · page(PDF 쪽) · row(CSV 행)
    PDF 처럼 article · title 이 없으면 청크가 조문으로 시작할 때만 그 이름을 붙인다.
    """
    m = doc.metadata
    head = (m.get("article") or m.get("title") or m.get("chapter")
            or _article_from_text(getattr(doc, "page_content", "")))
    where = m.get("source", "?")
    if m.get("page") is not None:      # md 문서는 page 가 없거나 None
        where += f" p.{m['page']}"
    if m.get("row") is not None:
        where += f" 행{m['row']}"
    return f"{head} · {where}" if head else where