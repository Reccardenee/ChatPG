import streamlit as st
import api
from components.chat_bubble import render_message
from components.sidebar import render_sidebar

with st.sidebar:
    render_sidebar()


def _load_messages(session_id: str | None, char_id: str):
    msgs = []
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
            "content": "Start your conversation below. Messages will persist across sessions.",
            "name": "System",
        })
    return msgs


def _get_char_voice(char_id: str) -> str:
    try:
        char = api.get_character(char_id)
        return char.get("voice_preset", "")
    except Exception:
        return ""


def _gen_tts(text: str, voice: str) -> bytes | None:
    if not voice:
        return None
    return api.tts(text, voice=voice)


st.title("Chat")
st.caption("Talk to your characters")

try:
    chars = api.list_characters()
except Exception as e:
    st.error(f"Failed to load characters: {e}")
    st.stop()

if not chars:
    st.info("No characters found. Create one first.")
    st.stop()

char_options = {c["id"]: c["name"] for c in chars}

sidebar_cols = st.columns([1, 1])
with sidebar_cols[0]:
    selected_id = st.selectbox(
        "Character",
        options=list(char_options.keys()),
        format_func=lambda idx: char_options[idx],
        key="chat_char",
    )
with sidebar_cols[1]:
    provider = st.selectbox(
        "Provider",
        ["", "koboldcpp", "ollama", "openai", "anthropic"],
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

target_npc = None
if scene_id:
    try:
        participants = api.get_scene_characters(scene_id)
        npc_options = {"Auto-select speaker": None}
        npc_options.update({c["name"]: c["name"] for c in participants})
        selected_target = st.selectbox("Replying NPC", list(npc_options), key="chat_target_npc")
        target_npc = npc_options[selected_target]
    except Exception:
        pass

session_key = f"session_{char_id}_{scene_id or 'global'}"
if session_key not in st.session_state:
    st.session_state[session_key] = None

messages_key = f"msgs_{char_id}_{scene_id or 'global'}"
if messages_key not in st.session_state:
    st.session_state[messages_key] = _load_messages(None, char_id)
    st.session_state[session_key] = None

st.markdown("---")

msgs_container = st.container()

def _audio_element(audio_bytes: bytes, autoplay: bool = False) -> str:
    import base64
    b64 = base64.b64encode(audio_bytes).decode()
    extra = " autoplay" if autoplay else ""
    return f'<audio controls{extra} src="data:audio/wav;base64,{b64}"></audio>'

with msgs_container:
    for i, msg in enumerate(st.session_state[messages_key]):
        render_message(
            role=msg.get("role", "assistant"),
            content=msg.get("content", ""),
            name=msg.get("name"),
        )
        tts_key = f"tts_{messages_key}_{i}"
        if msg.get("role") in ("assistant", "dm", "narrate"):
            audio_data = st.session_state.get(tts_key)
            if audio_data:
                autoplay = (i == len(st.session_state[messages_key]) - 1)
                st.markdown(_audio_element(audio_data, autoplay=autoplay), unsafe_allow_html=True)
            elif st.button("🔊", key=tts_key + "_btn"):
                try:
                    voice = _get_char_voice(char_id)
                    audio = _gen_tts(msg["content"], voice)
                    st.session_state[tts_key] = audio
                    st.rerun()
                except Exception as e:
                    st.error(f"TTS failed: {e}")

voice_toggle = st.toggle("🎤 Voice Input", value=False, key="voice_toggle")
prompt = None

if voice_toggle:
    audio_counter_key = f"audio_counter_{messages_key}"
    audio_key = f"audio_input_{messages_key}_{st.session_state.get(audio_counter_key, 0)}"
    audio_bytes = st.audio_input("Record your message", key=audio_key)
    if audio_bytes:
        with st.spinner("Transcribing..."):
            try:
                transcribed = api.stt(audio_bytes.getvalue())
                if transcribed.strip():
                    prompt = transcribed
                    st.session_state[audio_counter_key] = st.session_state.get(audio_counter_key, 0) + 1
                else:
                    st.info("No speech detected. Try speaking louder or type instead.")
            except Exception as e:
                import traceback
                st.error(f"STT failed: {e}\n```\n{traceback.format_exc()}\n```")
else:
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
                target_npc=target_npc,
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

            msg_index = len(st.session_state[messages_key])
            st.session_state[messages_key].append({"role": role, "content": reply, "name": name})

            auto_tts_key = f"tts_{messages_key}_{msg_index}"
            voice = _get_char_voice(char_id)
            if voice and role == "assistant":
                try:
                    audio = _gen_tts(reply, voice)
                    st.session_state[auto_tts_key] = audio
                except Exception:
                    pass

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
