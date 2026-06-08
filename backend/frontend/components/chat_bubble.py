import streamlit as st
from typing import Optional
from datetime import datetime, timezone


def render_message(role: str, content: str, name: Optional[str] = None, timestamp: Optional[str] = None):
    if role == "dm":
        bubble_class = "dm"
        label = f"**{name or 'DM'}** *(command)*"
    elif role == "narrate":
        bubble_class = "narrate"
        label = "**Narration**"
    elif role == "user":
        bubble_class = "user"
        label = "**You**"
        name = "You"
    else:
        bubble_class = "assistant"
        label = f"**{name or 'NPC'}**"

    color_hash = sum(ord(c) for c in (name or "?")) % 360
    avatar_color = f"hsl({color_hash}, 60%, 50%)"
    initial = (name or "?")[0].upper()

    cols = st.columns([1, 10])
    with cols[0]:
        st.markdown(
            f"<div class='avatar-circle' style='background:{avatar_color};width:32px;height:32px;font-size:0.75rem;'>{initial}</div>",
            unsafe_allow_html=True,
        )
    with cols[1]:
        st.markdown(f"<div class='chat-bubble {bubble_class}'>", unsafe_allow_html=True)
        st.markdown(f"{label}")
        st.markdown(content)
        if timestamp:
            try:
                dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                delta = datetime.now(timezone.utc) - dt
                mins = int(delta.total_seconds() / 60)
                if mins < 1:
                    time_str = "just now"
                elif mins < 60:
                    time_str = f"{mins}m ago"
                else:
                    time_str = f"{mins // 60}h ago"
                st.caption(time_str)
            except Exception:
                pass
        st.markdown("</div>", unsafe_allow_html=True)
