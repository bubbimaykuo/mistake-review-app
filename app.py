import base64
import io
import random
import time
from datetime import datetime

import gspread
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from google.oauth2.service_account import Credentials
from PIL import Image, ImageOps

st.set_page_config(page_title="國中錯題複習系統", page_icon="📝", layout="centered")

# 各年級學期對應科目
SUBJECT_MAP = {
    "七上": ["國文", "英語", "數學", "生物", "歷史", "地理", "公民"],
    "七下": ["國文", "英語", "數學", "生物", "歷史", "地理", "公民"],
    "八上": ["國文", "英語", "數學", "理化", "歷史", "地理", "公民"],
    "八下": ["國文", "英語", "數學", "理化", "歷史", "地理", "公民"],
    "九上": ["國文", "英語", "數學", "理化", "地科", "歷史", "地理", "公民"],
    "九下": ["國文", "英語", "數學", "理化", "地科", "歷史", "地理", "公民"],
}

CHEER_PHRASES = [
    "答對了，太棒了！",
    "漂亮，這題過關囉！",
    "完全正確，繼續保持！",
    "太厲害了，難不倒你！",
]


@st.cache_resource
def get_spreadsheet():
    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    creds = Credentials.from_service_account_info(
        st.secrets["gcp_service_account"], scopes=scopes
    )
    client = gspread.authorize(creds)
    return client.open_by_url(st.secrets["spreadsheet_url"])


def load_exams():
    ws = get_spreadsheet().worksheet("Exams")
    records = ws.get_all_records()
    return pd.DataFrame(records) if records else pd.DataFrame(columns=["exam_name", "grade_term", "created_at"])


def load_mistakes():
    ws = get_spreadsheet().worksheet("Mistakes")
    records = ws.get_all_records()
    return pd.DataFrame(records) if records else pd.DataFrame(
        columns=["id", "exam_name", "subject", "image_b64", "answer", "note"]
    )


