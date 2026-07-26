import streamlit as st
import api
from components.cards import character_card
from components.sidebar import render_sidebar

with st.sidebar:
    render_sidebar()

st.title("Characters")
st.caption("Manage your roleplay characters")

voice_options = api.list_voices()

with st.expander("Create Character", expanded=False):
    with st.form("create_character"):
        name = st.text_input("Name*")
        col1, col2 = st.columns(2)
        with col1: race = st.text_input("Race")
        with col2: char_class = st.text_input("Class")
        col1, col2 = st.columns(2)
        with col1: alignment = st.text_input("Alignment")
        with col2: personality = st.text_area("Personality (JSON)", "{}")
        voice_preset = st.selectbox("Voice Preset", [""] + voice_options, index=0)
        submitted = st.form_submit_button("Create", use_container_width=True)
        if submitted and name:
            try:
                char = api.create_character(name, race, char_class, alignment, personality)
                if voice_preset:
                    api.update_character(char["id"], {"voice_preset": voice_preset})
                st.success(f"Created: {char['name']}")
                st.rerun()
            except Exception as e:
                st.error(str(e))

try:
    chars = api.list_characters()
except Exception as e:
    st.error(f"Failed to load characters: {e}")
    st.stop()

if not chars:
    st.info("No characters yet. Create one above.")
    st.stop()

st.markdown(f"**All Characters** ({len(chars)})")

try:
    for char in chars:
        key = char["id"]
        action = character_card(char, key)
        if action == "delete":
            try:
                api.delete_character(char["id"])
                st.success(f"Deleted {char['name']}")
                st.rerun()
            except Exception as e:
                st.error(str(e))

        with st.expander(f"Edit {char['name']}", expanded=False):
            edit_form_key = f"edit_{char['id']}"
            with st.form(edit_form_key):
                new_name = st.text_input("Name", value=char.get("name", ""))
                new_race = st.text_input("Race", value=char.get("race", ""))
                new_class = st.text_input("Class", value=char.get("character_class", ""))
                new_alignment = st.text_input("Alignment", value=char.get("alignment", ""))
                import json
                personality_str = json.dumps(char.get("personality", {}), indent=2)
                new_personality = st.text_area("Personality (JSON)", value=personality_str)
                voice_preset = st.selectbox(
                    "Voice Preset", [""] + voice_options,
                    index=(voice_options.index(char.get("voice_preset", "")) + 1
                           if char.get("voice_preset") in voice_options else 0),
                    key=f"voice_{char['id']}",
                )
                if char.get("guardrails_config"):
                    st.markdown("**Guardrails**")
                    gc = char["guardrails_config"]
                    gc_enabled = st.toggle("Enabled", value=gc.get("enabled", True), key=f"gc_enabled_{char['id']}")
                    gc_strictness = st.slider("Strictness", 1, 5, gc.get("strictness", 3), key=f"gc_strict_{char['id']}")
                submitted = st.form_submit_button("Save Changes", use_container_width=True)
                if submitted and new_name:
                    try:
                        update_data = {
                            "name": new_name,
                            "race": new_race,
                            "character_class": new_class,
                            "alignment": new_alignment,
                        }
                        try:
                            update_data["personality"] = json.loads(new_personality)
                        except json.JSONDecodeError:
                            st.warning("Invalid JSON for personality, keeping original")
                        update_data["voice_preset"] = voice_preset
                        if char.get("guardrails_config"):
                            update_data["guardrails_config"] = {
                                "enabled": gc_enabled,
                                "strictness": gc_strictness,
                            }
                        api.update_character(char["id"], update_data)
                        st.success("Updated!")
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))
except Exception as e:
    st.error(str(e))
