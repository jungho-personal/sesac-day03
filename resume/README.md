# 자소서 첨삭 에이전트

자소서를 채용 공고와 회사 정보에 맞춰 Upstage Solar(`solar-pro-4` / `solar-mini-4`)가 첨삭합니다.

## 동작 (3단계)

1. 요구 역량 찾기: 채용 공고 + 회사 정보 → 핵심 역량 3개
2. 초안 살펴보기: 역량을 드러내지 못하는 문장 최대 3개 선택 (초안에 실제로 있는 문장만 남김)
3. 첨삭 제안 쓰기: 고친 문장 + 이유 → 사실 검증(초안에 없는 사실은 `[대괄호]`로 바꿈)

## 파일

| 파일 | 설명 |
|---|---|
| `agent.py` | 에이전트 본체. `uv run python resume/agent.py` 로 samples 를 바로 첨삭 |
| `llm.py` | LLM 공급자 추상화. 모델 이름으로 공급자(Solar, 추후 GPT/Claude)를 고름 |
| `app.py` | Streamlit 화면. 입력/파일 업로드, 처음에는 samples + 예시 결과 표시 |
| `samples/` | 가상 자소서·공고·회사 정보, `demo-result.json`(샘플로 미리 돌린 결과) |

## 실행 (sesac-day03 폴더에서)

```
uv run streamlit run resume/app.py
```

`.env` 에 `UPSTAGE_API_KEY` 가 있어야 합니다 (day02 의 `.env` 를 복사함).

## 웹사이트

kjh-web-prj 의 Playground > sesac-resume-edit (`/playground/sesac-resume-edit`) 에 같은 로직을
`backend/app/services/resume_edit_service.py` 로 옮겨 붙였습니다.

비밀번호(`RESUME_EDIT_PASSWORD`)를 맞게 넣어야 첨삭이 실행됩니다 (공개 서버 과다 호출 방지).

## 다른 LLM 붙이기

`llm.py` 의 `PROVIDERS` 에 공급자를 등록하고 키를 `.env` 에 넣으면 모델 선택지에 나타납니다. `agent.py` 는 수정하지 않습니다.

- GPT: `OpenAICompatibleProvider("openai", "https://api.openai.com/v1", "OPENAI_API_KEY", [...])` 주석 해제
- Claude: API 형식이 달라 `LLMProvider` 를 구현한 클래스를 새로 만들어 등록

## TODO

- [ ] 채용 공고 URL 을 넣으면 사이트에서 공고 본문을 자동 추출해 채용 공고 칸에 채우기
  - 공개 서버라 SSRF 방어 필요 (http/https 만, 사내·로컬 IP 차단, 리다이렉트 재검사, 크기·시간 제한)
  - JS로 그려지는 채용 사이트는 단순 요청으로 본문이 안 나올 수 있음 → 실패 시 직접 입력 안내
