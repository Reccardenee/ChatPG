import streamlit as st
import api
from components.cards import scene_card


def show():
    st.title("Scenes")
    st.caption("Manage scenes and multi-character interactions")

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
    selected_id = st.selectbox(
        "Character",
        options=list(char_options.keys()),
        format_func=lambda id: char_options[id],
        key="scene_char",
    )
    char_id = selected_id

    with st.expander("Create Scene", expanded=False):
        with st.form("create_scene"):
            name = st.text_input("Scene Name*")
            description = st.text_area("Description")
            other_chars = [c for c in chars if c["id"] != char_id]
            if other_chars:
                participants = st.multiselect(
                    "Additional Characters",
                    options=[c["id"] for c in other_chars],
                    format_func=lambda cid: next((c["name"] for c in other_chars if c["id"] == cid), cid),
                )
            submitted = st.form_submit_button("Create", use_container_width=True)
            if submitted and name:
                try:
                    scene = api.create_scene(char_id, name, description)
                    for pc_id in participants:
                        try:
                            api.add_scene_character(scene["id"], pc_id)
                        except Exception:
                            pass
                    st.success(f"Created: {scene['name']}")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

    try:
        scenes = api.list_scenes(char_id)
    except Exception as e:
        st.error(f"Failed to load scenes: {e}")
        return

    if not scenes:
        st.info("No scenes yet. Create one above.")
        st.stop()

    active_scenes = [s for s in scenes if s.get("status") == "active"]
    ended_scenes = [s for s in scenes if s.get("status") == "ended"]

    if active_scenes:
        st.markdown(f"**Active Scenes** ({len(active_scenes)})")
        for scene in active_scenes:
            action = scene_card(scene, f"active_{scene['id']}")
            if action == "end":
                try:
                    api.end_scene(scene["id"])
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
            try:
                other_chars = api.get_scene_characters(scene["id"])
                if other_chars:
                    other_names = [oc.get("name", oc["id"][:8]) for oc in other_chars if oc["id"] != char_id]
                    if other_names:
                        st.caption(f"Participants: {', '.join(other_names)}")
            except Exception:
                pass

    if ended_scenes:
        st.markdown(f"**Ended Scenes** ({len(ended_scenes)})")
        for scene in ended_scenes:
            action = scene_card(scene, f"ended_{scene['id']}")
            if action == "start":
                try:
                    api.start_scene(scene["id"])
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
