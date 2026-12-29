import json
from contextlib import aclosing
import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask
from starlette.responses import StreamingResponse

from app.config import settings
from app.database import SessionLocal, get_db
from app.importers import JsonImporter, MarkdownImporter, PdfImporter, YamlImporter
from app.providers import PROVIDER_NAMES, Provider, ProviderError, get_provider
from app.schemas.character import CharacterCreate, CharacterResponse, CharacterUpdate
from app.schemas.chat import ChatRequest, ChatResponse, ProviderInfo, UsageInfo
from app.schemas.document import (
    DocumentCreateRequest,
    DocumentDetail,
    DocumentPreviewRequest,
    DocumentPreviewResponse,
    DocumentSummary,
)
from app.schemas.goal import (
    CharacterGoalCreate,
    CharacterGoalResponse,
    CharacterGoalUpdate,
)
from app.schemas.memory import MemoryCreate, MemoryEntry, MemoryUpdate
from app.schemas.message import MessageResponse as MessageSchema, SessionSummary
from app.schemas.scene import ActiveSceneResponse, SceneCreate, SceneResponse, SceneUpdate, StatsResponse
from app.services.character import CharacterService
from app.services.document import DocumentError, DocumentService, UnsupportedDocument
from app.services.extraction import run_memory_extraction
from app.services.goal import GoalError, GoalService
from app.services.inference import ChatResult, respond, stream_respond
from app.services.memory import working_memory as wm
from app.services.message import MessageService
from app.services.scene import SceneService
from app.services.vector_memory import vector_memory
from app.timeutil import iso_utc

logger = logging.getLogger(__name__)

router = APIRouter()

TEXT_IMPORTERS = (JsonImporter, YamlImporter, MarkdownImporter)


@router.get("/")
def root():
    return {"message": "ARE API"}


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/health/llm")
async def health_llm(provider: str = ""):
    try:
        llm = get_provider(provider)
    except (ValueError, ProviderError) as exc:
        return {"status": "error", "provider": provider or settings.llm_provider, "message": str(exc)}
    ok = await llm.health()
    return {
        "status": "ok" if ok else "error",
        "provider": llm.name,
        "message": "" if ok else f"{llm.name} is not reachable",
    }


@router.get("/providers", response_model=list[ProviderInfo])
def list_providers():
    default = (settings.llm_provider or "koboldcpp").lower()
    return [ProviderInfo(name=name, default=name == default) for name in PROVIDER_NAMES]


@router.get("/stats", response_model=StatsResponse)
def stats(db: Session = Depends(get_db)):
    scenes = SceneService(db)
    return StatsResponse(
        characters=CharacterService(db).count(),
        scenes=scenes.count(),
        active_scenes=scenes.count(status="active"),
        memories=vector_memory.count(db),
        messages=MessageService(db).count(),
    )


# ── Characters ──────────────────────────────────────────────────────────────

@router.post("/characters", response_model=CharacterResponse, status_code=201)
def create_character(data: CharacterCreate, db: Session = Depends(get_db)):
    return _char_to_response(CharacterService(db).create(data))


@router.get("/characters", response_model=list[CharacterResponse])
def list_characters(db: Session = Depends(get_db)):
    return [_char_to_response(c) for c in CharacterService(db).list_all()]


@router.get("/characters/{character_id}", response_model=CharacterResponse)
def get_character(character_id: str, db: Session = Depends(get_db)):
    char = CharacterService(db).get(character_id)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    return _char_to_response(char)


@router.put("/characters/{character_id}", response_model=CharacterResponse)
def update_character(character_id: str, data: CharacterUpdate, db: Session = Depends(get_db)):
    char = CharacterService(db).update(character_id, data)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    return _char_to_response(char)


@router.delete("/characters/{character_id}", status_code=204)
def delete_character(character_id: str, db: Session = Depends(get_db)):
    if not CharacterService(db).delete(character_id):
        raise HTTPException(status_code=404, detail="Character not found")


