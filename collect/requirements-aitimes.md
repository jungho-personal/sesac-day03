# AI타임스 기사 목록 수집 요구사항

## 1. 목적

AI타임스 전체 기사 목록을 수집해 CSV 파일로 저장한다.

- 대상 페이지: https://www.aitimes.com/news/articleList.html?view_type=sm

## 2. 작업 위치와 파일

| 구분 | 경로 |
|---|---|
| 작업 폴더 | `sesac/sesac-day03` |
| 스크립트 | `sesac-day03/collect/aitimes.py` |
| 결과 CSV | `sesac-day03/collect/news_aitimes.csv` |
| 요구사항 문서 | `sesac-day03/collect/requirements-aitimes.md` |

## 3. 수집 항목

다음 4개 항목만 수집한다. 이 밖의 값은 수집하지 않는다.

| 컬럼 | 내용 | 형식 |
|---|---|---|
| 제목 | 기사 제목 | 텍스트 |
| 날짜 | 기사 날짜 | `yyyy-MM-dd HH:mm` |
| 기자 | 기자 이름 | 텍스트 |
| 링크 | 기사 주소 | 전체 URL |

## 4. 데이터 품질

- 중복된 값이 나오면 안 된다.
- 지정한 4개 항목 외에 다른 값이 수집되면 안 된다.

## 5. CSV 형식

- 파일 이름: `news_aitimes.csv`
- VS Code의 CSV 확장(Edit CSV 등)으로 열었을 때 영어와 한글이 깨지지 않아야 한다.

## 6. 보안 / 업로드 금지

- CSV는 어디에도 올라가면 안 된다.
- `.gitignore`와 그 밖의 ignore 파일(`.vercelignore` 등)에 CSV를 추가한다.

## 7. 수집 방법

- Playwright MCP로 홈페이지와 내부 API를 분석한 뒤, 그 결과를 바탕으로 수집한다.
- 요청이 많으면 차단될 수 있으므로 요청마다 **1초 간격**을 둔다.
- 목록을 넘기며 수집할 때 **최대 10쪽**을 넘기지 않는다.

## 8. 재실행 (이어서 수집)

- 중간에 멈춘 뒤 다시 실행하면 이미 수집한 데이터는 건너뛰고 이어서 수집해야 한다.

## 9. 개발 제약

- 파이썬 기본 모듈(표준 라이브러리)만 사용한다.
- 이전 작업에서 만든 `pyproject.toml`은 수정하지 않는다.