"""Streamlit frontend (English / Roman Urdu).   streamlit run frontend/streamlit_app.py

Two modes:
  * BACKEND_URL set   -> calls the deployed FastAPI service (POST /ask)
  * BACKEND_URL empty -> runs the pipeline in-process (use this on Streamlit Community Cloud,
    with DATABASE_URL_RO / GEMINI_API_KEY etc. in st.secrets)
"""
import os
import sys

import pandas as pd
import requests
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:  # Streamlit Cloud keeps secrets in st.secrets -> expose them as env vars before importing src.*
    for k, v in st.secrets.items():
        if isinstance(v, str):
            os.environ.setdefault(k, v)
except Exception:
    pass

BACKEND_URL = os.getenv("BACKEND_URL", "").rstrip("/")   # empty -> in-process mode

from src.service import EXAMPLES, answer  # noqa: E402

T = {
    "en": dict(
        title="Ask your data anything.", sub="Ask about the Olist e-commerce database in English or Roman Urdu. "
        "You get the answer, a chart and the exact SQL behind it.", lang="Language", examples="Try one of these",
        explain="Explain the result in words", safe="Read-only database · SELECT queries only", placeholder="e.g. How many orders were delivered?",
        ask="Get answer", spinner="Writing SQL…", answer="Answer", results="Results", chart="Chart", sql="Show the SQL",
        rows="rows", tokens="tokens", retries="retries", truncated="Only the first {n} rows are shown.", empty="The query ran but returned no rows.",
        network="Could not reach the server. The free server may be waking up: wait 30–60 seconds and try again.",
        footer="Answers come from an AI model. Check the SQL before relying on a number."),
    "ur": dict(
        title="Apne data se kuch bhi poochein.", sub="Olist e-commerce database ke baare mein Roman Urdu ya English mein sawal likhein. "
        "Jawab, chart aur woh SQL milta hai jis se jawab bana.", lang="Language", examples="Inmein se koi try karein",
        explain="Result ko words mein explain karo", safe="Read-only database · sirf SELECT queries", placeholder="Example: Kitne orders deliver ho chuke hain?",
        ask="Jawab dikhao", spinner="SQL ban raha hai…", answer="Jawab", results="Result", chart="Chart", sql="SQL dekhein",
        rows="rows", tokens="tokens", retries="retries", truncated="Sirf pehli {n} rows show ki gayi hain.", empty="Query chali lekin koi row nahi mili.",
        network="Server se connect nahi ho saka. Free server sleep mode mein ho sakta hai: 30–60 second wait karke dobara try karein.",
        footer="Answers AI model generate karta hai. Kisi number par depend karne se pehle SQL check kar lein."),
}

st.set_page_config(page_title="Ask Olist", page_icon="🗄️", layout="centered")
st.markdown("""
<style>
  .block-container { max-width: 900px; padding-top: 2rem; }
  h1 { font-family: Georgia, 'Times New Roman', serif; letter-spacing: -.01em; margin-bottom: .2rem; }
  .sub { color: #62706b; font-size: 1.05rem; margin-bottom: 1.2rem; }
  .pill { display: inline-block; font-size: .82rem; color: #62706b; border: 1px solid #ddd7c8; border-radius: 999px; padding: 2px 12px; margin: 0 6px 8px 0; }
  .answer { border-left: 4px solid #0f6b57; background: rgba(15,107,87,.08); padding: .9rem 1.1rem; border-radius: 8px; font-size: 1.08rem; }
  div.stButton > button[kind="primary"] { background: #0f6b57; border: 0; font-weight: 700; }
</style>""", unsafe_allow_html=True)

with st.sidebar:
    choice = st.radio("🌐 Language", ["English", "Roman Urdu"], horizontal=True)
lang = "en" if choice == "English" else "ur"
tx = T[lang]

st.title(tx["title"])
st.markdown(f"<div class='sub'>{tx['sub']}</div>", unsafe_allow_html=True)

if "question" not in st.session_state:
    st.session_state.question = ""
with st.sidebar:
    st.subheader(tx["examples"])
    for ex in EXAMPLES[lang]:
        if st.button(ex, use_container_width=True, key=f"{lang}-{ex}"):
            st.session_state.question = ex
    explain = st.toggle(tx["explain"], value=True)
    st.caption(tx["safe"])


def ask_api(question: str) -> dict:
    if BACKEND_URL:
        r = requests.post(f"{BACKEND_URL}/ask", json={"question": question, "explain": explain, "lang": lang}, timeout=120)
        if r.status_code == 429:
            return {"status": "invalid", "message": r.json().get("detail", "Too many requests.")}
        r.raise_for_status()
        return r.json()
    return answer(question, explain=explain, lang=lang)


c1, c2 = st.columns([5, 1])
question = c1.text_input("q", key="question", placeholder=tx["placeholder"], label_visibility="collapsed")
go = c2.button(tx["ask"], type="primary", use_container_width=True)

if go and question.strip():
    with st.spinner(tx["spinner"]):
        try:
            out = ask_api(question.strip())
        except Exception as e:
            st.error(f"{tx['network']} ({e})")
            st.stop()

    if out.get("status") != "ok":
        (st.warning if out.get("status") in ("unanswerable", "invalid") else st.error)(out.get("message") or "Error")
        if out.get("sql"):
            with st.expander(tx["sql"], expanded=True):
                st.code(out["sql"], language="sql")
        st.stop()

    if out.get("explanation"):
        st.markdown(f"<div class='answer'>{out['explanation']}</div>", unsafe_allow_html=True)
        st.write("")
    st.markdown(
        f"<span class='pill'>{out['row_count']} {tx['rows']}</span><span class='pill'>{out['latency_s']}s</span>"
        f"<span class='pill'>{out['tokens']} {tx['tokens']}</span><span class='pill'>{out['retries']} {tx['retries']}</span>",
        unsafe_allow_html=True)

    df = pd.DataFrame(out["rows"], columns=out["columns"])
    st.subheader(tx["results"])
    if df.empty:
        st.info(tx["empty"])
    else:
        st.dataframe(df, use_container_width=True, hide_index=True)
    if out.get("truncated"):
        st.caption(tx["truncated"].format(n=out["row_count"]))

    chart = out.get("chart")
    if chart and chart["x"] in df and chart["y"] in df:
        st.subheader(tx["chart"])
        plot_df = df.set_index(chart["x"])[[chart["y"]]]
        (st.line_chart if chart["type"] == "line" else st.bar_chart)(plot_df, color="#0f6b57")

    with st.expander(tx["sql"]):
        st.code(out["sql"], language="sql")

st.divider()
st.caption(tx["footer"])
