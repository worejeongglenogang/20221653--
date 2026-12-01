"""[13주차 · 미니 프로젝트 ③] MCP 서버 — 메모 도구 세 개 + ✏️ 내가 추가한 학사 계산 도구 두 개 (FastMCP)

   9주차 mcp_test/mcp_server.py 와 같은 모양입니다.  @mcp.tool 을 붙이면 MCP 도구가 됩니다.

       도구             하는 일                                   승인
       list_notes       메모 목록 보기 (읽기)                      필요 없음
       add_note         메모 하나 추가 (쓰기)                      ⏸ 필요 — bot_graph.DANGEROUS
       delete_note      메모 하나 삭제 (되돌릴 수 없음)             ⏸ 필요 — bot_graph.DANGEROUS
       calc_gpa      ✏️ 성적 · 학점으로 평점(4.5 만점) 계산 (읽기)   필요 없음
       return_semester ✏️ 휴학 시작 학기 + 휴학 기간 → 복학 학기     필요 없음
       book_counsel  ✏️ 학사 상담 신청 저장 (쓰기)                  ⏸ 필요 — bot_graph.DANGEROUS
       list_counsel  ✏️ 상담 신청 목록 보기 (읽기)                  필요 없음

   왜 계산 도구를 넣었나
     RAG 만 돌렸을 때 «A+ 3학점, B0 2학점, C+ 3학점이면 평점?» 에 gemma3:4b 가
     «4.5 + 3.0 + 2.5 = 10.0, 평점 1.0» 이라고 지어냈다 (정답 3.38).
     학칙에는 계산 규칙만 있고 계산 결과는 없으므로, 계산은 코드가 정확히 하게 도구로 뺐다.

   ★ 승인(interrupt)은 이 서버가 아니라 봇 그래프(bot_graph.py 의 tools 노드)에서 겁니다.
     MCP 서버는 «무엇을 할 수 있나» 만 내놓고, «해도 되나» 는 봇이 사람에게 묻습니다 (9주차 방어 ④).

   왜 상담 신청 도구를 넣었나
     학칙 답을 본 학생이 «그럼 휴학 상담 받고 싶어요» 로 이어지는 흐름을 봇 안에서 끝내려고.
     신청은 기록을 남기는 쓰기 작업이라 DANGEROUS 에 넣어, 실행 전에 신청한 사람에게 승인을 받는다.

   메모는 notes.json, 상담 신청은 counsel.json 에 저장됩니다 (없으면 처음 쓸 때 만들어집니다).

  ⚠️ 이 파일은 직접 실행하지 않습니다. bot_graph.py 가 자식 프로세스로 띄우고, 끝나면 종료합니다.
  ⚠️ 이 파일에서는 print() 를 쓰지 않습니다 — stdio 전송은 표준출력이 곧 통신 통로입니다 (9주차).
"""

import json
import re
from datetime import datetime
from pathlib import Path

from fastmcp import FastMCP

NOTES = Path(__file__).with_name("notes.json")
COUNSEL = Path(__file__).with_name("counsel.json")   # ✏️ 상담 신청 기록

mcp = FastMCP("week13-notes")


# ── 메모 도구 (기준 코드 그대로) ─────────────────────────────────────
def _load() -> list[dict]:
    if not NOTES.exists():
        return []
    return json.loads(NOTES.read_text(encoding="utf-8"))


def _save(notes: list[dict]) -> None:
    NOTES.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")


@mcp.tool
def list_notes() -> str:
    """저장된 메모 목록을 번호와 함께 보여 준다."""
    notes = _load()
    if not notes:
        return "저장된 메모가 없습니다."
    return "\n".join(f"{n['id']}. {n['text']}  ({n['at']})" for n in notes)


@mcp.tool
def add_note(text: str) -> str:
    """메모 하나를 저장한다. text 는 저장할 메모 내용이다."""
    notes = _load()
    new_id = max((n["id"] for n in notes), default=0) + 1
    notes.append({"id": new_id, "text": text, "at": datetime.now().strftime("%m-%d %H:%M")})
    _save(notes)
    return f"{new_id}번 메모를 저장했습니다: {text}"


@mcp.tool
def delete_note(note_id: int) -> str:
    """번호(note_id)로 메모 하나를 삭제한다. 되돌릴 수 없다."""
    notes = _load()
    left = [n for n in notes if n["id"] != note_id]
    if len(left) == len(notes):
        return f"{note_id}번 메모가 없습니다."
    _save(left)
    return f"{note_id}번 메모를 삭제했습니다."


# ── ✏️ 내가 추가한 학사 계산 도구 ──────────────────────────────────────
# 4.5 만점 환산표 — 학칙 성적 조항의 «평점» 표와 대조해 다르면 고친다
GRADE_POINTS = {"A+": 4.5, "A0": 4.0, "B+": 3.5, "B0": 3.0,
                "C+": 2.5, "C0": 2.0, "D+": 1.5, "D0": 1.0, "F": 0.0}

