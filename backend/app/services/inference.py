from typing import Optional
from sqlalchemy.orm import Session

from app.models.character import Character
from app.services.memory import working_memory
from app.services.vector_memory import vector_memory
from app.services.extraction import extraction_service
from app.services.scene import SceneService
from app.services.classifier import intent_classifier
from app.services.validator import response_validator
from app.services.convincing import convincing_engine
from app.services.dm_commands import dm_parser
from app.schemas.guardrails import GuardrailsConfig, DEFAULT_GUARDRAILS
from app.providers import get_provider
from app.providers.base import Provider

MEMORY_CONTEXT_TEMPLATE = "Relevant memories for context:\n{memories}"


def _get_guardrails(character: Character) -> GuardrailsConfig:
    if not character.guardrails_config:
        return DEFAULT_GUARDRAILS
    if isinstance(character.guardrails_config, dict):
        return GuardrailsConfig(**character.guardrails_config)
    return DEFAULT_GUARDRAILS


async def handle_dm_command(
    message: str,
    character: Character,
    session_id: str,
    db: Optional[Session] = None,
) -> Optional[dict]:
    result = dm_parser.parse(message)
    if result is None:
        return None

    if result.type == "error":
        return {"message": result.content, "command_type": "error"}

    if result.type == "help":
        return {"message": result.content, "command_type": "help"}

    if result.type == "narrate":
        working_memory.add_message(session_id, "assistant", result.content, character_id=character.id, db=db)
        return {"message": result.content, "command_type": "narrate"}

    if result.type == "npc_say":
        full = f"*{result.target_npc} says:* {result.content}"
        working_memory.add_message(session_id, "assistant", full, character_id=character.id, db=db)
        return {"message": full, "command_type": "npc_say"}

    if result.type == "npc_act":
        full = f"*{result.target_npc} {result.content}*"
        working_memory.add_message(session_id, "assistant", full, character_id=character.id, db=db)
        return {"message": full, "command_type": "npc_act"}

    if result.type == "ooc":
        msg = f"[OOC] {result.content}"
        working_memory.add_message(session_id, "assistant", msg, character_id=character.id, db=db)
        return {"message": msg, "command_type": "ooc"}

    if result.type == "retry":
        history = working_memory.get_history(session_id)
        if history and len(history) >= 2:
            working_memory._stores[session_id].pop()
            working_memory._stores[session_id].pop()
        return {"message": "", "command_type": "retry"}

    if result.type == "scene":
        return {"message": f"Scene set to: {result.content}", "command_type": "scene", "scene_name": result.content}

    if result.type == "inject":
        return {"message": f"Memory injected: {result.content}", "command_type": "inject"}

    if result.type == "strictness":
        return {"message": f"Strictness set to {result.metadata['level']}", "command_type": "strictness"}

    if result.type == "character":
        return {"message": f"Character update queued: {result.content}", "command_type": "character"}

    return None


async def build_prompt_stack(
    character: Character,
    session_id: str,
    query: str = "",
    db: Optional[Session] = None,
    scene_id: Optional[str] = None,
) -> list[dict]:
    messages = []

    system = (
        f"You are {character.name}.\n"
        f"Race: {character.race}\n"
        f"Class: {character.character_class}\n"
        f"Alignment: {character.alignment}\n"
        f"Personality: {character.personality}\n\n"
        f"You are a character in a roleplaying game. "
        f"Stay in character. Respond naturally as {character.name} would."
    )
    messages.append({"role": "system", "content": system})

    if db is not None:
        memories = vector_memory.get_relevant(
            character_id=character.id,
            query=query,
            limit=5,
            db=db,
        )
        if memories:
            memory_text = "\n".join(
                f"- [{m.memory_type}] {m.summary}" for m in memories
            )
            messages.append({
                "role": "system",
                "content": MEMORY_CONTEXT_TEMPLATE.format(memories=memory_text),
            })

    if scene_id and db is not None:
        scene_service = SceneService(db)
        scene = scene_service.get(scene_id)
        if scene and scene.description:
            messages.append({
                "role": "system",
                "content": f"Current scene: {scene.name}\n{scene.description}",
            })

    history = working_memory.get_history(session_id)
    messages.extend(history)

    return messages


async def chat_with_character(
    character: Character,
    session_id: str,
    user_message: str,
    db: Optional[Session] = None,
    provider: Provider | None = None,
    scene_id: Optional[str] = None,
) -> str:
    if provider is None:
        provider = get_provider()

    guardrails = _get_guardrails(character)

    dm_result = await handle_dm_command(user_message, character, session_id, db)
    if dm_result:
        if dm_result.get("command_type") == "retry":
            return await chat_with_character(character, session_id, "", db=db, provider=provider, scene_id=scene_id)
        return dm_result.get("message", "")

    working_memory.add_message(
        session_id, "user", user_message,
        character_id=character.id, scene_id=scene_id, db=db,
    )

    intent = "in_character"
    if guardrails.enabled:
        intent_result = await intent_classifier.classify(character, user_message)
        intent = intent_result.intent

        if intent == "out_of_scope" and guardrails.block_out_of_scope:
            reply = response_validator.get_fallback("out_of_scope")
            working_memory.add_message(session_id, "assistant", reply, character_id=character.id, scene_id=scene_id, db=db)
            return reply

        if intent == "meta_gaming" and guardrails.block_meta_gaming:
            reply = response_validator.get_fallback("meta_gaming")
            working_memory.add_message(session_id, "assistant", reply, character_id=character.id, scene_id=scene_id, db=db)
            return reply

        if intent == "derail_attempt":
            reply = response_validator.get_fallback("derail_attempt")
            working_memory.add_message(session_id, "assistant", reply, character_id=character.id, scene_id=scene_id, db=db)
            return reply

        if intent == "ooc_question":
            if guardrails.ooc_allowed:
                prompt = await build_prompt_stack(character, session_id, query=user_message, db=db, scene_id=scene_id)
                response = await provider.generate(prompt)
                working_memory.add_message(session_id, "assistant", response, character_id=character.id, scene_id=scene_id, db=db)
                return response
            else:
                reply = response_validator.get_fallback("ooc_question")
                working_memory.add_message(session_id, "assistant", reply, character_id=character.id, scene_id=scene_id, db=db)
                return reply

    prompt = await build_prompt_stack(
        character, session_id,
        query=user_message,
        db=db,
        scene_id=scene_id,
    )
    response = await provider.generate(prompt)

    if guardrails.enabled:
        val_result = await response_validator.validate(character, response, intent)
        if not val_result.passed and val_result.safe_fallback:
            response = val_result.safe_fallback

    working_memory.add_message(
        session_id, "assistant", response,
        character_id=character.id, scene_id=scene_id, db=db,
    )

    if db is not None:
        await extraction_service.extract_from_conversation(
            character=character,
            session_id=session_id,
            recent_n=6,
            db=db,
            scene_id=scene_id,
        )

    return response