# ── Character goals ─────────────────────────────────────────────────────────

@router.get(
    "/characters/{character_id}/goals",
    response_model=list[CharacterGoalResponse],
)
def list_character_goals(
    character_id: str,
    scene_id: str = "",
    include_inactive: bool = False,
    db: Session = Depends(get_db),
):
    _require_character(db, character_id)
    goals = GoalService(db).list(
        character_id,
        scene_id=scene_id or None,
        include_inactive=include_inactive,
    )
    return [_goal_to_response(goal) for goal in goals]


@router.post(
    "/characters/{character_id}/goals",
    response_model=CharacterGoalResponse,
    status_code=201,
)
def create_character_goal(
    character_id: str,
    data: CharacterGoalCreate,
    db: Session = Depends(get_db),
):
    _require_character(db, character_id)
    try:
        goal = GoalService(db).create(character_id, data)
    except GoalError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _goal_to_response(goal)


@router.patch("/goals/{goal_id}", response_model=CharacterGoalResponse)
def update_goal(
    goal_id: str,
    data: CharacterGoalUpdate,
    db: Session = Depends(get_db),
):
    goal = GoalService(db).update(goal_id, data)
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    return _goal_to_response(goal)


@router.delete("/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: str, db: Session = Depends(get_db)):
    if not GoalService(db).delete(goal_id):
        raise HTTPException(status_code=404, detail="Goal not found")


@router.post("/characters/import", response_model=CharacterResponse, status_code=201)
def import_character(file: UploadFile = File(...), db: Session = Depends(get_db)):
    limit = settings.max_upload_mb * 1024 * 1024
    raw_content = file.file.read(limit + 1)
    if len(raw_content) > limit:
        raise HTTPException(status_code=413, detail=f"File larger than {settings.max_upload_mb} MB")
    if not raw_content.strip():
        raise HTTPException(status_code=400, detail="The file is empty")

    is_pdf = raw_content.startswith(b"%PDF") or (file.filename or "").lower().endswith(".pdf")
    if is_pdf:
        result = PdfImporter.parse_bytes(raw_content)
    else:
        content = raw_content.decode("utf-8", errors="replace")
        result = None
        for importer_cls in TEXT_IMPORTERS:
            if importer_cls.detect(content):
                result = importer_cls.parse(content)
                break

    if not result:
        raise HTTPException(status_code=400, detail="Unrecognized file format (expected JSON, YAML, Markdown or PDF)")
    if result.warnings:
        logger.warning(
            "Import of %r flagged instruction-like content: %s",
            file.filename or result.name or "(unnamed)",
            ", ".join(result.warnings),
        )
    if not result.name.strip():
        result.errors.append("The file does not contain a character name")
    if result.errors:
        raise HTTPException(status_code=422, detail=result.errors)

    try:
        data = CharacterCreate(
            name=result.name,
            race=result.race,
            character_class=result.character_class,
            alignment=result.alignment,
            personality=result.personality,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=[e["msg"] for e in exc.errors()])
    return _char_to_response(CharacterService(db).create(data))


def _char_to_response(char) -> CharacterResponse:
    try:
        voice_speed = float(char.voice_speed) if char.voice_speed not in (None, "") else 1.0
    except (TypeError, ValueError):
        voice_speed = 1.0
    return CharacterResponse(
        id=char.id,
        name=char.name,
        race=char.race or "",
        character_class=char.character_class or "",
        alignment=char.alignment or "",
        personality=char.personality or {},
        scope=char.scope or {},
        guardrails_config=char.guardrails_config or {},
        voice_preset=char.voice_preset or "",
        voice_speed=voice_speed,
        voice_style=char.voice_style or "",
        created_at=iso_utc(char.created_at) or "",
    )


def _goal_to_response(goal) -> CharacterGoalResponse:
    return CharacterGoalResponse(
        id=goal.id,
        character_id=goal.character_id,
        scene_id=goal.scene_id,
        text=goal.text,
        priority=goal.priority or "normal",
        secret=bool(goal.secret),
        status=goal.status or "active",
        created_at=iso_utc(goal.created_at) or "",
        updated_at=iso_utc(goal.updated_at) or "",
    )


# ── Chat ────────────────────────────────────────────────────────────────────

def _fallback_providers(request: ChatRequest, primary: Provider) -> list[Provider]:
    """Build the server-configured fallback chain for this request.

    Fallback is opt-in through LLM_FALLBACK_PROVIDERS and is skipped when the
    client named a provider or model: a requested model is provider-specific,
    and an explicit choice must fail loudly instead of switching backends.
    """
    if request.provider or (request.model or "").strip():
        return []
    fallbacks: list[Provider] = []
    seen = {primary.name}
    for name in settings.fallback_providers():
        if name in seen:
            continue
        seen.add(name)
        try:
            fallbacks.append(get_provider(name))
        except (ValueError, ProviderError) as exc:
            logger.warning("Skipping fallback provider %s: %s", name, exc)
    return fallbacks


def _prepare_chat(
    request: ChatRequest, db: Session,
) -> tuple[list, Provider, str, list[Provider]]:
    """Validate a chat request: (participants, provider, session id, fallbacks).

    `participants[0]` is the requested character; the others are the rest of
    the scene.  Raises HTTPException for unknown characters/scenes/providers.
    """
    service = CharacterService(db)
    character = service.get(request.character_id)
    if not character:
        raise HTTPException(status_code=404, detail="Character not found")

    try:
        model = (request.model or "").strip() or None
        provider = get_provider(request.provider or "", model=model)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    fallbacks = _fallback_providers(request, provider)

    characters = [character]
    if request.scene_id:
        scene_service = SceneService(db)
        scene = scene_service.get(request.scene_id)
        if not scene:
            raise HTTPException(status_code=404, detail="Scene not found")
        if scene.status == "ended":
            # An ended scene is history. Reopen it explicitly (POST /start)
            # instead of quietly appending new turns to a finished arc.
            raise HTTPException(
                status_code=409,
                detail="Scene has ended. Reopen it or start a new scene.",
            )
        scene_ids = scene_service.get_scene_characters(request.scene_id)
        characters += [c for cid in scene_ids if cid != character.id and (c := service.get(cid))]

    session_id = request.session_id
    if not session_id and request.client_turn_id:
        turn_id = str(request.client_turn_id)
        previous = MessageService(db).get(turn_id)
        session_id = previous.session_id if previous else turn_id
    session_id = session_id or str(uuid.uuid4())
    wm.create_session(session_id)
    if not wm.get_history(session_id):
        wm.load_from_db(session_id, db)
    return characters, provider, session_id, fallbacks


def _chat_response(result: ChatResult, session_id: str, request: ChatRequest) -> ChatResponse:
    usage = UsageInfo(**result.usage.to_dict()) if result.usage else None
    return ChatResponse(
        session_id=session_id,
        message=result.message,
        emotion=result.emotion,
        intent=result.intent,
        command_type=result.command_type,
        character_id=result.character_id,
        character_name=result.character_name,
        speaker_reason=result.speaker_reason or None,
        scene_id=result.scene_id or request.scene_id,
        provider=result.provider_name or None,
        model=result.provider_model or None,
        guardrail_blocked=result.guardrail_blocked,
        fallback_used=result.fallback_used,
        usage=usage,
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    characters, provider, session_id, fallbacks = _prepare_chat(request, db)
    try:
        result = await respond(
            characters, session_id, request.message, db=db, provider=provider,
            scene_id=request.scene_id, target_npc=request.target_npc,
            fallback_providers=fallbacks,
            client_turn_id=str(request.client_turn_id) if request.client_turn_id else None,
        )
    except ProviderError as exc:
        chain = " → ".join([provider.name, *(p.name for p in fallbacks)])
        logger.warning("LLM provider chain (%s) failed: %s", chain, exc)
        raise HTTPException(
            status_code=503,
            detail=f"The LLM backend ({chain}) is unavailable: {exc}",
        )

    if result.memory_exchange and result.character_id:
        background_tasks.add_task(
            run_memory_extraction,
            result.character_id, result.memory_exchange, result.memory_context,
            result.answered_by or provider, session_id, result.scene_id, result.source_message_id,
        )
    return _chat_response(result, session_id, request)


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """Server-Sent Events version of /chat.

    Events: `session` {session_id}, `meta` {character_id, character_name},
    `token` {text}, `replace` {text}, `done` (ChatResponse) or `error` {detail}.
    """
    # The stream outlives the request scope, so it owns its DB session.
    db = SessionLocal()
    try:
        characters, provider, session_id, fallbacks = _prepare_chat(request, db)
    except Exception:
        db.close()
        raise

    chain = " → ".join([provider.name, *(p.name for p in fallbacks)])
    finished: dict = {}

    async def events():
        try:
            yield _sse("session", {"session_id": session_id})
            async with aclosing(stream_respond(
                characters, session_id, request.message, db=db, provider=provider,
                scene_id=request.scene_id, target_npc=request.target_npc,
                fallback_providers=fallbacks,
                client_turn_id=str(request.client_turn_id) if request.client_turn_id else None,
            )) as events:
                async for kind, data in events:
                    if kind == "done":
                        finished["result"] = data
                        yield _sse("done", _chat_response(data, session_id, request).model_dump())
                    elif kind == "meta":
                        yield _sse("meta", data)
                    else:
                        yield _sse(kind, {"text": data})
        except ProviderError as exc:
            logger.warning("LLM provider chain (%s) failed: %s", chain, exc)
            yield _sse("error", {"detail": f"The LLM backend ({chain}) is unavailable: {exc}"})
        except Exception:
            logger.exception("Streaming chat failed")
            yield _sse("error", {"detail": "Internal error while generating the reply"})
        finally:
            db.close()

    async def extract_memories():
        result = finished.get("result")
        if result and result.memory_exchange and result.character_id:
            await run_memory_extraction(
                result.character_id, result.memory_exchange, result.memory_context,
                result.answered_by or provider, session_id, result.scene_id, result.source_message_id,
            )

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        background=BackgroundTask(extract_memories),
    )


@router.get("/sessions/recent", response_model=list[SessionSummary])
def recent_sessions(limit: int = Query(8, ge=1, le=50), db: Session = Depends(get_db)):
    messages = MessageService(db)
    characters = CharacterService(db)
    scenes = SceneService(db)
    summaries = []
    for session_id, updated, count in messages.recent_sessions(limit):
        last = messages.last_message(session_id)
        first = messages.first_message(session_id)
        scene = scenes.get(last.scene_id) if last and last.scene_id else None
        # The conversation belongs to the scene owner, or to the character it started with.
        owner_id = scene.character_id if scene else (first.character_id if first else None)
        owner = characters.get(owner_id) if owner_id else None
        if not last or not owner:
            continue
        summaries.append(SessionSummary(
            session_id=session_id,
            character_id=owner.id,
            character_name=owner.name,
            scene_id=scene.id if scene else None,
            scene_name=scene.name if scene else None,
            last_role=last.role,
            last_message=last.content[:200],
            message_count=count,
            updated_at=iso_utc(updated) or "",
        ))
    return summaries


@router.get("/messages/{session_id}", response_model=list[MessageSchema])
def get_messages(session_id: str, db: Session = Depends(get_db)):
    return [
        MessageSchema(
            id=m.id,
            session_id=m.session_id,
            scene_id=m.scene_id,
            character_id=m.character_id,
            role=m.role,
            content=m.content,
            created_at=iso_utc(m.created_at) or "",
        )
        for m in MessageService(db).get_session_messages(session_id)
    ]


# ── Memories ────────────────────────────────────────────────────────────────

@router.get("/memories/character/{character_id}", response_model=list[MemoryEntry])
def list_memories(
    character_id: str,
    memory_type: str = "",
    q: str = "",
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return vector_memory.get_memories(
        character_id=character_id,
        memory_type=memory_type or None,
        query=q.strip(),
        limit=limit,
        offset=offset,
        db=db,
    )


@router.post("/memories/character/{character_id}", response_model=MemoryEntry, status_code=201)
def create_memory(character_id: str, data: MemoryCreate, db: Session = Depends(get_db)):
    if not CharacterService(db).get(character_id):
        raise HTTPException(status_code=404, detail="Character not found")
    return vector_memory.add_memory(
        character_id=character_id,
        summary=data.summary.strip(),
        content=data.content,
        memory_type=data.memory_type,
        importance=data.importance,
        db=db,
        source="manual",
        secret=data.secret,
    )


@router.get("/memories/{memory_id}", response_model=MemoryEntry)
def get_memory(memory_id: str, db: Session = Depends(get_db)):
    entry = vector_memory.get_memory_by_id(memory_id, db)
    if not entry:
        raise HTTPException(status_code=404, detail="Memory not found")
    return entry


@router.put("/memories/{memory_id}", response_model=MemoryEntry)
def update_memory(memory_id: str, data: MemoryUpdate, db: Session = Depends(get_db)):
    entry = vector_memory.update_memory(memory_id, db, **data.model_dump(exclude_unset=True))
    if not entry:
        raise HTTPException(status_code=404, detail="Memory not found")
    return entry


@router.delete("/memories/{memory_id}", status_code=204)
def delete_memory(memory_id: str, db: Session = Depends(get_db)):
    if not vector_memory.delete_memory(memory_id, db):
        raise HTTPException(status_code=404, detail="Memory not found")


# ── Documents / lorebook ────────────────────────────────────────────────────

@router.post("/documents/preview", response_model=DocumentPreviewResponse)
def preview_document_text(
    data: DocumentPreviewRequest, db: Session = Depends(get_db)
):
    try:
        return DocumentService(db).preview_text(data.title, data.text)
    except DocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/documents/preview/upload", response_model=DocumentPreviewResponse)
async def preview_document_upload(
    file: UploadFile = File(...), db: Session = Depends(get_db)
):
    data = await file.read(max(1, settings.max_upload_mb) * 1024 * 1024 + 1)
    try:
        return DocumentService(db).preview_upload(
            data, filename=file.filename or "", content_type=file.content_type or ""
        )
    except UnsupportedDocument as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except DocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/documents/character/{character_id}", response_model=list[DocumentSummary]
)
def list_documents(character_id: str, db: Session = Depends(get_db)):
    _require_character(db, character_id)
    return DocumentService(db).list_for_character(character_id)


@router.post(
    "/documents/character/{character_id}",
    response_model=DocumentDetail,
    status_code=201,
)
def create_document(
    character_id: str, data: DocumentCreateRequest, db: Session = Depends(get_db)
):
    _require_character(db, character_id)
    try:
        return DocumentService(db).ingest_text(
            character_id, data.title, data.text, secret=data.secret
        )
    except DocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/documents/character/{character_id}/upload",
    response_model=DocumentDetail,
    status_code=201,
)
async def upload_document(
    character_id: str,
    file: UploadFile = File(...),
    title: str = Form(""),
    secret: bool = Form(False),
    db: Session = Depends(get_db),
):
    _require_character(db, character_id)
    data = await file.read(max(1, settings.max_upload_mb) * 1024 * 1024 + 1)
    try:
        return DocumentService(db).ingest_upload(
            character_id,
            title,
            data,
            filename=file.filename or "",
            content_type=file.content_type or "",
            secret=secret,
        )
    except UnsupportedDocument as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except DocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def get_document(document_id: str, db: Session = Depends(get_db)):
    detail = DocumentService(db).detail(document_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return detail


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: str, db: Session = Depends(get_db)):
    if not DocumentService(db).delete(document_id):
        raise HTTPException(status_code=404, detail="Document not found")


