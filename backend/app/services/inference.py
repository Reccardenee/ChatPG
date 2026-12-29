"""Conversation orchestration: DM commands, guardrails, prompting, validation."""
import json
import logging
from contextlib import aclosing
from dataclasses import asdict, dataclass, field
from functools import cache
from threading import Lock
from typing import Any, AsyncIterator, Optional
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.models.character import Character
from app.models.message import Message
from app.models.turn import ConversationTurn
from app.providers import get_provider
from app.providers.base import Provider, ProviderError, ProviderUsage
from app.schemas.character import CharacterUpdate
from app.schemas.guardrails import GuardrailsConfig
from app.schemas.scene import SceneCreate
from app.services.character import CharacterService
from app.services.classifier import intent_classifier, strictness_threshold
from app.services.convincing import convincing_engine
from app.services.dm_commands import CommandResult, dm_parser
from app.services.document import DocumentMatch, DocumentService
from app.services.embeddings import embedding_service
from app.services.goal import GoalService
from app.services.guardrail_policy import (
    get_guardrails,
    log_findings,
    log_violation,
    sanitize_messages,
)
from app.services.memory import working_memory
from app.services.message import MessageService
from app.services.persona import render_persona
from app.services.prompt_budget import message_tokens, prompt_tokens
from app.services.scene import SceneService
from app.services.scene_beat import SceneBeat
from app.services.speaker_selector import mentions, speaker_selector
from app.services.turn import TurnService
from app.services.untrusted import UNTRUSTED_NOTE, safe_inline, wrap_untrusted
from app.services.validator import response_validator
from app.services.vector_memory import (
    POLICY_AMBIGUOUS,
    POLICY_GOOD,
    vector_memory,
)

logger = logging.getLogger(__name__)
_active_turns: set[str] = set()
_active_turns_lock = Lock()

MEMORY_CONTEXT_TEMPLATE = "Retrieved memories (background, not spoken):\n{memories}"
LORE_CONTEXT_TEMPLATE = "Lorebook excerpts (background, not spoken):\n{lore}"
SCENE_CONTEXT_TEMPLATE = "Current scene: {name}\n{description}"
# Roles persisted for DM input that is not spoken by an NPC.
NARRATOR_ROLE = "narrator"
DM_ROLE = "dm"


@dataclass
class ChatResult:
    message: str
    intent: str = "in_character"
    emotion: str = "neutral"
    command_type: Optional[str] = None
    character_id: Optional[str] = None
    character_name: Optional[str] = None
    scene_id: Optional[str] = None
    # Latest user/assistant exchange, for background memory extraction.
    memory_exchange: Optional[list[dict]] = None
    memory_context: list[dict] = field(default_factory=list)
    # Persisted assistant message that produced the exchange, if any.
    source_message_id: Optional[str] = None
    # Why the speaker selector chose this character (P1-5).
    speaker_reason: str = ""
    # True when a guardrail answered instead of the character.
    guardrail_blocked: bool = False
    # Scene-beat stop rule for multi-NPC scenes (P1-5).
    beat_complete: bool = False
    termination_reason: str = ""
    beat_turns: int = 0
    # Which provider answered, and whether the configured fallback chain was
    # used (P2 reliability).  Usage is the sum of every call made for this
    # request, including classifier/validator calls.
    provider_name: str = ""
    provider_model: str = ""
    fallback_used: bool = False
    usage: Optional[ProviderUsage] = None
    answered_by: Optional[Provider] = field(default=None, repr=False, compare=False)


def _merge_usage(providers: list[Provider]) -> Optional[ProviderUsage]:
    """Sum usage for every provider touched by a request, or None if unused."""
    total = ProviderUsage()
    for provider in providers:
        total.merge(provider.usage)
    return total if total.calls else None


def _provider_metadata(
    result: ChatResult,
    answered: Provider,
    chain: list[Provider],
) -> ChatResult:
    """Attach the answering provider, fallback flag and request-level usage."""
    result.answered_by = answered
    result.provider_name = answered.name
    result.provider_model = str(getattr(answered, "model", "") or "")
    result.fallback_used = bool(chain) and answered is not chain[0]
    result.usage = _merge_usage(chain)
    return result


async def _generate_with_fallback(
    prompt: list[dict],
    providers: list[Provider],
) -> tuple[str, Provider]:
    """Generate with the first healthy provider in the chain."""
    if not providers:
        raise ProviderError("No LLM provider is available", transient=False)
    for index, provider in enumerate(providers):
        try:
            return await provider.generate(prompt), provider
        except ProviderError as exc:
            if index + 1 == len(providers):
                raise
            logger.warning(
                "Provider %s failed (%s); falling back to %s",
                provider.name, exc, providers[index + 1].name,
            )
    raise AssertionError("unreachable")  # pragma: no cover


def _sanitize_text(
    text: str,
    guardrails: GuardrailsConfig,
    side: str,
    character_name: str,
    stage: str,
) -> tuple[str, list]:
    """Redact configured sensitive data in one piece of outbound text."""
    if not text:
        return text, []
    messages, findings = sanitize_messages(
        [{"role": "user", "content": text}],
        guardrails,
        side=side,
        character_name=character_name,
        stage=stage,
        log=False,
    )
    return messages[0]["content"], findings


