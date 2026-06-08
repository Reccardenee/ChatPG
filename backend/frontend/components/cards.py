import streamlit as st
from typing import Optional


def character_card(char: dict, key: str):
    color_hash = sum(ord(c) for c in char.get("name", "?")) % 360
    avatar_color = f"hsl({color_hash}, 60%, 50%)"
    initial = char.get("name", "?")[0].upper()

    with st.container(border=True):
        cols = st.columns([1, 3, 1])
        with cols[0]:
            st.markdown(
                f"<div class='avatar-circle' style='background:{avatar_color}'>{initial}</div>",
                unsafe_allow_html=True,
            )
        with cols[1]:
            st.markdown(f"**{char.get('name', 'Unknown')}**")
            details = []
            if char.get("race"):
                details.append(char["race"])
            if char.get("character_class"):
                details.append(char["character_class"])
            if char.get("alignment"):
                details.append(char["alignment"])
            if details:
                st.caption(" · ".join(details))
        with cols[2]:
            if st.button("✕", key=f"del_{key}"):
                return "delete"


def scene_card(scene: dict, key: str):
    status = scene.get("status", "active")
    name = scene.get("name", "Unnamed Scene")
    desc = scene.get("description", "")

    with st.container(border=True):
        cols = st.columns([3, 1, 1])
        with cols[0]:
            status_color = "active" if status == "active" else "ended"
            st.markdown(
                f"<span class='status-badge {status_color}'>"
                f"<span class='pulse-dot {status_color}'></span> {status}</span>"
                f" <strong>{name}</strong>",
                unsafe_allow_html=True,
            )
            if desc:
                st.caption(desc[:120])
        with cols[1]:
            if scene.get("created_at"):
                st.caption(scene["created_at"][:10])
        with cols[2]:
            c1, c2 = st.columns(2)
            with c1:
                if status == "active":
                    if st.button("⏹", key=f"end_{key}", help="End scene"):
                        return "end"
            with c2:
                if status != "active":
                    if st.button("▶", key=f"start_{key}", help="Start scene"):
                        return "start"


def memory_card(memory: dict, key: str):
    importance = memory.get("importance", 0.5)
    mem_type = memory.get("memory_type", "episodic")
    color = "#ef4444" if importance > 0.7 else "#f59e0b" if importance > 0.4 else "#6b7280"

    with st.container(border=True):
        cols = st.columns([3, 1, 1])
        with cols[0]:
            st.markdown(
                f"<span class='type-badge {mem_type}'>{mem_type[:4]}</span>"
                f" <strong>{memory.get('summary', '')}</strong>",
                unsafe_allow_html=True,
            )
            if memory.get("content"):
                st.caption(memory["content"][:200])
            st.markdown(
                f"<div class='importance-bar' style='width:{importance * 100}%;background:{color}'></div>"
                f"<span style='font-size:0.7rem;color:{color}'>{importance:.2f}</span>",
                unsafe_allow_html=True,
            )
        with cols[1]:
            if memory.get("scene_id"):
                st.caption(f"scene: {memory['scene_id'][:8]}")
        with cols[2]:
            if st.button("✕", key=f"del_mem_{key}", help="Delete memory"):
                return "delete"


def metric_card(value, label, delta=None):
    delta_text = f"<span style='color:#22c55e;font-size:0.8rem'>+{delta}</span>" if delta else ""
    st.markdown(
        f"<div class='metric-card'>"
        f"<div class='value'>{value}</div>"
        f"<div class='label'>{label}{delta_text}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
