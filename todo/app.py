"""할 일: 한 달 달력에서 날짜별 할 일을 관리하는 Streamlit 앱.

실행: 저장소 폴더에서 `uv run streamlit run todo/app.py`
데이터: 이 파일과 같은 폴더의 todos.db (SQLite)
"""

import calendar
import sqlite3
from datetime import date
from pathlib import Path

import streamlit as st

DB_PATH = Path(__file__).resolve().parent / "todos.db"
WEEKDAYS_SUN_FIRST = ["일", "월", "화", "수", "목", "금", "토"]
WEEKDAY_NAMES = ["월", "화", "수", "목", "금", "토", "일"]  # date.weekday() 순서
EMPTY_TITLE_MSG = "할 일 제목을 적어 주세요."
VIEW_OPTIONS = ["전체", "진행 중", "완료"]


# ---------------------------------------------------------------- 저장소(SQLite)
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS todos (
                id    INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT    NOT NULL,
                due   TEXT    NOT NULL,
                done  INTEGER NOT NULL DEFAULT 0
            )
            """
        )


def add_todo(title: str, due: date) -> None:
    with get_conn() as conn:
        conn.execute("INSERT INTO todos (title, due) VALUES (?, ?)", (title, due.isoformat()))


def update_todo(todo_id: int, title: str, due: date) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE todos SET title = ?, due = ? WHERE id = ?",
            (title, due.isoformat(), todo_id),
        )


def set_done(todo_id: int, done: bool) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE todos SET done = ? WHERE id = ?", (int(done), todo_id))


def delete_todo(todo_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM todos WHERE id = ?", (todo_id,))


def todos_on(day: date) -> list[sqlite3.Row]:
    with get_conn() as conn:
        return conn.execute(
            "SELECT id, title, due, done FROM todos WHERE due = ? ORDER BY id",
            (day.isoformat(),),
        ).fetchall()


def counts_in_month(year: int, month: int) -> dict[str, int]:
    prefix = f"{year:04d}-{month:02d}-%"
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT due, COUNT(*) AS n FROM todos WHERE due LIKE ? GROUP BY due",
            (prefix,),
        ).fetchall()
    return {row["due"]: row["n"] for row in rows}


# ---------------------------------------------------------------- 화면 상태
def select_date(day: date) -> None:
    """달력에서 날짜를 고르고, 그 달을 보여 주고, 마감 날짜 칸 처음 값도 맞춘다."""
    st.session_state.selected = day
    st.session_state.view_year = day.year
    st.session_state.view_month = day.month
    st.session_state.new_due = day


def init_state() -> None:
    if "selected" not in st.session_state:
        select_date(date.today())
    st.session_state.setdefault("new_title", "")
    st.session_state.setdefault("add_warning", False)
    # 창(dialog) 안에서 날짜를 바꾼 경우, 위젯이 그려지기 전인 다음 실행 맨 앞에서 반영한다.
    pending = st.session_state.pop("pending_select", None)
    if pending is not None:
        select_date(pending)


def on_add() -> None:
    title = st.session_state.new_title.strip()
    if not title:
        st.session_state.add_warning = True
        return
    due = st.session_state.new_due or st.session_state.selected
    add_todo(title, due)
    st.session_state.add_warning = False
    st.session_state.new_title = ""
    select_date(due)


def on_pick_day(day: date) -> None:
    select_date(day)


def on_move_month(step: int) -> None:
    month = st.session_state.view_month + step
    year = st.session_state.view_year
    if month == 0:
        year, month = year - 1, 12
    elif month == 13:
        year, month = year + 1, 1
    st.session_state.view_year = year
    st.session_state.view_month = month


def on_toggle(todo_id: int) -> None:
    set_done(todo_id, st.session_state[f"done_{todo_id}"])


def escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def date_heading(day: date) -> str:
    return f"{day.month}월 {day.day}일({WEEKDAY_NAMES[day.weekday()]}) 할 일"


# ---------------------------------------------------------------- 창(dialog)
@st.dialog("할 일 수정")
def edit_dialog(todo: sqlite3.Row) -> None:
    todo_id = todo["id"]
    new_title = st.text_input("할 일 제목", value=todo["title"], key=f"edit_title_{todo_id}")
    new_due = st.date_input(
        "마감 날짜",
        value=date.fromisoformat(todo["due"]),
        format="YYYY/MM/DD",
        key=f"edit_due_{todo_id}",
    )
    save_col, cancel_col = st.columns(2)
    if save_col.button("저장", type="primary", width="stretch", key=f"edit_save_{todo_id}"):
        title = new_title.strip()
        if not title:
            st.warning(EMPTY_TITLE_MSG)
        else:
            update_todo(todo_id, title, new_due)
            st.session_state.pending_select = new_due
            st.rerun()
    if cancel_col.button("취소", width="stretch", key=f"edit_cancel_{todo_id}"):
        st.rerun()


@st.dialog("할 일 삭제")
def delete_dialog(todo: sqlite3.Row) -> None:
    todo_id = todo["id"]
    st.write("이 할 일을 삭제할까요?")
    st.markdown(
        f'<div class="todo-confirm-title">{escape(todo["title"])}</div>',
        unsafe_allow_html=True,
    )
    del_col, cancel_col = st.columns(2)
    if del_col.button("삭제", type="primary", width="stretch", key=f"del_ok_{todo_id}"):
        delete_todo(todo_id)
        st.rerun()
    if cancel_col.button("취소", width="stretch", key=f"del_cancel_{todo_id}"):
        st.rerun()


# ---------------------------------------------------------------- 스타일
CSS = """
<style>
:root, html, body, .stApp { color-scheme: light; }

/* 달력 날짜 칸: 높이를 맞추고 글자는 줄바꿈해 모두 보이게 */
[class*="st-key-cal_"] button {
    min-height: 5.6rem;
    padding: 0.4rem 0.2rem;
    align-items: flex-start;
    border-radius: 0.9rem;
}
[class*="st-key-cal_"] button p,
[class*="st-key-cal_"] button div {
    white-space: pre-line;
    overflow: visible;
    text-overflow: clip;
    line-height: 1.35;
    text-align: center;
}
/* 오늘 칸: 두꺼운 점선 테두리로 구분 */
.st-key-cal_today button { border: 2px dashed #1F6F78; }
.st-key-cal_today button[kind="secondary"] { background: #E6F2F3; color: #1E2A2E; }

.cal-weekday { text-align: center; font-weight: 600; color: inherit; padding: 0.2rem 0; }
.cal-weekday.sun { color: #C0392B; }
.cal-weekday.sat { color: #2E6DB4; }
.cal-blank { min-height: 5.6rem; }
.cal-month { text-align: center; font-size: 1.6rem; font-weight: 700; margin: 0.15rem 0 0; }

/* 할 일 줄 */
.todo-title { font-size: 1.05rem; line-height: 1.5; padding-top: 0.35rem;
              white-space: normal; word-break: keep-all; overflow-wrap: anywhere; }
.todo-title.done { text-decoration: line-through; color: #9AA6AA; }
.todo-confirm-title { padding: 0.6rem 0.8rem; background: #F2F6F7; color: #1E2A2E; border-radius: 0.5rem;
                      overflow-wrap: anywhere; margin-bottom: 0.8rem; }
.todo-summary { font-size: 1.05rem; color: inherit; margin: -0.3rem 0 0.4rem; }

/* 수정·삭제 버튼 글자가 잘리지 않게 */
[class*="st-key-edit_btn_"] button p, [class*="st-key-del_btn_"] button p {
    white-space: nowrap; overflow: visible; text-overflow: clip;
}
[class*="st-key-edit_btn_"] button, [class*="st-key-del_btn_"] button {
    min-width: 3.6rem; padding-left: 0.4rem; padding-right: 0.4rem;
}
</style>
"""


# ---------------------------------------------------------------- 화면 그리기
def render_add_row() -> None:
    title_col, due_col, btn_col = st.columns([5, 2, 1], vertical_alignment="bottom")
    title_col.text_input("할 일 제목", key="new_title", placeholder="예: 과제 2번 제출하기")
    due_col.date_input("마감 날짜", key="new_due", format="YYYY/MM/DD")
    btn_col.button("추가", type="primary", width="stretch", on_click=on_add)
    if st.session_state.add_warning:
        st.warning(EMPTY_TITLE_MSG)
        st.session_state.add_warning = False


def render_calendar() -> None:
    year, month = st.session_state.view_year, st.session_state.view_month
    selected: date = st.session_state.selected
    today = date.today()

    prev_col, label_col, next_col, today_col = st.columns([1.2, 2, 1.2, 1], vertical_alignment="center")
    prev_col.button("◀ 이전 달", width="stretch", on_click=on_move_month, args=(-1,))
    label_col.markdown(f'<div class="cal-month">{year}년 {month}월</div>', unsafe_allow_html=True)
    next_col.button("다음 달 ▶", width="stretch", on_click=on_move_month, args=(1,))
    today_col.button("오늘로", width="stretch", on_click=on_pick_day, args=(today,))

    head = st.columns(7)
    for i, name in enumerate(WEEKDAYS_SUN_FIRST):
        extra = " sun" if i == 0 else (" sat" if i == 6 else "")
        head[i].markdown(f'<div class="cal-weekday{extra}">{name}</div>', unsafe_allow_html=True)

    counts = counts_in_month(year, month)
    weeks = calendar.Calendar(firstweekday=6).monthdayscalendar(year, month)
    for week in weeks:
        cols = st.columns(7)
        for col, day_num in zip(cols, week):
            if day_num == 0:
                col.markdown('<div class="cal-blank"></div>', unsafe_allow_html=True)
                continue
            day = date(year, month, day_num)
            lines = [str(day_num)]
            if day == today:
                lines.append("오늘")
            n = counts.get(day.isoformat(), 0)
            if n:
                lines.append(f"{n}개")
            key = "cal_today" if day == today else f"cal_{day.isoformat()}"
            col.button(
                "\n".join(lines),
                key=key,
                type="primary" if day == selected else "secondary",
                width="stretch",
                on_click=on_pick_day,
                args=(day,),
            )


def render_day_list() -> None:
    selected: date = st.session_state.selected
    st.subheader(date_heading(selected))

    todos = todos_on(selected)
    done_count = sum(1 for t in todos if t["done"])
    st.markdown(
        f'<div class="todo-summary">완료 {done_count}개 / 전체 {len(todos)}개</div>',
        unsafe_allow_html=True,
    )
    view = st.radio("보기", VIEW_OPTIONS, index=0, horizontal=True, key="view")

    if not todos:
        st.info("이 날짜에는 할 일이 없습니다.")
        return

    if view == "진행 중":
        shown = [t for t in todos if not t["done"]]
        empty_msg = "진행 중인 할 일이 없습니다."
    elif view == "완료":
        shown = [t for t in todos if t["done"]]
        empty_msg = "완료한 할 일이 없습니다."
    else:
        shown, empty_msg = todos, ""

    if not shown:
        st.info(empty_msg)
        return

    for todo in shown:
        todo_id = todo["id"]
        with st.container(border=True):
            check_col, title_col, edit_col, del_col = st.columns(
                [0.5, 6, 1.5, 1.5], vertical_alignment="top"
            )
            check_col.checkbox(
                "완료",
                value=bool(todo["done"]),
                key=f"done_{todo_id}",
                label_visibility="collapsed",
                on_change=on_toggle,
                args=(todo_id,),
            )
            cls = "todo-title done" if todo["done"] else "todo-title"
            title_col.markdown(f'<div class="{cls}">{escape(todo["title"])}</div>', unsafe_allow_html=True)
            if edit_col.button("수정", key=f"edit_btn_{todo_id}", width="stretch"):
                edit_dialog(todo)
            if del_col.button("삭제", key=f"del_btn_{todo_id}", width="stretch"):
                delete_dialog(todo)


def main() -> None:
    st.set_page_config(page_title="할 일", page_icon="🗓️", layout="wide")
    init_db()
    init_state()
    st.markdown(CSS, unsafe_allow_html=True)

    st.title("할 일")
    render_add_row()

    cal_col, list_col = st.columns([1.35, 1], gap="large")
    with cal_col:
        render_calendar()
    with list_col:
        render_day_list()


main()