# ── Scenes ──────────────────────────────────────────────────────────────────

def _require_character(db: Session, character_id: str) -> None:
    if not CharacterService(db).get(character_id):
        raise HTTPException(status_code=404, detail="Character not found")


def _scene_or_404(scene) -> SceneResponse:
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    return _scene_to_response(scene)


@router.post("/scenes", response_model=SceneResponse, status_code=201)
def create_scene(data: SceneCreate, db: Session = Depends(get_db)):
    _require_character(db, data.character_id)
    return _scene_to_response(SceneService(db).create(data))


@router.get("/scenes/character/{character_id}", response_model=list[SceneResponse])
def list_scenes(character_id: str, db: Session = Depends(get_db)):
    return [_scene_to_response(s) for s in SceneService(db).list_by_character(character_id)]


@router.get("/scenes/active")
def latest_active_scene(db: Session = Depends(get_db)) -> ActiveSceneResponse | None:
    scene = SceneService(db).latest_active()
    if scene is None:
        return None
    last = MessageService(db).last_scene_message(scene.id)
    return ActiveSceneResponse(
        **_scene_to_response(scene).model_dump(),
        session_id=last.session_id if last else None,
        last_message=last.content[:200] if last else None,
    )


@router.get("/scenes/{scene_id}", response_model=SceneResponse)
def get_scene(scene_id: str, db: Session = Depends(get_db)):
    service = SceneService(db)
    return _scene_or_404(service.get(scene_id))


