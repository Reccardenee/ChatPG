import streamlit as st
import api
from components.cards import memory_card


def show():
    st.title("Memories")
    st.caption("View, edit, and manage character memories")

    try:
        chars = api.list_characters()
    except Exception as e:
        st.error(f"Failed to load characters: {e}")
        return

    if not chars:
        st.info("No characters found.")
        return

    char_options = {c["id"]: c["name"] for c in chars}
    selected_id = st.selectbox(
        "Character",
        options=list(char_options.keys()),
        format_func=lambda id: char_options[id],
        key="mem_char",
    )
    char_id = selected_id

    col1, col2 = st.columns([2, 1])
    with col1:
        type_filter = st.selectbox(
            "Memory Type",
            ["", "episodic", "semantic", "procedural"],
            format_func=lambda x: "All Types" if x == "" else x.capitalize(),
        )
    with col2:
        search_query = st.text_input("Search", placeholder="Filter memories...")

    try:
        memories = api.list_memories(char_id, type_filter)
    except Exception as e:
        st.error(f"Failed to load memories: {e}")
        return

    if search_query:
        q = search_query.lower()
        memories = [m for m in memories if q in m.get("summary", "").lower() or q in m.get("content", "").lower()]

    if not memories:
        st.info("No memories yet. Have a conversation first!")
        st.stop()

    st.markdown(f"**{len(memories)} memory{'ies' if len(memories) != 1 else 'y'}**")

    for i, memory in enumerate(memories):
        key = f"{char_id}_{i}"
        action = memory_card(memory, key)
        if action == "delete":
            try:
                api.delete_memory(memory["id"])
                st.rerun()
            except Exception as e:
                st.error(str(e))

        with st.expander(f"Edit", expanded=False):
            edit_key = f"edit_mem_{key}"
            with st.form(edit_key):
                new_summary = st.text_input("Summary", value=memory.get("summary", ""))
                new_content = st.text_area("Content", value=memory.get("content", ""), height=100)
                new_importance = st.slider("Importance", 0.0, 1.0, memory.get("importance", 0.5), 0.05)
                new_type = st.selectbox("Type", ["episodic", "semantic", "procedural"],
                                        index=["episodic", "semantic", "procedural"].index(memory.get("memory_type", "episodic")))
                if st.form_submit_button("Save", use_container_width=True):
                    try:
                        api.update_memory(memory["id"], {
                            "summary": new_summary,
                            "content": new_content,
                            "importance": new_importance,
                            "memory_type": new_type,
                        })
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))
