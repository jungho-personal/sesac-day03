"""자소서 첨삭 에이전트 화면 (Streamlit).

실행: uv run streamlit run resume/app.py
"""
import json
from pathlib import Path

import streamlit as st

from agent import NOTICE, STEPS, edit_resume, load_samples
from llm import LLMError, available_models

DEMO_PATH = Path(__file__).resolve().parent / "samples" / "demo-result.json"
MAX_CHARS = 5000

st.set_page_config(page_title="자소서 첨삭 에이전트", layout="wide")
st.title("자소서 첨삭 에이전트")

samples = load_samples()


def text_or_file(label: str, key: str, height: int) -> str:
    """파일을 올리면 파일 내용을, 아니면 입력창 내용을 씁니다."""
    uploaded = st.file_uploader(f"{label} 파일 (.txt, .md)", type=["txt", "md"], key=f"{key}_file")
    if uploaded is not None:
        st.session_state[key] = uploaded.getvalue().decode("utf-8", errors="replace")
    return st.text_area(label, key=key, height=height, max_chars=MAX_CHARS)


for k in ("draft", "posting", "company"):
    st.session_state.setdefault(k, samples[k])  # 아직 입력 전이므로 samples 로 채워 둡니다

left, right = st.columns(2, gap="large")

with left:
    draft = text_or_file("자소서 초안", "draft", 240)
    posting = text_or_file("채용 공고", "posting", 300)
    company = text_or_file("회사 정보", "company", 140)
    model = st.selectbox("모델", available_models())
    run = st.button("첨삭 받기", type="primary")


def render(result: dict, demo: bool = False):
    st.subheader("AI의 첨삭 제안" + (" (예시)" if demo else ""))
    st.markdown("**요구 역량:** " + ", ".join(result["competencies"]))
    if not result["suggestions"]:
        st.info("고칠 문장을 찾지 못했습니다.")
    for i, s in enumerate(result["suggestions"], 1):
        with st.container(border=True):
            st.markdown(
                f"**제안 {i}**\n\n"
                f"- 고칠 문장: “{s['before']}”\n"
                f"- 고친 문장: “{s['after']}”\n"
                f"- 이유: {s['reason']}"
            )
    st.caption(NOTICE)


with right:
    if run:
        if not (draft.strip() and posting.strip()):
            st.warning("자소서 초안과 채용 공고를 입력해 주세요.")
        else:
            with st.status("첨삭하는 중...", expanded=True) as status:
                try:
                    result = edit_resume(
                        draft, posting, company, model=model,
                        on_step=lambda i, name: st.write(f"{i + 1}. {name}"),
                    )
                    status.update(label="첨삭을 마쳤습니다.", state="complete")
                    st.session_state["result"] = result
                except LLMError as e:
                    status.update(label="첨삭에 실패했습니다.", state="error")
                    st.error(f"오류: {e}")

    if "result" in st.session_state:
        render(st.session_state["result"])
    elif DEMO_PATH.exists():
        st.caption("아래는 samples 파일로 미리 돌려 본 예시 결과입니다. [첨삭 받기]를 누르면 새로 첨삭합니다.")
        render(json.loads(DEMO_PATH.read_text(encoding="utf-8")), demo=True)
    else:
        st.write("왼쪽에 내용을 넣고 [첨삭 받기]를 누르세요. 단계: " + " → ".join(STEPS))
