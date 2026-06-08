import streamlit as st

st.set_page_config(
    page_title="ARE — AI Roleplay Engine",
    page_icon="🎭",
    layout="wide",
    initial_sidebar_state="expanded",
)

with open("assets/style.css") as f:
    st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

with st.sidebar:
    st.markdown(
        "<div class='sidebar-header'>"
        "<h2>🎭 ARE</h2>"
        "<div class='subtitle'>AI Roleplay Engine</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    pages = {
        "Dashboard": "pages.dashboard",
        "Characters": "pages.characters",
        "Scenes": "pages.scenes",
        "Chat": "pages.chat",
        "Memories": "pages.memories",
    }

    selection = st.radio("Navigate", list(pages.keys()), label_visibility="collapsed")

    st.markdown("---")

    try:
        import httpx
        r = httpx.get("http://localhost:8000/health", timeout=5)
        if r.status_code == 200:
            st.success("Backend: connected")
        else:
            st.error("Backend: unhealthy")
    except Exception:
        st.error("Backend: unreachable")

    st.caption("v0.5.0 · Local-first")

page = pages[selection]
module = __import__(page, fromlist=["show"])
module.show()