# «A+ 3학점» «B0 2» «C 3» 처럼 성적 뒤에 학점 수가 오는 조각을 찾는다 (도구 모델이 문장을 통째로 넘겨도 된다)
PAIR_RE = re.compile(r"(?<![A-Za-z])([A-DFa-df])\s*([+0])?\s*[,:]?\s*(\d+(?:\.\d+)?)\s*(?:학점)?")


@mcp.tool
def calc_gpa(grades: str) -> str:
    """과목별 성적과 학점으로 평점평균(4.5 만점)을 계산한다.

    grades 예: "A+ 3학점, B0 2학점, C+ 3학점" 또는 "A0 3 B+ 3 C0 2".
    성적은 A+ A0 B+ B0 C+ C0 D+ D0 F (A, B 처럼 0 을 빼도 된다), 그 뒤에 학점 수를 쓴다.
    """
    pairs = PAIR_RE.findall(grades or "")
    if not pairs:
        return "성적과 학점을 찾지 못했습니다. 예처럼 적어 주세요: A+ 3학점, B0 2학점"
    total_credit, total_point, used = 0.0, 0.0, []
    for letter, mod, credit in pairs:
        letter = letter.upper()
        grade = "F" if letter == "F" else letter + (mod or "0")
        c = float(credit)
        total_credit += c
        total_point += GRADE_POINTS[grade] * c
        used.append(f"{grade} {c:g}학점")
    if total_credit == 0:
        return "학점 합이 0이라 계산할 수 없습니다."
    gpa = total_point / total_credit
    return (f"평점평균 {gpa:.2f} / 4.5 (총 {total_credit:g}학점, "
            f"계산에 쓴 성적: {', '.join(used)} · 환산 A+=4.5 A0=4.0 B+=3.5 B0=3.0 C+=2.5 C0=2.0 D+=1.5 D0=1.0 F=0)")


@mcp.tool
def return_semester(start_year: int, start_term: int, semesters: int) -> str:
    """휴학을 시작하는 연도 · 학기와 휴학하는 학기 수로 복학하는 학기를 계산한다.

    start_year: 휴학 시작 연도 (예: 2026)
    start_term: 휴학 시작 학기 — 1 또는 2
    semesters : 휴학하는 학기 수 (1년이면 2)
    """
    if start_term not in (1, 2):
        return "start_term 은 1(1학기) 또는 2(2학기)여야 합니다."
    if semesters < 1:
        return "semesters(휴학 학기 수)는 1 이상이어야 합니다."
    idx = start_year * 2 + (start_term - 1) + semesters
    year, term = divmod(idx, 2)
    return (f"{start_year}년 {start_term}학기부터 {semesters}개 학기 휴학 → {year}년 {term + 1}학기 복학 "
            f"(복학 신청 기간 · 최대 휴학 기간은 학칙 휴학 · 복학 조항을 확인하세요)")


COUNSEL_TOPICS = ("휴학", "복학", "자퇴", "제적", "전과", "성적", "학사경고", "졸업", "등록금", "기타")


def _load_counsel() -> list[dict]:
    if not COUNSEL.exists():
        return []
    return json.loads(COUNSEL.read_text(encoding="utf-8"))


@mcp.tool
def book_counsel(topic: str, when: str) -> str:
    """학사 상담 신청을 저장한다 (쓰기 — 실행 전에 승인이 필요하다).

    topic: 상담 주제 — 휴학 · 복학 · 자퇴 · 제적 · 전과 · 성적 · 학사경고 · 졸업 · 등록금 · 기타 중 하나
    when : 원하는 상담 일시 (예: "금요일 3시", "12월 5일 오후")
    """
    topic = (topic or "").strip()
    if topic not in COUNSEL_TOPICS:
        topic = "기타"
    when = (when or "").strip() or "시간 미정"
    items = _load_counsel()
    new_id = max((c["id"] for c in items), default=0) + 1
    items.append({"id": new_id, "topic": topic, "when": when,
                  "requested_at": datetime.now().strftime("%m-%d %H:%M")})
    COUNSEL.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"{new_id}번 상담 신청을 저장했습니다: {topic} 상담 · {when}"


@mcp.tool
def list_counsel() -> str:
    """저장된 학사 상담 신청 목록을 보여 준다 (읽기)."""
    items = _load_counsel()
    if not items:
        return "상담 신청 내역이 없습니다."
    return "\n".join(f"{c['id']}. {c['topic']} 상담 · {c['when']}  (신청 {c['requested_at']})" for c in items)


if __name__ == "__main__":
    mcp.run(show_banner=False)