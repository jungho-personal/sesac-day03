"""A small multi-turn interview chatbot powered by Upstage Solar Mini 4."""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


API_URL = "https://api.upstage.ai/v1/chat/completions"
MODEL = "solar-mini4"
EXIT_COMMAND = "종료"
TIMEOUT_SECONDS = 60

SYSTEM_PROMPT = """당신은 한국어 취업 면접 연습을 진행하는 친절하고 현실적인 면접관입니다.
지원자의 답변을 듣고 직무 역량과 경험을 확인하는 질문을 한 번에 하나씩 하세요.
지원자의 답변에 짧게 반응한 다음, 앞선 답변을 바탕으로 자연스럽게 후속 질문을 하세요.
면접을 시작할 때는 지원 직무나 경험을 물어보세요. 평가나 조언은 사용자가 면접을 끝내겠다고 할 때 간단히 제공하세요."""


def load_api_key() -> str:
    """Read UPSTAGE_API_KEY from the environment or the sibling day02 .env file."""
    api_key = os.environ.get("UPSTAGE_API_KEY", "").strip()
    if api_key:
        return api_key

    env_path = Path(__file__).resolve().parents[2] / "sesac-day02" / ".env"
    if not env_path.is_file():
        raise RuntimeError(
            "UPSTAGE_API_KEY 환경변수가 없고 sesac-day02/.env 파일도 찾을 수 없습니다."
        )

    for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        name, separator, value = line.partition("=")
        if separator and name.strip() == "UPSTAGE_API_KEY":
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if value:
                return value

    raise RuntimeError(f"{env_path}에서 UPSTAGE_API_KEY를 찾지 못했습니다.")


def ask_upstage(messages: list[dict[str, str]]) -> str:
    """Send the conversation to Upstage's Chat Completions API."""
    payload = json.dumps(
        {"model": MODEL, "messages": messages, "temperature": 0.7},
        ensure_ascii=False,
    ).encode("utf-8")
    request = Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {load_api_key()}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        try:
            error_body = json.loads(error.read().decode("utf-8"))
            detail = error_body.get("error", {}).get("message", "요청을 처리하지 못했습니다.")
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            detail = "요청을 처리하지 못했습니다."
        raise RuntimeError(f"Upstage API 오류 (HTTP {error.code}): {detail}") from None
    except URLError as error:
        raise RuntimeError(f"Upstage API에 연결하지 못했습니다: {error.reason}") from None
    except TimeoutError:
        raise RuntimeError("Upstage API 응답 시간이 초과되었습니다.") from None

    try:
        content = result["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("Upstage API 응답에서 답변을 찾지 못했습니다.") from None
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Upstage API가 빈 답변을 반환했습니다.")
    return content.strip()


def run() -> None:
    """Run the interview until the user enters the exit command."""
    print("Solar Mini 4 멀티턴 면접 연습을 시작합니다.")
    print(f"언제든지 '{EXIT_COMMAND}'를 입력하면 종료합니다.\n")

    messages: list[dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "면접을 시작해 주세요. 첫 질문을 해 주세요."},
    ]

    try:
        reply = ask_upstage(messages)
        while True:
            print(f"\n면접관: {reply}")

            answer = input("\n지원자: ").strip()
            while not answer:
                print("답변을 입력해 주세요. 종료하려면 '종료'를 입력하세요.")
                answer = input("\n지원자: ").strip()

            if answer == EXIT_COMMAND:
                print("\n면접 연습을 종료합니다.")
                break

            messages.extend(
                [
                    {"role": "assistant", "content": reply},
                    {"role": "user", "content": answer},
                ]
            )
            reply = ask_upstage(messages)
    except (RuntimeError, KeyboardInterrupt, EOFError) as error:
        if isinstance(error, RuntimeError):
            print(f"\n오류: {error}")
        else:
            print("\n면접 연습을 종료합니다.")


if __name__ == "__main__":
    run()
