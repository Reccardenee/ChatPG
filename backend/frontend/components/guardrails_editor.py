import streamlit as st
from app.schemas.guardrails import GuardrailsConfig, DEFAULT_GUARDRAILS


def guardrails_editor(current_config: Optional[dict] = None) -> Optional[GuardrailsConfig]:
    if current_config and isinstance(current_config, dict):
        config = GuardrailsConfig(**current_config)
    else:
        config = DEFAULT_GUARDRAILS

    st.markdown("### Guardrails")
    st.caption("Control how the system handles out-of-character and derailment attempts.")

    cols = st.columns(2)
    with cols[0]:
        config.enabled = st.toggle("Enabled", value=config.enabled)
        config.ooc_allowed = st.toggle("Allow OOC Questions", value=config.ooc_allowed)
        config.block_out_of_scope = st.toggle("Block Out-of-Scope", value=config.block_out_of_scope)
    with cols[1]:
        config.block_meta_gaming = st.toggle("Block Meta-Gaming", value=config.block_meta_gaming)
        config.convincing_enabled = st.toggle("Allow Convincing", value=config.convincing_enabled)
        config.dm_override = st.toggle("DM Override", value=config.dm_override)

    st.markdown("**Strictness Level**")
    strictness_labels = {1: "Minimal", 2: "Light", 3: "Balanced", 4: "Strict", 5: "Maximum"}
    config.strictness = st.slider(
        "Strictness",
        min_value=1, max_value=5, value=config.strictness,
        format="%d",
        help=strictness_labels.get(config.strictness, ""),
    )
    st.caption(strictness_labels.get(config.strictness, ""))

    convincing_options = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}
    config.convincing_difficulty = st.selectbox(
        "Convincing Difficulty",
        options=list(convincing_options.keys()),
        format_func=lambda x: convincing_options[x],
        index=list(convincing_options.keys()).index(config.convincing_difficulty)
        if config.convincing_difficulty in convincing_options else 1,
    )

    return config
