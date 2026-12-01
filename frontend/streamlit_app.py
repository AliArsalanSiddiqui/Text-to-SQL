"""Streamlit frontend.   streamlit run frontend/streamlit_app.py

Two modes:
  * BACKEND_URL set  -> calls the deployed FastAPI service (POST /ask)
  * BACKEND_URL empty -> runs the pipeline in-process (use this on Streamlit Community Cloud,
    with DATABASE_URL_RO / GEMINI_API_KEY in st.secrets)
"""
import os
import sys

import pandas as pd
import requests
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Streamlit Cloud keeps secrets in st.secrets -> expose them as env vars before importing src.*
try:
    for k, v in st.secrets.items():
        if isinstance(v, str):
            os.environ.setdefault(k, v)
except Exception:
    pass

BACKEND_URL = os.getenv("BACKEND_URL", "").rstrip("/")   # empty -> in-process mode

from src.service import EXAMPLE_QUESTIONS, answer  # noqa: E402

st.set_page_config(page_title="Sawal Poochein - Olist SQL Assistant", page_icon="🛒", layout="wide")
st.title("🛒 Sawal poochein, jawab payein")
st.caption("Olist e-commerce data par Roman Urdu (ya English) mein sawal likhein. "
           "AI SQL banata hai, database se jawab laata hai, aur aap SQL khud bhi dekh sakte hain.")


def ask_api(question: str, explain: bool) -> dict:
    if BACKEND_URL:
        r = requests.post(f"{BACKEND_URL}/ask", json={"question": question, "explain": explain}, timeout=120)
        if r.status_code == 429:
            return {"status": "invalid", "message": r.json().get("detail", "Bohat zyada requests.")}
        r.raise_for_status()
        return r.json()
    return answer(question, explain=explain)


if "question" not in st.session_state:
    st.session_state.question = ""

with st.sidebar:
    st.subheader("Misaal ke sawal")
    for ex in EXAMPLE_QUESTIONS:
        if st.button(ex, use_container_width=True):
            st.session_state.question = ex
    explain = st.toggle("Roman Urdu mein wazahat (explanation)", value=True)
    st.markdown("---")
    st.caption("Sirf SELECT queries chalti hain (read-only database, row limit aur timeout ke saath).")

question = st.text_input("Aap ka sawal", key="question", placeholder="Mera sawal: kitne orders deliver ho chuke hain?")
go = st.button("Jawab dikhao", type="primary")

if go and question.strip():
    with st.spinner("SQL ban raha hai..."):
        try:
            out = ask_api(question.strip(), explain)
        except Exception as e:  # network / backend asleep
            st.error(f"Server se rabta nahi ho saka (free server so raha ho sakta hai, 30-60 second baad dobara try karein). {e}")
            st.stop()

    status = out.get("status")
    if status != "ok":
        (st.warning if status in ("unanswerable", "invalid") else st.error)(out.get("message", "Masla aaya."))
        if out.get("sql"):
            with st.expander("Generated SQL"):
                st.code(out["sql"], language="sql")
        if out.get("detail"):
            st.caption(f"Detail: {out['detail']}")
        st.stop()

    if out.get("explanation"):
        st.success(out["explanation"])
    df = pd.DataFrame(out["rows"], columns=out["columns"])
    st.dataframe(df, use_container_width=True, hide_index=True)
    if out.get("truncated"):
        st.info(f"Sirf pehli {out['row_count']} rows dikhayi gayi hain.")

    chart = out.get("chart")
    if chart and chart["x"] in df and chart["y"] in df:
        plot_df = df.set_index(chart["x"])[[chart["y"]]]
        (st.line_chart if chart["type"] == "line" else st.bar_chart)(plot_df)

    with st.expander("Generated SQL dikhayein"):
        st.code(out["sql"], language="sql")
    st.caption(f"{out['row_count']} rows · {out['latency_s']}s · {out['tokens']} tokens · retries: {out['retries']}")