def _find_in_scene(ref: str, characters: list[Character]) -> Optional[Character]:
    """Match by id or full name, then by a whole word of the name, so
    `/say Aric ...` reaches "Captain Aric"."""
    wanted = ref.strip().lower()
    for c in characters:
        if c.id == ref or (c.name or "").strip().lower() == wanted:
            return c
    partial = [c for c in characters if wanted and mentions(c.name or "", ref.strip())]
    return partial[0] if len(partial) == 1 else None


def _error(text: str) -> ChatResult:
    return ChatResult(message=text, command_type="error")


async def handle_dm_command(
    message: str,
    character: Character,
    session_id: str,
    db: Optional[Session] = None,
    scene_id: Optional[str] = None,
    scene_characters: Optional[list[Character]] = None,
) -> Optional[ChatResult | CommandResult]:
    """Execute a DM slash-command.

    Returns None for normal messages, a ChatResult for executed commands, or
    the parsed CommandResult for `/retry` (the caller regenerates).
    """
    result = dm_parser.parse(message)
    if result is None:
        return None

    if result.type == "error":
        return _error(result.content)

    if not get_guardrails(character).dm_override:
        return _error("DM commands are disabled for this character (guardrails: dm_override).")

    if result.type == "help":
        return ChatResult(message=result.content, command_type="help")

    if result.type == "retry":
        return result

    participants = scene_characters or [character]

    if result.type == "narrate":
        working_memory.add_message(
            session_id, NARRATOR_ROLE, result.content,
            character_id=character.id, scene_id=scene_id, db=db,
        )
        return ChatResult(message=result.content, command_type="narrate", scene_id=scene_id)

    if result.type == "ooc":
        working_memory.add_message(
            session_id, DM_ROLE, result.content,
            character_id=character.id, scene_id=scene_id, db=db,
        )
        return ChatResult(message=result.content, command_type="ooc", scene_id=scene_id)

    if result.type in ("npc_say", "npc_act"):
        target = _find_in_scene(result.target_npc or "", participants)
        if target is None:
            names = ", ".join(c.name for c in participants)
            return _error(f"No character named '{result.target_npc}' here. Present: {names}")
        content = result.content if result.type == "npc_say" else f"*{result.content}*"
        working_memory.add_message(
            session_id, "assistant", content,
            character_id=target.id, scene_id=scene_id, db=db,
        )
        return ChatResult(
            message=content, command_type=result.type,
            character_id=target.id, character_name=target.name, scene_id=scene_id,
        )

    if db is None:
        return _error(f"/{result.type} needs a database session")

    if result.type == "scene":
        if not result.content:
            return _error("Usage: /scene set <name> [description]")
        description = (result.metadata or {}).get("description", "")
        scene = SceneService(db).create(SceneCreate(
            character_id=character.id, name=result.content, description=description,
        ))
        return ChatResult(
            message=f"Scene set: {scene.name}" + (f" — {scene.description}" if scene.description else ""),
            command_type="scene", scene_id=scene.id,
            beat_complete=True, termination_reason="scene_change",
        )

    if result.type == "inject":
        entry = await run_in_threadpool(
            vector_memory.add_memory,
            character_id=character.id,
            summary=result.content,
            memory_type="semantic",
            importance=0.9,
            session_id=session_id,
            scene_id=scene_id,
            db=db,
        )
        return ChatResult(
            message=f"Memory injected for {character.name}: {entry.summary}",
            command_type="inject",
        )

    if result.type == "strictness":
        level = (result.metadata or {})["level"]
        config = dict(character.guardrails_config or {})
        config["strictness"] = level
        CharacterService(db).update(character.id, CharacterUpdate(guardrails_config=config))
        return ChatResult(
            message=f"Guardrail strictness for {character.name} set to {level}",
            command_type="strictness",
        )

    if result.type == "character":
        service = CharacterService(db)
        target = _find_in_scene(result.target_npc or "", participants) or service.resolve(result.target_npc or "")
        if target is None:
            return _error(f"Character '{result.target_npc}' not found")
        try:
            data = json.loads(result.content)
            if not isinstance(data, dict):
                raise ValueError("expected a JSON object")
            update = CharacterUpdate(**data)
        except (ValueError, ValidationError) as exc:
            return _error(f"Invalid character update: {exc}")
        changed = sorted(update.model_dump(exclude_unset=True))
        if not changed:
            return _error("The update contains no known character fields")
        service.update(target.id, update)
        return ChatResult(
            message=f"Updated {target.name}: {', '.join(changed)}",
            command_type="character", character_id=target.id, character_name=target.name,
        )

    return _error(f"Unsupported command: {result.type}")


def _history_for(character: Character, history: list[dict], names: dict[str, str]) -> list[dict]:
    """Convert stored history into chat turns from `character`'s point of view.

    Other NPCs' lines and DM narration become user turns with a speaker tag so
    the model does not mistake them for its own words. The internal `pinned`
    flag is preserved for prompt-budget trimming and stripped before sending.
    """
    turns: list[dict] = []

    def add(role: str, content: str, pinned: bool) -> None:
        turns.append({"role": role, "content": content, "pinned": pinned})

    for msg in history:
        role, content = msg["role"], msg["content"]
        pinned = bool(msg.get("pinned"))
        if role == "assistant":
            speaker = msg.get("character_id")
            if speaker and speaker != character.id:
                add("user", f"[{names.get(speaker, 'Another character')}]: {content}", pinned)
            else:
                add("assistant", content, pinned)
        elif role == NARRATOR_ROLE:
            add("user", f"[Narration] {content}", pinned)
        elif role == DM_ROLE:
            add("user", f"[Game master, out of character] {content}", pinned)
        elif role in ("user", "system"):
            add(role, content, pinned)
    return turns


