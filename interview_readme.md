# Solar Mini 4 면접 연습 챗봇

`interview` 폴더 안에서 실행하는 멀티턴 터미널 챗봇입니다. Python 표준 라이브러리로 Upstage Chat Completions API를 호출하며, 별도 Python 패키지는 필요하지 않습니다.

## 실행

저장소 폴더에서 아래 명령을 실행합니다.

```powershell
Set-Location interview
uv sync
uv run python -X utf8 chat.py
```

챗봇은 면접관 질문과 지원자 답변의 전체 대화 이력을 유지합니다. `종료`를 입력하면 면접이 끝납니다.

## API 키

`UPSTAGE_API_KEY` 환경변수가 있으면 그 값을 사용합니다. 환경변수가 없으면 `sesac-day02/.env`에서 `UPSTAGE_API_KEY`를 읽습니다. 키를 소스 코드에 적거나 출력하지 않습니다.

## API 참고

- 모델: `solar-mini4`
- 주소: `https://api.upstage.ai/v1/chat/completions`
- 호출 형식: `model`과 대화 이력 `messages`를 담은 Chat Completions 요청
- 참고 자료: [Upstage 공식 시작 가이드](https://console.upstage.ai/docs/getting-started), [Solar Mini 4 API 안내](https://www.upstage.ai/blog/en/solar-mini-4)
