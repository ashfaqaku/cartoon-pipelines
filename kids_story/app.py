"""Kids Story Studio — main entry page.

Two buttons: launch Kids Story Studio (Section 1) or open the existing
News Cartoon Pipeline. Independent of news_cartoon/ — no imports from it.
"""

import streamlit as st

st.set_page_config(page_title="Cartoon Pipelines", page_icon="🎬", layout="centered")

st.title("🎬 Cartoon Pipelines")
st.caption("Choose a program to run")

col1, col2 = st.columns(2)

with col1:
    if st.button("🆕 Kids Story Studio", use_container_width=True):
        st.switch_page("pages/1_Story_Input.py")

with col2:
    if st.button("📰 News Cartoon Pipeline", use_container_width=True):
        st.info("Run the existing pipeline: `streamlit run news-cartoon/app.py`")

st.divider()
st.caption("Repo: github.com/ashfaqaku/cartoon-pipelines")
