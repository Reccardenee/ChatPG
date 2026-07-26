import streamlit as st
import httpx
from pathlib import Path

st.set_page_config(
    page_title="ARE — AI Roleplay Engine",
    page_icon="🎭",
    layout="wide",
    initial_sidebar_state="expanded",
)

ASSETS_DIR = Path(__file__).parent / "assets"
with open(ASSETS_DIR / "style.css") as f:
    st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

from components.sidebar import render_sidebar
with st.sidebar:
    render_sidebar()

import api
from components.cards import metric_card

st.title("Dashboard")
st.caption("Overview of your roleplay world")

try:
    chars = api.list_characters()
except Exception as e:
    st.error(f"Failed to load data: {e}")
    st.stop()

char_count = len(chars)
scene_count = 0
memory_count = 0
message_count = 0
active_scenes = 0
recent_activity = []

for char in chars:
    try:
        scenes = api.list_scenes(char["id"])
        scene_count += len(scenes)
        active_scenes += sum(1 for s in scenes if s.get("status") == "active")
    except Exception:
        pass
    try:
        mems = api.list_memories(char["id"])
        memory_count += len(mems)
    except Exception:
        pass
    try:
        msgs = api.get_messages(f"char_{char['id']}")
        message_count += len(msgs)
        if msgs:
            last = msgs[-1]
            recent_activity.append((char["name"], last.get("content", "")[:80], last.get("created_at", "")))
    except Exception:
        pass

recent_activity.sort(key=lambda x: x[2], reverse=True)

col1, col2, col3, col4 = st.columns(4)
with col1: metric_card(char_count, "Characters")
with col2: metric_card(scene_count, "Scenes", f"{active_scenes} active")
with col3: metric_card(message_count, "Messages")
with col4: metric_card(memory_count, "Memories")

st.markdown("---")

col1, col2 = st.columns(2)
with col1:
    st.markdown("### Quick Actions")
    if st.button("+ New Character", use_container_width=True):
        st.switch_page("pages/characters.py")
    if st.button("+ New Scene", use_container_width=True):
        st.switch_page("pages/scenes.py")
    if st.button("Start Chatting", use_container_width=True):
        st.switch_page("pages/chat.py")

with col2:
    st.markdown("### Recent Activity")
    if recent_activity:
        for name, content, ts in recent_activity[:5]:
            with st.container(border=True):
                st.markdown(f"**{name}**")
                st.caption(content)
                if ts:
                    st.caption(ts[:16])
    else:
        st.info("No activity yet. Start a conversation!")

if chars:
    st.markdown("### Characters Overview")
    cols = st.columns(4)
    for i, char in enumerate(chars[:12]):
        with cols[i % 4]:
            color_hash = sum(ord(c) for c in char.get("name", "?")) % 360
            avatar_color = f"hsl({color_hash}, 60%, 50%)"
            initial = char.get("name", "?")[0].upper()
            st.markdown(
                f"<div style='text-align:center;padding:0.5rem'>"
                f"<div class='avatar-circle' style='background:{avatar_color};margin:0 auto'>{initial}</div>"
                f"<div style='font-size:0.8rem'>{char['name']}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )
