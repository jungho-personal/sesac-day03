"""자소서 첨삭 에이전트 (Solar).

3단계로 동작합니다.
  1. 요구 역량 찾기  : 채용 공고 + 회사 정보에서 핵심 역량 3개를 뽑습니다.
  2. 초안 살펴보기   : 자소서에서 역량을 드러내지 못하는 문장을 고릅니다.
  3. 첨삭 제안 쓰기  : 고칠 문장마다 고친 문장과 이유를 씁니다.

초안에 없는 사실은 지어내지 않고 [대괄호]로 비워 두게 합니다.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from llm import DEFAULT_MODEL, LLMError, available_models, complete_json  # noqa: E402  (.env 로드 후 import)

MAX_SUGGESTIONS = 3

STEPS = ["요구 역량 찾기", "초안 살펴보기", "첨삭 제안 쓰기"]
NOTICE = "제안은 참고용입니다. 초안에 없는 내용이 들어갔는지 확인해 주세요. 고칠지는 내가 정합니다."

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"


def load_samples() -> dict[str, str]:
    """samples 폴더의 예시 자소서·공고·회사 정보를 읽습니다."""
    def read(name: str) -> str:
        return (SAMPLES_DIR / name).read_text(encoding="utf-8").strip()

    return {
        "draft": read("cover-letter.txt"),
        "posting": read("job-posting.txt"),
        "company": read("company-info.txt"),
    }


def _chat_json(system: str, user: str, model: str) -> dict:
    """공급자(Solar/GPT/Claude...)는 모델 이름으로 llm.py 가 고릅니다."""
    return complete_json(system, user, model, temperature=0.2)


def find_competencies(posting: str, company: str, model: str) -> list[str]:
    system = (
        "너는 채용 담당자다. 채용 공고와 회사 정보를 읽고, 이 직무에서 가장 중요한 요구 역량 3개를 뽑는다. "
        "각 역량은 '~하는 역량' 형태의 짧은 한 문장으로 쓴다. "
        '반드시 {"competencies": ["...", "...", "..."]} JSON 으로만 답한다.'
    )
    user = f"[채용 공고]\n{posting}\n\n[회사 정보]\n{company}"
    data = _chat_json(system, user, model)
    return [str(c).strip() for c in data.get("competencies", []) if str(c).strip()][:3]


def review_draft(draft: str, competencies: list[str], model: str) -> list[dict]:
    system = (
        "너는 자소서 첨삭 전문가다. 요구 역량에 비추어 자소서 초안에서 고치면 가장 효과가 큰 문장을 최대 "
        f"{MAX_SUGGESTIONS}개 고른다. 추상적이거나, 근거가 없거나, 역량과 연결되지 않는 문장을 우선한다. "
        "sentence 에는 초안의 문장을 한 글자도 바꾸지 않고 그대로 옮긴다(두 문장을 묶어도 된다). "
        '반드시 {"targets": [{"sentence": "...", "problem": "..."}]} JSON 으로만 답한다.'
    )
    user = "[요구 역량]\n" + "\n".join(f"- {c}" for c in competencies) + f"\n\n[자소서 초안]\n{draft}"
    data = _chat_json(system, user, model)
    targets = []
    for t in data.get("targets", []):
        sentence = str(t.get("sentence", "")).strip().strip('"“”')
        # 초안에 실제로 있는 문장만 남깁니다(모델이 문장을 지어낸 경우 제외).
        if sentence and _normalize(sentence) in _normalize(draft):
            targets.append({"sentence": sentence, "problem": str(t.get("problem", "")).strip()})
    return targets[:MAX_SUGGESTIONS]


def write_suggestions(draft: str, competencies: list[str], targets: list[dict], model: str) -> list[dict]:
    system = (
        "너는 자소서 첨삭 전문가다. 고칠 문장마다 고친 문장과 이유를 쓴다.\n"
        "규칙:\n"
        "- 초안에 나온 사실(경험, 숫자, 활동)만 사용한다. 초안에 없는 사실은 절대 지어내지 않는다.\n"
        "- 초안에 없는 항목 이름, 결과, 수치, 함께 일한 사람, 한 일(예: '개발자에게 설명했다')을 덧붙이지 않는다.\n"
        "- 더 구체적인 내용이 필요하면 지원자가 채우도록 [배운 점], [구체적인 결과]처럼 대괄호로 비워 둔다.\n"
        "  나쁜 예: 불편을 '속도', '디자인', '가격' 세 가지로 묶었습니다. (초안에 없는 항목 이름)\n"
        "  좋은 예: 불편을 [세 가지 불편 이름]으로 묶었습니다.\n"
        "- 앞으로의 다짐은 사실이 아니므로 '~하겠습니다'로 쓸 수 있다.\n"
        "- 고친 문장은 자연스러운 한국어 존댓말로, 원문과 비슷한 길이로 쓴다.\n"
        "- 이유에는 어떤 요구 역량과 연결되는지 한 문장으로 쓴다.\n"
        '반드시 {"suggestions": [{"before": "고칠 문장 원문", "after": "고친 문장", "reason": "이유"}]} JSON 으로만 답한다.'
    )
    user = (
        "[요구 역량]\n" + "\n".join(f"- {c}" for c in competencies)
        + f"\n\n[자소서 초안]\n{draft}\n\n[고칠 문장]\n"
        + "\n".join(f"{i + 1}. \"{t['sentence']}\" (문제: {t['problem']})" for i, t in enumerate(targets))
    )
    data = _chat_json(system, user, model)
    out = []
    for i, s in enumerate(data.get("suggestions", [])[: len(targets)]):
        out.append({
            "before": targets[i]["sentence"],  # 원문은 2단계에서 검증한 문장을 그대로 씁니다
            "after": str(s.get("after", "")).strip(),
            "reason": str(s.get("reason", "")).strip(),
        })
    return [s for s in out if s["after"]]


def check_facts(draft: str, suggestions: list[dict], model: str) -> list[dict]:
    """고친 문장에 초안에 없는 사실이 들어갔으면 그 부분을 [대괄호]로 바꿉니다."""
    if not suggestions:
        return suggestions
    system = (
        "너는 사실 검증 담당자다. 각 고친 문장을 자소서 초안과 비교한다. "
        "초안에 없는 과거 사실(항목 이름, 결과, 수치, 함께 일한 사람, 한 일)이 있으면 그 부분만 "
        "[채울 내용을 설명하는 짧은 말] 형태의 대괄호로 바꾼다. 이미 대괄호인 부분과 앞으로의 다짐(~하겠습니다)은 그대로 둔다. "
        "문제가 없으면 문장을 그대로 돌려준다. 순서와 개수를 바꾸지 않는다. "
        '반드시 {"checked": ["고친 문장1", "고친 문장2", ...]} JSON 으로만 답한다.'
    )
    user = f"[자소서 초안]\n{draft}\n\n[고친 문장]\n" + "\n".join(
        f"{i + 1}. {s['after']}" for i, s in enumerate(suggestions)
    )
    try:
        checked = _chat_json(system, user, model).get("checked", [])
    except LLMError:
        return suggestions  # 검증 실패 시 원래 제안을 그대로 둡니다
    if len(checked) != len(suggestions):
        return suggestions
    return [{**s, "after": str(c).strip() or s["after"]} for s, c in zip(suggestions, checked)]


def edit_resume(
    draft: str,
    posting: str,
    company: str,
    model: str = DEFAULT_MODEL,
    on_step: Callable[[int, str], None] | None = None,
) -> dict:
    """3단계 첨삭을 실행합니다. on_step(i, 이름)으로 진행 상황을 알립니다."""
    def step(i: int):
        if on_step:
            on_step(i, STEPS[i])

    step(0)
    competencies = find_competencies(posting, company, model)
    step(1)
    targets = review_draft(draft, competencies, model)
    step(2)
    suggestions = write_suggestions(draft, competencies, targets, model) if targets else []
    suggestions = check_facts(draft, suggestions, model)
    return {"model": model, "competencies": competencies, "suggestions": suggestions, "notice": NOTICE}


def _normalize(text: str) -> str:
    return "".join(text.split())


if __name__ == "__main__":
    s = load_samples()
    result = edit_resume(s["draft"], s["posting"], s["company"], on_step=lambda i, n: print(f"{i + 1}. {n}"))
    print(json.dumps(result, ensure_ascii=False, indent=2))