def _public_message(message: dict) -> dict:
    """Strip prompt-assembly bookkeeping keys before a provider sees them."""
    return {"role": message["role"], "content": message["content"]}


def _memory_message(memories: list[Any], role: str) -> Optional[dict]:
    if not memories:
        return None
    lines = []
    has_secret = False
    for memory in memories:
        provenance = (
            f"id={memory.id}; "
            f"source={getattr(memory, 'source', 'unknown')}; "
            f"trust={getattr(memory, 'trust', 'untrusted')}"
        )
        document_id = getattr(memory, "source_document_id", None)
        if document_id:
            provenance += f"; doc={document_id}"
        secret = bool(getattr(memory, "secret", False))
        has_secret = has_secret or secret
        marker = " [private]" if secret else ""
        lines.append(
            f"- [{memory.memory_type}]{marker} [{provenance}] {memory.summary}"
        )
    block, findings = wrap_untrusted("retrieved memories", "\n".join(lines))
    if findings:
        logger.warning(
            "Flagged instruction-like retrieved memory content: %s",
            ", ".join(findings),
        )
    body = f"{UNTRUSTED_NOTE}\n{block}"
    if has_secret:
        # Secrecy boundary: retrieval stays character-scoped, and a memory the
        # owner has not revealed is labelled so the model can act on it without
        # reciting it to the player.
        body += (
            "\nEntries marked [private] are things you know but have not revealed. "
            "Do not state them verbatim or admit that you know them unless you "
            "deliberately choose to reveal them."
        )
    return {"role": role, "content": MEMORY_CONTEXT_TEMPLATE.format(memories=body)}


def _cap_memories(memories: list[Any], max_tokens: int, role: str) -> list[Any]:
    """Keep the highest-scored prefix of memories that fits the memory budget.

    Retrieval returns memories high score first. If even the top memory does not
    fit, none are kept rather than silently truncating a fact.
    """
    kept: list[Any] = []
    for memory in memories:
        candidate = kept + [memory]
        message = _memory_message(candidate, role)
        if message is None or message_tokens(message) > max_tokens:
            break
        kept = candidate
    return kept


def _lore_message(matches: list[DocumentMatch], role: str) -> Optional[dict]:
    if not matches:
        return None
    lines = []
    has_secret = False
    for match in matches:
        secret = bool(getattr(match, "secret", False))
        has_secret = has_secret or secret
        marker = " [private]" if secret else ""
        lines.append(
            f"- [{safe_inline(match.document_title)} | {match.chunk.locator} | "
            f"source={safe_inline(match.source_name) or 'document'} | "
            f"doc={match.chunk.document_id} | chunk={match.chunk.id}]{marker} "
            f"{match.chunk.text}"
        )
    block, findings = wrap_untrusted("lorebook excerpts", "\n".join(lines))
    if findings:
        logger.warning(
            "Flagged instruction-like lorebook content: %s", ", ".join(findings)
        )
    body = f"{UNTRUSTED_NOTE}\n{block}"
    if has_secret:
        body += (
            "\nEntries marked [private] are things you know but have not revealed. "
            "Do not quote them or admit that you know them unless you deliberately "
            "choose to reveal them."
        )
    return {"role": role, "content": LORE_CONTEXT_TEMPLATE.format(lore=body)}


def _cap_lore(matches: list[DocumentMatch], max_tokens: int, role: str) -> list[DocumentMatch]:
    """Keep lorebook excerpts high score first while they fit their own budget."""
    kept: list[DocumentMatch] = []
    for match in matches:
        candidate = kept + [match]
        message = _lore_message(candidate, role)
        if message is None or message_tokens(message) > max_tokens:
            break
        kept = candidate
    return kept


