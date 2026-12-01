"""슬랙 봇 — 학칙 RAG 질의응답

슬랙에서 @봇 으로 질문하면, 같은 스레드에 답 + 근거 조항을 달아 줍니다.

  학생: @학칙봇 몇 주 결석하면 제적되나요?
  봇  : (학칙을 확인하는 중입니다...)  →  답 + 📎 근거: 제29조 ...

흐름
  슬랙 멘션 → slack_bot.py(이 파일) → rag_router_graph.answer()
           → 분류(학칙/일반) → 학칙이면 검색 → gemma3:4b 답변 → 스레드에 답글

준비 (.env, 12week 폴더)
  SLACK_BOT_TOKEN=xoxb-...      # 기존 봇 토큰
  SLACK_APP_TOKEN=xapp-...      # Socket Mode 용 앱 토큰 (connections:write)
  WEEK12_INDEX=...\\11week\\index_recursive

  패키지: python -m pip install slack_bolt

실행:
    python slack_bot.py          # 켜 두는 동안만 응답합니다 (Ollama 도 켜져 있어야 함)
"""

from dotenv import load_dotenv

load_dotenv()  # ★ 반드시 맨 위

import os  # noqa: E402
import re  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402

from slack_bolt import App  # noqa: E402
from slack_bolt.adapter.socket_mode import SocketModeHandler  # noqa: E402

from rag_router_graph import answer, get_store  # noqa: E402

BOT_TOKEN = os.getenv("SLACK_BOT_TOKEN")
APP_TOKEN = os.getenv("SLACK_APP_TOKEN")

if not BOT_TOKEN or not APP_TOKEN:
    sys.exit("⚠️ .env 에 SLACK_BOT_TOKEN(xoxb-...) 과 SLACK_APP_TOKEN(xapp-...) 이 모두 필요합니다.")

app = App(token=BOT_TOKEN)

MENTION = re.compile(r"<@[A-Z0-9]+>")  # 메시지 속 '@봇' 멘션 부분


@app.event("app_mention")
def handle_mention(event, client, logger):
    channel = event["channel"]
    thread_ts = event.get("thread_ts") or event["ts"]  # 항상 스레드로 답한다
    question = MENTION.sub("", event.get("text", "")).strip()

    if not question:
        client.chat_postMessage(
            channel=channel, thread_ts=thread_ts,
            text="질문을 함께 적어 주세요. 예) @봇 몇 주 결석하면 제적되나요?")
        return

    print(f"[질문] {question}")
    # 답 생성에 시간이 걸리므로 먼저 '확인 중' 을 올리고, 끝나면 그 메시지를 답으로 바꾼다
    waiting = client.chat_postMessage(
        channel=channel, thread_ts=thread_ts, text="학칙을 확인하는 중입니다...")

    start = time.time()
    try:
        text = answer(question)  # ★ 분기 그래프: 학칙 질문만 검색
    except (Exception, SystemExit) as e:  # 인덱스 없음(SystemExit) 등도 봇이 죽지 않게
        logger.exception("답변 생성 실패")
        text = f"⚠️ 답변을 만드는 중 오류가 났습니다 ({type(e).__name__}). 잠시 후 다시 시도해 주세요."

    client.chat_update(channel=channel, ts=waiting["ts"], text=text)
    print(f"[완료] {time.time() - start:.1f}초")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print("인덱스 불러오는 중...")
    get_store()  # 첫 질문이 느리지 않게 미리 읽어 둔다 (인덱스가 없으면 여기서 안내 후 종료)
    print("봇 실행 중 — 슬랙에서 @봇 으로 질문해 보세요 (종료: Ctrl+C)")
    SocketModeHandler(app, APP_TOKEN).start()
