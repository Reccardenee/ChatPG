import streamlit as st
import api
from components.chat_bubble import render_message


def _load_messages(session_id: str | None, char_id: str):
    msgs = []
    session_key = f"session_{char_id}"
    if session_id:
        try:
            raw = api.get_messages(session_id)
            for m in raw:
                msgs.append({
                    "role": m["role"],
                    "content": m["content"],
                    "name": None,
                })
        except Exception:
            pass
    if not msgs:
        msgs.append({
            "role": "assistant",
            "content": f"Start your conversation below. Messages will persist across sessions.",
            "name": "System",
        })
    return msgs


def show():
    st.title("Chat")
    st.caption("Talk to your characters")

    try:
        chars = api.list_characters()
    except Exception as e:
        st.error(f"Failed to load characters: {e}")
        return

    if not chars:
        st.info("No characters found. Create one first.")
        return

    char_options = {c["id"]: c["name"] for c in chars}
    char_names = {c["name"]: c["id"] for c in chars}

    sidebar_cols = st.columns([1, 1])
    with sidebar_cols[0]:
        selected_id = st.selectbox(
            "Character",
            options=list(char_options.keys()),
            format_func=lambda id: char_options[id],
            key="chat_char",
        )
    with sidebar_cols[1]:
        provider = st.selectbox(
            "Provider",
            ["", "local", "openai", "anthropic"],
            format_func=lambda x: "Default" if x == "" else x.capitalize(),
        )

    char_id = selected_id

    scenes = []
    try:
        scenes = api.list_scenes(char_id)
    except Exception:
        pass
    scene_options = {"— None —": None}
    for s in scenes:
        label = f"{s['name']} ({s['status']})" if s.get("name") else s["id"][:8]
        scene_options[label] = s["id"]
    sel_scene = st.selectbox("Scene", list(scene_options.keys()), key="chat_scene")
    scene_id = scene_options[sel_scene]

    session_key = f"session_{char_id}_{scene_id or 'global'}"
    if session_key not in st.session_state:
        st.session_state[session_key] = None

    messages_key = f"msgs_{char_id}_{scene_id or 'global'}"
    if messages_key not in st.session_state:
        st.session_state[messages_key] = _load_messages(None, char_id)
        st.session_state[session_key] = None

    st.markdown("---")

    msgs_container = st.container()

    with msgs_container:
        for msg in st.session_state[messages_key]:
            render_message(
                role=msg.get("role", "assistant"),
                content=msg.get("content", ""),
                name=msg.get("name"),
            )

    prompt = st.chat_input(f"Speak to {char_options[char_id]}...")
    if prompt:
        st.session_state[messages_key].append({"role": "user", "content": prompt, "name": None})
        render_message(role="user", content=prompt)

        result_placeholder = st.empty()
        with st.spinner(f"{char_options[char_id]} is thinking..."):
            try:
                result = api.chat(
                    character_id=char_id,
                    message=prompt,
                    session_id=st.session_state[session_key],
                    scene_id=scene_id,
                    provider=provider or None,
                )
                reply = result["message"]
                cmd_type = result.get("command_type")
                st.session_state[session_key] = result["session_id"]

                role = "assistant"
                name = char_options[char_id]
                if cmd_type:
                    role = "dm"
                    name = "DM"
                if cmd_type == "narrate":
                    role = "narrate"

                st.session_state[messages_key].append({"role": role, "content": reply, "name": name})
                render_message(role=role, content=reply, name=name)
                st.rerun()
            except Exception as e:
                err_msg = f"Chat failed: {e}"
                st.session_state[messages_key].append({"role": "assistant", "content": err_msg, "name": "System"})
                st.error(err_msg)

    with st.expander("Session & Memories", expanded=False):
        if st.session_state[session_key]:
            st.code(f"Session ID: {st.session_state[session_key]}")

        if st.button("Clear Chat"):
            st.session_state[messages_key] = _load_messages(None, char_id)
            st.session_state[session_key] = None
            st.rerun()

        st.markdown("**Memories**")
        try:
            memories = api.list_memories(char_id)
            if memories:
                for m in memories[:10]:
                    importance = m.get("importance", 0.5)
                    stars = "⭐" * max(1, round(importance * 5))
                    st.markdown(f"{stars} {m['summary']} *({m['memory_type']})*")
                    if m.get("content"):
                        st.caption(m["content"][:200])
            else:
                st.info("No memories extracted yet.")
        except Exception:
            st.info("Unable to fetch memories.")