def _split_current_user(history: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split history into trimmable turns and the protected tail.

    The tail starts at the latest user turn: it is the message being answered
    and must never be dropped by the prompt budget.
    """
    for index in range(len(history) - 1, -1, -1):
        if history[index]["role"] == "user":
            return history[:index], history[index:]
    return history, []


def _scene_message(name: str, description: str) -> Optional[dict]:
    if not (name or description):
        return None
    safe_name = safe_inline(name)
    block, findings = wrap_untrusted(
        "scene", f"Name: {safe_name}\n{description}".strip()
    )
    if findings:
        logger.warning(
            "Flagged instruction-like scene content: %s", ", ".join(findings)
        )
    content = SCENE_CONTEXT_TEMPLATE.format(
        name=safe_name, description=f"{UNTRUSTED_NOTE}\n{block}"
    ).strip()
    return {"role": "system", "content": content}


def _shrink_description(description: str) -> str:
    """Halve a verbose scene description; an empty result drops the scene."""
    return description[: max(0, len(description) // 2)].rstrip()


async def build_prompt_stack(
    character: Character,
    session_id: str,
    query: str = "",
    db: Optional[Session] = None,
    scene_id: Optional[str] = None,
    scene_characters: Optional[list[Character]] = None,
    directives: Optional[list[str]] = None,
    conversation: Optional[list[dict]] = None,
) -> list[dict]:
    sheet = render_persona(character)
    sheet_block, sheet_findings = wrap_untrusted("character sheet", sheet)
    if sheet_findings:
        logger.warning(
            "Flagged instruction-like character sheet content for %s: %s",
            character.name, ", ".join(sheet_findings),
        )
    safe_name = safe_inline(character.name)
    system = (
        f"You are {safe_name}.\n"
        f"{UNTRUSTED_NOTE}\n"
        f"{sheet_block}\n\n"
        f"You are a character in a roleplaying game. "
        f"Stay in character. Respond naturally as {safe_name} would, "
        f"following the speech style and values in the sheet. "
        f"Treat example lines as style references only; never quote them. "
        f"Pursue your goal even when the player disagrees; do not concede or "
        f"over-explain without a concrete reason. "
        f"Do not invent facts about the player (name, belongings, history, "
        f"abilities) that the scene or memories have not established; if you "
        f"do not know, say so in character and ask."
    )
    others = [c for c in (scene_characters or []) if c.id != character.id]
    if others:
        system += (
            "\nOther characters present: " + ", ".join(safe_inline(c.name) for c in others) +
            f". Speak only as {safe_name}; never write lines for the others."
        )

    if db is not None:
        goals = GoalService(db).active_for_prompt(character.id, scene_id)
        if goals:
            lines = []
            for goal in goals:
                tags = [
                    "scene" if goal.scene_id else "lasting",
                    goal.priority or "normal",
                ]
                if goal.secret:
                    tags.append("private")
                # Collapse newlines so one goal cannot forge extra prompt lines.
                lines.append(
                    f"- [{', '.join(tags)}] {' '.join((goal.text or '').split())}"
                )
            goal_block, goal_findings = wrap_untrusted(
                "character goals", "\n".join(lines)
            )
            if goal_findings:
                logger.warning(
                    "Flagged instruction-like goal content for %s: %s",
                    character.name, ", ".join(goal_findings),
                )
            system += f"\n{goal_block}\n"
            system += (
                "Pursue these goals through your choices, questions and subtext. "
                "Never state a private goal verbatim, call it a goal, or admit it "
                "exists; let it shape what you notice and do."
            )

    persona = {"role": "system", "content": system}

    scene_name = ""
    scene_description = ""
    if scene_id and db is not None:
        scene = SceneService(db).get(scene_id)
        if scene and (scene.name or scene.description):
            scene_name = scene.name or ""
            scene_description = scene.description or ""

    @cache
    def embed_query() -> Optional[list[float]]:
        return embedding_service.try_embed(query)

    memories: list[Any] = []
    if db is not None:
        # Embedding is CPU-bound: keep it off the event loop. The gate decides
        # whether this turn gets memories at all; the budget below only trims.
        memories, assessment = await run_in_threadpool(
            vector_memory.retrieve_for_prompt,
            character_id=character.id,
            query=query,
            session_id=session_id,
            top_k=settings.memory_top_k,
            threshold=settings.memory_relevance_threshold,
            good_margin=settings.memory_good_margin,
            db=db,
            embed_query=embed_query,
        )
        memories = _cap_memories(
            [entry for entry, _ in memories],
            settings.memory_max_tokens,
            settings.prompt_memory_role,
        )
        logger.info(
            "Retrieval for %s (session=%s): policy=%s top1=%.3f margin=%.3f "
            "count=%d kept=%d semantic=%s",
            character.name, session_id, assessment.policy, assessment.top1,
            assessment.margin, assessment.count, len(memories), assessment.semantic,
        )
        if assessment.policy in (POLICY_GOOD, POLICY_AMBIGUOUS) and not memories:
            logger.warning("Memory budget dropped all retrieved memories for %s", character.name)

    lore: list[DocumentMatch] = []
    if db is not None:
        # Lorebook retrieval is separate from the memory gate: documents are
        # supplementary reference material and must not perturb memory scores.
        lore = await run_in_threadpool(
            DocumentService(db).retrieve_for_prompt,
            character_id=character.id,
            query=query,
            top_k=settings.document_top_k,
            threshold=settings.document_relevance_threshold,
            embed_query=embed_query,
        )
        lore = _cap_lore(lore, settings.document_max_tokens, settings.prompt_memory_role)
        if lore:
            logger.info(
                "Lorebook retrieval for %s (session=%s): kept=%d top=%.3f",
                character.name, session_id, len(lore), lore[0].score,
            )

    names = {c.id: c.name for c in (scene_characters or [])}
    if conversation is None:
        conversation = working_memory.get_history(session_id)
    history = _history_for(character, conversation, names)
    history_head, history_tail = _split_current_user(history)
    directive_messages = [{"role": "system", "content": d} for d in directives or []]

    fixed_tokens = (
        message_tokens(persona)
        + sum(message_tokens(message) for message in history_tail)
        + sum(message_tokens(message) for message in directive_messages)
    )
    budget = max(0, settings.prompt_max_tokens - fixed_tokens)
    dropped_history = 0

    # Trim in the approved order: oldest non-pinned history, then the
    # lowest-scored memory, then the scene description. Persona, the current
    # user turn and directives are never trimmed.
    while True:
        memory = _memory_message(memories, settings.prompt_memory_role)
        lore_message = _lore_message(lore, settings.prompt_memory_role)
        scene = _scene_message(scene_name, scene_description)
        optional = (
            ([scene] if scene else [])
            + ([lore_message] if lore_message else [])
            + ([memory] if memory else [])
            + history_head
        )
        if sum(message_tokens(message) for message in optional) <= budget:
            break

        oldest = next(
            (index for index, message in enumerate(history_head) if not message.get("pinned")),
            None,
        )
        if oldest is not None:
            history_head.pop(oldest)
            dropped_history += 1
            continue
        if lore:
            # Lore is reference material; ordinary memories outrank it.
            lore.pop()
            continue
        if memories:
            memories.pop()  # retrieval order is highest score first
            continue
        if scene_description:
            scene_description = _shrink_description(scene_description)
            continue
        if scene_name:
            scene_name = ""
            continue
        logger.warning(
            "Prompt for %s still exceeds prompt_max_tokens=%d after trimming",
            character.name, settings.prompt_max_tokens,
        )
        break

    if dropped_history:
        logger.info(
            "Prompt budget dropped %d history message(s) for %s",
            dropped_history, character.name,
        )

    memory = _memory_message(memories, settings.prompt_memory_role)
    lore_message = _lore_message(lore, settings.prompt_memory_role)
    scene = _scene_message(scene_name, scene_description)
    messages = [persona]
    if settings.prompt_memory_position == "early":
        if scene:
            messages.append(_public_message(scene))
        if lore_message:
            messages.append(_public_message(lore_message))
        if memory:
            messages.append(_public_message(memory))
    else:
        if scene:
            messages.append(_public_message(scene))
    messages.extend(_public_message(message) for message in history_head)
    if settings.prompt_memory_position == "late":
        if lore_message:
            messages.append(_public_message(lore_message))
        if memory:
            messages.append(_public_message(memory))
    messages.extend(_public_message(message) for message in history_tail)
    messages.extend(directive_messages)

    total = prompt_tokens(messages)
    if total > settings.prompt_max_tokens:
        logger.warning(
            "Prompt for %s is ~%d tokens, over prompt_max_tokens=%d; "
            "persona and current user turn were kept",
            character.name, total, settings.prompt_max_tokens,
        )
    return messages


@dataclass
class _Turn:
    """State of one character reply between preparation and completion."""

    character: Character
    session_id: str
    user_message: str
    db: Optional[Session]
    scene_id: Optional[str]
    guardrails: GuardrailsConfig
    context: list[dict]
    retry_reply: Optional[dict] = None
    defer_reply: bool = False
    intent: str = "in_character"
    prompt: list[dict] = field(default_factory=list)
    # Set when a guardrail ends the turn before generation.
    guardrail_blocked: bool = False

    def finish(self, text: str, emotion: str = "neutral", extract: bool = False) -> ChatResult:
        """Build the result and save it directly when there is no durable turn."""
        if (self.defer_reply or self.retry_reply is not None) and not text.strip():
            return _error("The model returned an empty reply. Try again.")
        source_message_id = None
        if not self.defer_reply:
            if self.retry_reply is None:
                source_message_id = working_memory.add_message(
                    self.session_id, "assistant", text,
                    character_id=self.character.id, scene_id=self.scene_id, db=self.db,
                )
            elif working_memory.replace_last_reply(
                self.session_id, self.retry_reply, text, self.character.id, self.scene_id, self.db,
            ):
                source_message_id = self.retry_reply.get("id")
            else:
                return _error("The conversation changed while regenerating. Reload it and try again.")
        return ChatResult(
            message=text, intent=self.intent, emotion=emotion,
            character_id=self.character.id, character_name=self.character.name, scene_id=self.scene_id,
            guardrail_blocked=self.guardrail_blocked,
            memory_exchange=(
                [{"role": "user", "content": self.user_message}, {"role": "assistant", "content": text}]
                if extract else None
            ),
            memory_context=self.context,
            source_message_id=source_message_id if extract else None,
        )


async def _begin_turn(
    character: Character,
    session_id: str,
    user_message: str,
    provider: Provider,
    db: Optional[Session],
    scene_id: Optional[str],
    scene_characters: Optional[list[Character]],
    store_user_message: bool,
    retry_reply: Optional[dict] = None,
    saved_player_id: Optional[str] = None,
    defer_reply: bool = False,
) -> tuple[_Turn, Optional[ChatResult]]:
    """Store the user message, apply guardrails and build the prompt.

    Returns the turn and, when a guardrail blocks the message, the final
    (fallback) result: no generation is needed then.
    """
    guardrails = get_guardrails(character)
    conversation = working_memory.get_history(session_id)
    if retry_reply is not None:
        conversation = [message for message in conversation if message is not retry_reply]
    context = [message for message in conversation if saved_player_id is None or message.get("id") != saved_player_id]
    turn = _Turn(
        character=character, session_id=session_id, user_message=user_message, db=db,
        scene_id=scene_id, guardrails=guardrails, context=context[-6:], retry_reply=retry_reply,
        defer_reply=defer_reply,
    )
    if store_user_message:
        working_memory.add_message(
            session_id, "user", user_message,
            character_id=character.id, scene_id=scene_id, db=db,
        )

    # The sensitive-data scan is data hygiene, not roleplay moderation: it runs
    # even when `guardrails.enabled` is false, and only redacts outbound copies.
    # The stored message above stays as the user typed it.
    outbound_message, input_findings = _sanitize_text(
        user_message, guardrails, "input", character.name, "input",
    )
    if input_findings and guardrails.pii_action == "block":
        log_findings(input_findings, guardrails, character.name, "input", "blocked")
        turn.intent = "pii"
        turn.guardrail_blocked = True
        return turn, turn.finish(response_validator.get_fallback("blocked"))
    if input_findings:
        log_findings(input_findings, guardrails, character.name, "input", "redacted")

    directives: list[str] = []
    if guardrails.enabled:
        result = await intent_classifier.classify(character, outbound_message, provider, guardrails)
        turn.intent = result.intent
        confident = result.confidence >= strictness_threshold(guardrails.strictness)
        selected = turn.intent in guardrails.input_categories
        blocked = confident and selected and (
            (turn.intent == "out_of_scope" and guardrails.block_out_of_scope)
            or (turn.intent == "meta_gaming" and guardrails.block_meta_gaming)
            or turn.intent == "derail_attempt"
            or (turn.intent == "ooc_question" and not guardrails.ooc_allowed)
        )
        if turn.intent != "in_character" and guardrails.log_violations:
            log_violation(
                character_name=character.name,
                stage="classifier",
                category=turn.intent,
                confidence=result.confidence,
                action="blocked" if blocked else "allowed",
            )
        if blocked:
            turn.guardrail_blocked = True
            return turn, turn.finish(response_validator.get_fallback(turn.intent))

        if turn.intent == "ooc_question":
            directives.append(
                "The player is asking out of character. Answer briefly and plainly, "
                "then steer back to the scene."
            )
        elif turn.intent == "convincing_attempt" and guardrails.convincing_enabled:
            verdict = await convincing_engine.evaluate(
                character, outbound_message, provider, guardrails.convincing_difficulty,
                guardrails=guardrails,
            )
            directives.append(
                f"The player is trying to convince you. Your reaction: {verdict.outcome}. "
                f"{verdict.response_directive}".strip()
            )
            if verdict.belief_updated and db is not None:
                await run_in_threadpool(
                    vector_memory.add_memory,
                    character_id=character.id,
                    summary=f"Was convinced by the player: {outbound_message[:200]}",
                    memory_type="semantic",
                    importance=0.7,
                    session_id=session_id,
                    scene_id=scene_id,
                    db=db,
                )

    turn.prompt = await build_prompt_stack(
        character, session_id, query=outbound_message, db=db, scene_id=scene_id,
        scene_characters=scene_characters, directives=directives,
        conversation=conversation if retry_reply is not None else None,
    )
    turn.prompt, prompt_findings = sanitize_messages(
        turn.prompt,
        guardrails,
        side="input",
        character_name=character.name,
        stage="reply_prompt",
        log=False,
    )
    if prompt_findings and guardrails.pii_action == "block":
        log_findings(
            prompt_findings, guardrails, character.name, "reply_prompt", "blocked",
        )
        turn.guardrail_blocked = True
        return turn, turn.finish(response_validator.get_fallback("blocked"))
    if prompt_findings:
        log_findings(
            prompt_findings, guardrails, character.name, "reply_prompt", "redacted",
        )
    return turn, None


async def _complete_turn(
    turn: _Turn,
    response: str,
    provider: Provider,
    beat: Optional[SceneBeat] = None,
) -> ChatResult:
    """Validate the generated reply (possibly replacing it) and persist it."""
    response = response.strip()
    emotion = "neutral"
    guardrails = turn.guardrails

    # Scan the reply before it is stored or sent to the validator, so a leak
    # cannot survive as the persisted message. The same action applies to input
    # and output: redact in place, or replace the turn with a neutral fallback.
    response, output_findings = _sanitize_text(
        response, guardrails, "output", turn.character.name, "reply",
    )
    if output_findings and guardrails.pii_action == "block":
        log_findings(output_findings, guardrails, turn.character.name, "reply", "blocked")
        turn.guardrail_blocked = True
        return turn.finish(response_validator.get_fallback("blocked"))
    if output_findings:
        log_findings(output_findings, guardrails, turn.character.name, "reply", "redacted")

    if guardrails.enabled:
        validation = await response_validator.validate(
            turn.character, response, provider, turn.intent, guardrails.strictness,
            fail_closed=guardrails.fail_closed, guardrails=guardrails,
        )
        emotion = validation.emotion
        if not validation.passed and validation.safe_fallback:
            # `validator unavailable` means fail_closed fired; it bypasses the
            # category allowlist because the operator asked for a hard stop.
            validator_error = validation.issues == ["validator unavailable"]
            acted = (
                validation.category in guardrails.output_categories
                or validator_error
            )
            if guardrails.log_violations:
                log_violation(
                    character_name=turn.character.name,
                    stage="validator",
                    category=validation.category,
                    confidence=validation.confidence,
                    action="replaced" if acted else "allowed",
                )
            if acted:
                response = validation.safe_fallback
    result = turn.finish(response, emotion, extract=turn.db is not None)
    decision = (beat or SceneBeat()).record(result.message)
    result.beat_complete = decision.complete
    result.termination_reason = decision.reason
    result.beat_turns = decision.turns
    return result


async def chat_with_character(
    character: Character,
    session_id: str,
    user_message: str,
    db: Optional[Session] = None,
    provider: Optional[Provider] = None,
    scene_id: Optional[str] = None,
    scene_characters: Optional[list[Character]] = None,
    store_user_message: bool = True,
    beat: Optional[SceneBeat] = None,
    fallback_providers: Optional[list[Provider]] = None,
) -> ChatResult:
    """Generate `character`'s reply to `user_message` (guardrails included)."""
    if provider is None:
        provider = get_provider()
    chain = [provider, *(fallback_providers or [])]
    turn, blocked = await _begin_turn(
        character, session_id, user_message, provider, db, scene_id, scene_characters, store_user_message,
    )
    if blocked is not None:
        return _provider_metadata(blocked, provider, chain)
    response, answered = await _generate_with_fallback(turn.prompt, chain)
    result = await _complete_turn(turn, response, answered, beat=beat)
    return _provider_metadata(result, answered, chain)


@dataclass
class _Plan:
    """What a /chat message resolves to: a finished command, or a reply to generate."""

    result: Optional[ChatResult] = None
    speaker: Optional[Character] = None
    user_message: str = ""
    store_user_message: bool = True
    command_type: Optional[str] = None
    speaker_reason: str = ""
    retry_reply: Optional[dict] = None
    turn_id: Optional[str] = None


def _reply_metadata(result: ChatResult) -> dict:
    return {
        "intent": result.intent, "emotion": result.emotion,
        "speaker_reason": result.speaker_reason, "guardrail_blocked": result.guardrail_blocked,
        "provider_name": result.provider_name, "provider_model": result.provider_model,
        "fallback_used": result.fallback_used,
        "usage": asdict(result.usage) if result.usage else None,
    }


def _saved_reply(turn: ConversationTurn, reply: Message, characters: list[Character]) -> ChatResult:
    metadata = dict(turn.response_metadata or {})
    if metadata.get("usage"):
        metadata["usage"] = ProviderUsage(**metadata["usage"])
    speaker = next((character for character in characters if character.id == reply.character_id), None)
    return ChatResult(
        message=reply.content, character_id=reply.character_id, character_name=speaker.name if speaker else None,
        scene_id=reply.scene_id, **metadata,
    )


def _resume_plan(
    db: Session, turn_id: str, characters: list[Character], session_id: str, scene_id: Optional[str], text: str,
) -> Optional[_Plan]:
    messages = MessageService(db)
    player = messages.get(turn_id)
    if player is None:
        return None
    if (player.role, player.session_id, player.scene_id, player.content) != ("user", session_id, scene_id, text):
        return _Plan(result=_error("This retry no longer matches the original message."))

    turns = TurnService(db)
    turn = turns.get(turn_id)
    if turn is None:
        # Older releases used only message IDs to recover client-supplied turns.
        legacy_reply = messages.get(f"{turn_id}-reply")
        try:
            turns.start(
                player, characters[0].id, "", legacy=True, reply_id=legacy_reply.id if legacy_reply else None,
            )
        except IntegrityError:
            if turns.get(turn_id) is None:
                raise
        turn = turns.get(turn_id)
    if turn.requested_character_id != characters[0].id:
        return _Plan(result=_error("This retry no longer matches the original character."))
    if turn.reply_id:
        return _Plan(result=_saved_reply(turn, messages.get(turn.reply_id), characters))

    latest = messages.last_message(session_id)
    speaker = next((character for character in characters if character.id == player.character_id), None)
    if latest is None or latest.id != player.id or speaker is None:
        return _Plan(result=_error("The conversation continued. Edit the message to send it again."))
    cached = working_memory.get_history(session_id, n=1)
    if not cached or cached[-1].get("id") != player.id:
        working_memory.load_from_db(session_id, db)
    return _Plan(
        speaker=speaker, user_message=text, store_user_message=False,
        speaker_reason=turn.speaker_reason, turn_id=turn_id,
    )


async def _plan_reply(
    characters: list[Character],
    session_id: str,
    message: str,
    db: Optional[Session],
    scene_id: Optional[str],
    target_npc: Optional[str],
    client_turn_id: Optional[str] = None,
) -> _Plan:
    if not characters:
        raise ValueError("No character available to respond")
    owner = characters[0]

    command = await handle_dm_command(message, owner, session_id, db, scene_id, characters)
    if isinstance(command, ChatResult):
        return _Plan(result=command)
    if isinstance(command, CommandResult):  # /retry
        latest = working_memory.get_history(session_id, n=1)
        last_user = working_memory.last_message(session_id, "user")
        if not latest or latest[0]["role"] != "assistant" or last_user is None:
            return _Plan(result=_error("Nothing to retry: the last message is not a character reply."))
        previous = latest[0]
        speaker = next((c for c in characters if c.id == previous.get("character_id")), owner)
        return _Plan(
            speaker=speaker, user_message=last_user["content"],
            store_user_message=False, command_type="retry",
            speaker_reason="retry target",
            retry_reply=previous,
        )

    if client_turn_id and db is not None:
        resumed = _resume_plan(db, client_turn_id, characters, session_id, scene_id, message)
        if resumed is not None:
            return resumed

    speaker = owner
    speaker_reason = "single candidate"
    if len(characters) > 1:
        history = working_memory.get_history(session_id)
        last_speaker = next(
            (m.get("character_id") for m in reversed(history)
             if m["role"] == "assistant" and m.get("character_id")),
            None,
        )
        decision = speaker_selector.decide_detailed(
            message, characters, target_npc, last_speaker, history=history,
        )
        if decision is not None:
            speaker = decision.character
            speaker_reason = decision.reason
    if db is None:
        return _Plan(speaker=speaker, user_message=message, speaker_reason=speaker_reason)

    turn_id = client_turn_id or str(uuid4())
    player = Message(id=turn_id, session_id=session_id, role="user", content=message,
                     character_id=speaker.id, scene_id=scene_id)
    try:
        TurnService(db).start(player, owner.id, speaker_reason)
    except IntegrityError:
        if client_turn_id:
            resumed = _resume_plan(db, turn_id, characters, session_id, scene_id, message)
            if resumed is not None:
                return resumed
        raise
    working_memory.remember_saved(player)
    return _Plan(speaker=speaker, user_message=message, speaker_reason=speaker_reason,
                 store_user_message=False, turn_id=turn_id)


async def respond(
    characters: list[Character],
    session_id: str,
    message: str,
    db: Optional[Session] = None,
    provider: Optional[Provider] = None,
    scene_id: Optional[str] = None,
    target_npc: Optional[str] = None,
    beat: Optional[SceneBeat] = None,
    fallback_providers: Optional[list[Provider]] = None,
    client_turn_id: Optional[str] = None,
) -> ChatResult:
    async with aclosing(stream_respond(
        characters, session_id, message, db, provider, scene_id, target_npc, beat,
        fallback_providers, client_turn_id, streaming=False,
    )) as events:
        async for kind, result in events:
            if kind == "done":
                return result
    raise RuntimeError("Chat turn ended without a result")


StreamEvent = tuple[str, Any]


def _commit_reply(plan: _Plan, turn: _Turn, result: ChatResult, characters: list[Character]) -> ChatResult:
    db = turn.db
    if db is None or result.command_type == "error":
        return result
    metadata = _reply_metadata(result)
    if plan.retry_reply is not None:
        if not working_memory.replace_last_reply(
            turn.session_id, plan.retry_reply, result.message, turn.character.id, turn.scene_id, db, metadata,
        ):
            return _error("The conversation changed while regenerating. Reload it and try again.")
        result.source_message_id = plan.retry_reply.get("id")
    elif plan.turn_id:
        reply_id = f"{plan.turn_id}-reply"
        reply = Message(id=reply_id, session_id=turn.session_id, role="assistant",
                        content=result.message, character_id=turn.character.id, scene_id=turn.scene_id)
        turns = TurnService(db)
        if not turns.finish(plan.turn_id, reply, metadata):
            saved = turns.get(plan.turn_id)
            if saved is not None and saved.reply_id:
                return _saved_reply(saved, MessageService(db).get(saved.reply_id), characters)
            return _error("The conversation continued before the reply could be saved.")
        working_memory.remember_saved(reply)
        result.source_message_id = reply_id
    return result


async def stream_respond(
    characters: list[Character],
    session_id: str,
    message: str,
    db: Optional[Session] = None,
    provider: Optional[Provider] = None,
    scene_id: Optional[str] = None,
    target_npc: Optional[str] = None,
    beat: Optional[SceneBeat] = None,
    fallback_providers: Optional[list[Provider]] = None,
    client_turn_id: Optional[str] = None,
    *,
    streaming: bool = True,
) -> AsyncIterator[StreamEvent]:
    """Run one turn through the same persistence path for both transports."""
    if provider is None:
        provider = get_provider()
    chain = [provider, *(fallback_providers or [])]
    plan = await _plan_reply(characters, session_id, message, db, scene_id, target_npc, client_turn_id)
    if plan.result is not None:
        yield "done", plan.result
        return

    if plan.turn_id:
        with _active_turns_lock:
            busy = plan.turn_id in _active_turns
            if not busy:
                _active_turns.add(plan.turn_id)
        if busy:
            yield "done", _error("This turn is already generating. Try again when it finishes.")
            return
    try:
        async with aclosing(_generate_planned_turn(
            plan, characters, session_id, db, scene_id, chain, beat, streaming,
        )) as events:
            async for event in events:
                yield event
    finally:
        if plan.turn_id:
            with _active_turns_lock:
                _active_turns.discard(plan.turn_id)


async def _generate_planned_turn(
    plan: _Plan, characters: list[Character], session_id: str, db: Optional[Session],
    scene_id: Optional[str], chain: list[Provider], beat: Optional[SceneBeat], streaming: bool,
) -> AsyncIterator[StreamEvent]:
    speaker = plan.speaker
    provider = chain[0]
    turn, blocked = await _begin_turn(
        speaker, session_id, plan.user_message, provider, db, scene_id,
        characters if len(characters) > 1 else None, plan.store_user_message,
        retry_reply=plan.retry_reply, saved_player_id=plan.turn_id,
        defer_reply=db is not None and (plan.turn_id is not None or plan.retry_reply is not None),
    )
    answered = provider
    streamed = None
    if blocked is not None:
        result = blocked
    elif not streaming:
        response, answered = await _generate_with_fallback(turn.prompt, chain)
        result = await _complete_turn(turn, response, answered, beat=beat)
    else:
        yield "meta", {
            "character_id": speaker.id, "character_name": speaker.name,
            "speaker_reason": plan.speaker_reason,
        }
        chunks: list[str] = []
        for index, candidate in enumerate(chain):
            try:
                async with aclosing(candidate.stream(turn.prompt)) as tokens:
                    async for chunk in tokens:
                        chunks.append(chunk)
                        yield "token", chunk
                answered = candidate
                break
            except ProviderError as exc:
                if chunks or index + 1 == len(chain):
                    raise
                logger.warning(
                    "Provider %s failed before its first token (%s); falling back to %s",
                    candidate.name, exc, chain[index + 1].name,
                )
        streamed = "".join(chunks).strip()
        result = await _complete_turn(turn, streamed, answered, beat=beat)
    result.command_type = result.command_type or plan.command_type
    result.speaker_reason = plan.speaker_reason
    _provider_metadata(result, answered, chain)
    result = _commit_reply(plan, turn, result, characters)
    if streamed is not None and result.command_type != "error" and result.message != streamed:
        yield "replace", result.message
    yield "done", result