@router.put("/scenes/{scene_id}", response_model=SceneResponse)
def update_scene(scene_id: str, data: SceneUpdate, db: Session = Depends(get_db)):
    service = SceneService(db)
    return _scene_or_404(service.update(scene_id, data))


@router.delete("/scenes/{scene_id}", status_code=204)
def delete_scene(scene_id: str, db: Session = Depends(get_db)):
    if not SceneService(db).delete(scene_id):
        raise HTTPException(status_code=404, detail="Scene not found")


@router.post("/scenes/{scene_id}/start", response_model=SceneResponse)
def start_scene(scene_id: str, db: Session = Depends(get_db)):
    service = SceneService(db)
    return _scene_or_404(service.start_scene(scene_id))


@router.post("/scenes/{scene_id}/end", response_model=SceneResponse)
def end_scene(scene_id: str, db: Session = Depends(get_db)):
    service = SceneService(db)
    return _scene_or_404(service.end_scene(scene_id))


@router.post("/scenes/{scene_id}/characters", response_model=SceneResponse)
def add_scene_character(scene_id: str, character_id: str, db: Session = Depends(get_db)):
    _require_character(db, character_id)
    service = SceneService(db)
    return _scene_or_404(service.add_character_to_scene(scene_id, character_id))


@router.delete("/scenes/{scene_id}/characters/{character_id}", response_model=SceneResponse)
def remove_scene_character(scene_id: str, character_id: str, db: Session = Depends(get_db)):
    service = SceneService(db)
    try:
        scene = service.remove_character_from_scene(scene_id, character_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _scene_or_404(scene)


@router.get("/scenes/{scene_id}/characters", response_model=list[CharacterResponse])
def list_scene_characters(scene_id: str, db: Session = Depends(get_db)):
    service = SceneService(db)
    if not service.get(scene_id):
        raise HTTPException(status_code=404, detail="Scene not found")
    char_service = CharacterService(db)
    return [
        _char_to_response(char)
        for cid in service.get_scene_characters(scene_id)
        if (char := char_service.get(cid))
    ]


def _scene_to_response(scene) -> SceneResponse:
    ids = scene.character_ids or []
    if isinstance(ids, str):  # rows not yet migrated from the CSV format
        ids = [c for c in ids.split(",") if c]
    return SceneResponse(
        id=scene.id,
        character_id=scene.character_id,
        character_ids=ids,
        name=scene.name or "",
        description=scene.description or "",
        status=scene.status,
        created_at=iso_utc(scene.created_at) or "",
        ended_at=iso_utc(scene.ended_at),
    )
