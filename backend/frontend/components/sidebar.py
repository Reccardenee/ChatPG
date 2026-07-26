import streamlit as st
import httpx

import api


def render_sidebar():
    st.markdown(
        "<div class='sidebar-header'>"
        "<h2>🎭 ARE</h2>"
        "<div class='subtitle'>AI Roleplay Engine</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    try:
        r = httpx.get(api.API_BASE + "/health", timeout=5)
        if r.status_code == 200:
            st.success("Backend: connected")
        else:
            st.error("Backend: unhealthy")
    except Exception:
        st.error("Backend: unreachable")

    llm_status = api.health_llm()
    if llm_status.get("status") == "ok":
        st.success(f"LLM: {llm_status.get('provider', 'connected')}")
    elif llm_status.get("status") == "error":
        st.warning("LLM: unreachable")
    else:
        st.error("LLM: unknown")

    st.caption("v0.5.0 · Local-first")