def compress_image_to_base64(uploaded_file, max_chars=48000):
    img = Image.open(uploaded_file)
    img = ImageOps.exif_transpose(img).convert("RGB")  # 自動修正手機直拍旋轉

    width = min(img.width, 900)
    quality = 75
    while True:
        ratio = width / float(img.width)
        resized = img.resize((width, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        resized.save(buf, format="JPEG", quality=quality, optimize=True)
        b64_str = base64.b64encode(buf.getvalue()).decode("utf-8")
        if len(b64_str) <= max_chars or (width <= 360 and quality <= 35):
            return b64_str
        if quality > 40:
            quality -= 10
        else:
            width = int(width * 0.85)


def play_cheer_sound(phrase=None):
    text = phrase or random.choice(CHEER_PHRASES)
    nonce = time.time()
    html_code = f"""
    <!-- {nonce} -->
    <script>
    (function() {{
        try {{
            const AudioCtx = window.AudioContext || window.webkitAudioContext;
            const ctx = new AudioCtx();
            const notes = [523.25, 659.25, 783.99, 1046.50];
            notes.forEach((freq, i) => {{
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.type = "triangle";
                osc.frequency.setValueAtTime(freq, ctx.currentTime + i * 0.08);
                gain.gain.setValueAtTime(0.18, ctx.currentTime + i * 0.08);
                gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + i * 0.08 + 0.25);
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.start(ctx.currentTime + i * 0.08);
                osc.stop(ctx.currentTime + i * 0.08 + 0.25);
            }});
        }} catch (e) {{}}
        try {{
            if ('speechSynthesis' in window) {{
                window.speechSynthesis.cancel();
                const utter = new SpeechSynthesisUtterance("{text}");
                utter.lang = "zh-TW";
                utter.rate = 1.1;
                window.speechSynthesis.speak(utter);
            }}
        }} catch (e) {{}}
    }})();
    </script>
    """
    components.html(html_code, height=0)


def reset_quiz():
    for key in [
        "quiz_active", "quiz_finished", "current_round", "next_round",
        "round_num", "current_idx", "answered", "revealed", "last_result",
        "play_sound", "quiz_exam", "quiz_subject"
    ]:
        st.session_state.pop(key, None)


# --- 側邊欄：段考切換與建立 ---
st.sidebar.title("📚 段考專案切換")
exams_df = load_exams()

with st.sidebar.expander("➕ 建立新段考", expanded=exams_df.empty):
    new_exam_name = st.text_input("段考獨立名稱", placeholder="例如：115七上第一次段考")
    new_grade_term = st.selectbox("選擇年級與學期", list(SUBJECT_MAP.keys()))
    if st.button("建立段考", type="primary", use_container_width=True):
        name_clean = new_exam_name.strip()
        if not name_clean:
            st.warning("請輸入段考名稱")
        elif not exams_df.empty and name_clean in exams_df["exam_name"].values:
            st.warning("這個段考名稱已經存在囉！")
        else:
            ws = get_spreadsheet().worksheet("Exams")
            ws.append_row([name_clean, new_grade_term, datetime.now().strftime("%Y-%m-%d")])
            st.success(f"已建立「{name_clean}」！")
            st.rerun()

if exams_df.empty:
    st.title("📝 國中錯題複習系統")
    st.info("👈 請先從左側選單建立第一個段考名稱（例如：115七上第一次段考），即可開始上傳與複習錯題！")
    st.stop()

exam_list = exams_df["exam_name"].tolist()[::-1]  # 最新的段考排在最上面
selected_exam = st.sidebar.selectbox("目前使用中的段考", exam_list)
grade_term = exams_df.loc[exams_df["exam_name"] == selected_exam, "grade_term"].iloc[0]
subjects = SUBJECT_MAP.get(grade_term, SUBJECT_MAP["七上"])

st.sidebar.caption(f"年級學期：{grade_term}")

# 主標題
st.title(f"📝 {selected_exam}")

tab_review, tab_upload, tab_manage = st.tabs(["🎯 錯題複習", "📸 拍照上傳", "📋 題庫檢視"])

# ==========================================
# 分頁一：錯題複習
# ==========================================
with tab_review:
    if st.session_state.get("play_sound"):
        play_cheer_sound()
        st.session_state["play_sound"] = False

    mistakes_df = load_mistakes()
    exam_mistakes = mistakes_df[mistakes_df["exam_name"] == selected_exam]

    # 若還沒開始測驗，顯示選科畫面
    if not st.session_state.get("quiz_active"):
        review_subject = st.selectbox("選擇要複習的科目", subjects, key="select_review_subject")
        sub_df = exam_mistakes[exam_mistakes["subject"] == review_subject]
        st.write(f"目前「**{review_subject}**」共有 **{len(sub_df)}** 題錯題。")

        if len(sub_df) == 0:
            st.info("這個科目還沒有錯題，可以切換到「📸 拍照上傳」新增喔！")
        else:
            if st.button("🚀 開始刷題（答錯會考到對為止）", type="primary", use_container_width=True):
                q_list = sub_df.to_dict("records")
                random.shuffle(q_list)
                st.session_state["quiz_active"] = True
                st.session_state["quiz_finished"] = False
                st.session_state["current_round"] = q_list
                st.session_state["next_round"] = []
                st.session_state["round_num"] = 1
                st.session_state["current_idx"] = 0
                st.session_state["answered"] = False
                st.session_state["revealed"] = False
                st.session_state["last_result"] = None
                st.session_state["quiz_exam"] = selected_exam
                st.session_state["quiz_subject"] = review_subject
                st.rerun()

    # 全部過關畫面
    elif st.session_state.get("quiz_finished"):
        st.balloons()
        st.success(f"🏆 太神啦！「{st.session_state['quiz_subject']}」所有錯題已全部答對過關！")
        if st.button("🔄 返回選科畫面", type="primary", use_container_width=True):
            reset_quiz()
            st.rerun()

    # 作答進行中
    else:
        # 若中途切換段考，自動重置測驗
        if st.session_state.get("quiz_exam") != selected_exam:
            reset_quiz()
            st.rerun()

        cur_round = st.session_state["current_round"]
        idx = st.session_state["current_idx"]
        round_num = st.session_state["round_num"]
        next_cnt = len(st.session_state["next_round"])
        q = cur_round[idx]

        col_info, col_exit = st.columns([4, 1])
        with col_info:
            st.caption(
                f"科目：{st.session_state['quiz_subject']} ｜ 第 {round_num} 輪 ｜ "
                f"第 {idx + 1} / {len(cur_round)} 題"
                + (f" ｜ 待重考：{next_cnt} 題" if next_cnt > 0 else "")
            )
        with col_exit:
            if st.button("結束"):
                reset_quiz()
                st.rerun()

        st.progress((idx + 1) / len(cur_round))

        # 顯示題目照片
        try:
            img_bytes = base64.b64decode(q["image_b64"])
            st.image(img_bytes, use_container_width=True)
        except Exception:
            st.error("圖片載入失敗")

        correct_ans = str(q["answer"]).strip()
        note_text = str(q.get("note", "")).strip()

        if not st.session_state["answered"]:
            if not st.session_state["revealed"]:
                user_ans = st.text_input(
                    "輸入答案（選擇題直接填代號，不分大小寫）",
                    key=f"ans_input_{round_num}_{idx}",
                )
                c1, c2 = st.columns(2)
                with c1:
                    if st.button("送出核對", type="primary", use_container_width=True):
                        if user_ans.strip().upper() == correct_ans.upper():
                            st.session_state["answered"] = True
                            st.session_state["last_result"] = "correct"
                            st.session_state["play_sound"] = True
                        else:
                            st.session_state["answered"] = True
                            st.session_state["last_result"] = "wrong"
                            st.session_state["next_round"].append(q)
                        st.rerun()
                with c2:
                    if st.button("直接看答案（自評用）", use_container_width=True):
                        st.session_state["revealed"] = True
                        st.rerun()
            else:
                st.info(f"**正確答案：** {correct_ans}")
                if note_text:
                    st.caption(f"💡 筆記：{note_text}")
                c1, c2 = st.columns(2)
                with c1:
                    if st.button("✅ 我會了（答對）", type="primary", use_container_width=True):
                        st.session_state["answered"] = True
                        st.session_state["last_result"] = "correct"
                        st.session_state["play_sound"] = True
                        st.rerun()
                with c2:
                    if st.button("❌ 還不熟（下一輪再考）", use_container_width=True):
                        st.session_state["answered"] = True
                        st.session_state["last_result"] = "wrong"
                        st.session_state["next_round"].append(q)
                        st.rerun()
        else:
            if st.session_state["last_result"] == "correct":
                st.success(f"🎉 答對了！正確答案：{correct_ans}")
            else:
                st.error(f"沒關係，這題先排入下一輪重考！正確答案：**{correct_ans}**")
            if note_text:
                st.caption(f"💡 筆記：{note_text}")

            is_last = idx + 1 >= len(cur_round)
            btn_label = "進入下一輪 / 完成 ➡️" if is_last else "下一題 ➡️"
            if st.button(btn_label, type="primary", use_container_width=True):
                st.session_state["answered"] = False
                st.session_state["revealed"] = False
                st.session_state["last_result"] = None
                if not is_last:
                    st.session_state["current_idx"] += 1
                elif len(st.session_state["next_round"]) > 0:
                    random.shuffle(st.session_state["next_round"])
                    st.session_state["current_round"] = st.session_state["next_round"]
                    st.session_state["next_round"] = []
                    st.session_state["current_idx"] = 0
                    st.session_state["round_num"] += 1
                else:
                    st.session_state["quiz_finished"] = True
                    st.session_state["play_sound"] = True
                st.rerun()

# ==========================================
# 分頁二：拍照上傳
# ==========================================
with tab_upload:
    st.subheader("新增錯題")
    up_subject = st.selectbox("選擇科目", subjects, key="upload_subject")
    uploaded_file = st.file_uploader(
        "拍照或從相簿選擇考卷錯題", type=["jpg", "jpeg", "png", "webp"]
    )

    if uploaded_file is not None:
        st.image(uploaded_file, caption="預覽題目照片", use_container_width=True)

    up_answer = st.text_input("正確答案（必填）", placeholder="例如：C 或 12")
    up_note = st.text_area("錯題解析 / 提醒（選填）", placeholder="寫下為什麼錯，考前一看就懂")

    if st.button("💾 儲存這道錯題", type="primary", use_container_width=True):
        if uploaded_file is None:
            st.warning("請先拍照或選擇一張題目照片！")
        elif not up_answer.strip():
            st.warning("請輸入正確答案！")
        else:
            with st.spinner("壓縮照片並儲存中..."):
                b64_img = compress_image_to_base64(uploaded_file)
                q_id = datetime.now().strftime("%Y%m%d%H%M%S%f")[:17]
                ws = get_spreadsheet().worksheet("Mistakes")
                ws.append_row([
                    q_id,
                    selected_exam,
                    up_subject,
                    b64_img,
                    up_answer.strip(),
                    up_note.strip(),
                ])
            st.success(f"✅ 已存進「{selected_exam} - {up_subject}」！可以繼續拍下一題。")

# ==========================================
# 分頁三：題庫檢視與刪除
# ==========================================
with tab_manage:
    st.subheader("本段考錯題一覽")
    mistakes_df = load_mistakes()
    exam_mistakes = mistakes_df[mistakes_df["exam_name"] == selected_exam]

    if exam_mistakes.empty:
        st.info("這個段考目前還沒有任何錯題。")
    else:
        filter_sub = st.selectbox("篩選科目", ["全部"] + subjects)
        view_df = exam_mistakes if filter_sub == "全部" else exam_mistakes[exam_mistakes["subject"] == filter_sub]
        st.write(f"共 {len(view_df)} 題")

        for _, row in view_df.iterrows():
            with st.expander(f"[{row['subject']}] 答案：{row['answer']} （編號 {row['id']}）"):
                try:
                    st.image(base64.b64decode(row["image_b64"]), use_container_width=True)
                except Exception:
                    st.write("圖片無法顯示")
                if str(row.get("note", "")).strip():
                    st.write(f"💡 筆記：{row['note']}")
                if st.button("🗑️ 刪除此題", key=f"del_{row['id']}"):
                    ws = get_spreadsheet().worksheet("Mistakes")
                    cell = ws.find(str(row["id"]))
                    if cell:
                        ws.delete_rows(cell.row)
                        st.success("已刪除！")
                        st.rerun()
