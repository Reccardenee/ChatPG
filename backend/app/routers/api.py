import httpx
import uuid
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.character import CharacterCreate, CharacterResponse, CharacterUpdate
from app.services.character import CharacterService
from app.importers import JsonImporter, YamlImporter, MarkdownImporter, PdfImporter
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.inference import chat_with_character
from app.schemas.message import MessageResponse as MessageSchema
from app.services.message import MessageService
from app.services.memory import working_memory as wm
from app.schemas.scene import SceneCreate, SceneUpdate, SceneResponse
from app.services.scene import SceneService
from app.schemas.memory import MemoryEntry
from app.services.vector_memory import vector_memory
from app.services.group_chat import group_chat
from app.providers import get_provider
from app.config import settings

router = APIRouter()


@router.get("/")
def root():
    return {"message": "ARE API"}


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/health/llm")
async def health_llm():
    try:
        provider = get_provider()
        base_url = getattr(provider, "base_url", "")
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.get(base_url)
        return {"status": "ok", "provider": type(provider).__name__}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.post("/characters", response_model=CharacterResponse, status_code=201)
def create_character(data: CharacterCreate, db: Session = Depends(get_db)):
    service = CharacterService(db)
    char = service.create(data)
    return _char_to_response(char)


@router.get("/characters", response_model=list[CharacterResponse])
def list_characters(db: Session = Depends(get_db)):
    service = CharacterService(db)
    return [_char_to_response(c) for c in service.list_all()]


@router.get("/characters/{character_id}", response_model=CharacterResponse)
def get_character(character_id: str, db: Session = Depends(get_db)):
    service = CharacterService(db)
    char = service.get(character_id)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    return _char_to_response(char)


@router.put("/characters/{character_id}", response_model=CharacterResponse)
def update_character(
    character_id: str, data: CharacterUpdate, db: Session = Depends(get_db)
):
    service = CharacterService(db)
    char = service.update(character_id, data)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    return _char_to_response(char)


@router.delete("/characters/{character_id}", status_code=204)
def delete_character(character_id: str, db: Session = Depends(get_db)):
    service = CharacterService(db)
    if not service.delete(character_id):
        raise HTTPException(status_code=404, detail="Character not found")


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, db: Session = Depends(get_db)):
    service = CharacterService(db)
    character = service.get(request.character_id)
    if not character:
        raise HTTPException(status_code=404, detail="Character not found")

    session_id = request.session_id or str(uuid.uuid4())
    wm.create_session(session_id)
    if not wm.get_history(session_id):
        wm.load_from_db(session_id, db)

    provider = get_provider(request.provider) if request.provider else None

    try:
        scene_characters = [character]
        if request.scene_id:
            scene_service = SceneService(db)
            scene_ids = scene_service.get_scene_characters(request.scene_id)
            # Support scenes created before character_ids included their owner.
            if character.id not in scene_ids:
                scene_ids.insert(0, character.id)
            scene_characters = [c for cid in scene_ids if (c := service.get(cid))]

        if len(scene_characters) > 1:
            response = await group_chat.chat_in_scene(
                scene_characters, session_id, request.message,
                target_npc=request.target_npc, db=db, provider=provider,
                scene_id=request.scene_id,
            )
        else:
            response = await chat_with_character(
                character, session_id, request.message,
                db=db, provider=provider, scene_id=request.scene_id,
            )
    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail="Cannot reach the LLM backend. Make sure koboldcpp is running on port 5001.",
        )
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"LLM backend error: {e}",
        )

    return ChatResponse(
        session_id=session_id,
        message=response,
    )


@router.get("/memories/character/{character_id}", response_model=list[MemoryEntry])
def list_memories(
    character_id: str,
    memory_type: str = "",
    db: Session = Depends(get_db),
):
    return vector_memory.get_memories(
        character_id=character_id,
        memory_type=memory_type or None,
        limit=50,
        db=db,
    )


@router.get("/memories/{memory_id}", response_model=MemoryEntry)
def get_memory(memory_id: str, db: Session = Depends(get_db)):
    entry = vector_memory.get_memory_by_id(memory_id, db)
    if not entry:
        raise HTTPException(status_code=404, detail="Memory not found")
    return entry


@router.put("/memories/{memory_id}", response_model=MemoryEntry)
def update_memory(memory_id: str, data: dict, db: Session = Depends(get_db)):
    allowed = {"summary", "content", "importance", "memory_type"}
    kwargs = {k: v for k, v in data.items() if k in allowed}
    entry = vector_memory.update_memory(memory_id, db, **kwargs)
    if not entry:
        raise HTTPException(status_code=404, detail="Memory not found")
    return entry


@router.delete("/memories/{memory_id}", status_code=204)
def delete_memory(memory_id: str, db: Session = Depends(get_db)):
    if not vector_memory.delete_memory(memory_id, db):
        raise HTTPException(status_code=404, detail="Memory not found")


@router.get("/messages/{session_id}", response_model=list[MessageSchema])
def get_messages(session_id: str, db: Session = Depends(get_db)):
    service = MessageService(db)
    msgs = service.get_session_messages(session_id)
    return [
        MessageSchema(
            id=m.id,
            session_id=m.session_id,
            scene_id=m.scene_id,
            character_id=m.character_id,
            role=m.role,
            content=m.content,
            created_at=m.created_at.isoformat() if m.created_at else "",
        )
        for m in msgs
    ]


IMPORTERS = [JsonImporter, YamlImporter, MarkdownImporter, PdfImporter]


@router.post("/characters/import", status_code=201)
def import_character(file: UploadFile = File(...), db: Session = Depends(get_db)):
    raw_content = file.file.read()
    is_pdf = raw_content.startswith(b"%PDF") or (file.filename or "").lower().endswith(".pdf")

    if is_pdf:
        result = PdfImporter.parse_bytes(raw_content)
    else:
        content = raw_content.decode("utf-8", errors="replace")
        result = None
        for importer_cls in (JsonImporter, YamlImporter, MarkdownImporter):
            if importer_cls.detect(content):
                result = importer_cls.parse(content)
                break

    if not result:
        raise HTTPException(status_code=400, detail="Unrecognized file format")

    if result.errors:
        raise HTTPException(status_code=422, detail=result.errors)

    service = CharacterService(db)
    char = service.create(CharacterCreate(
        name=result.name,
        race=result.race,
        character_class=result.character_class,
        alignment=result.alignment,
        personality=result.personality,
    ))
    return _char_to_response(char)


def _char_to_response(char) -> CharacterResponse:
    return CharacterResponse(
        id=char.id,
        name=char.name,
        race=char.race,
        character_class=char.character_class,
        alignment=char.alignment,
        personality=char.personality or {},
        scope=char.scope or {},
        guardrails_config=char.guardrails_config or {},
        voice_preset=char.voice_preset or "",
        voice_speed=char.voice_speed or "1.0",
        created_at=char.created_at.isoformat() if char.created_at else "",
    )


@router.post("/scenes", response_model=SceneResponse, status_code=201)
def create_scene(data: SceneCreate, db: Session = Depends(get_db)):
    service = SceneService(db)
    scene = service.create(data)
    return _scene_to_response(scene)


@router.get("/scenes/character/{character_id}", response_model=list[SceneResponse])
def list_scenes(character_id: str, db: Session = Depends(get_db)):
    service = SceneService(db)
    return [_scene_to_response(s) for s in service.list_by_character(character_id)]


@router.get("/scenes/{scene_id}", response_model=SceneResponse)
def get_scene(scene_id: str, db: Session = Depends(get_db)):
    service = SceneService(db)
    scene = service.get(scene_id)
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    return _scene_to_response(scene)


@router.put("/scenes/{scene_id}", response_model=SceneResponse)
def update_scene(scene_id: str, data: SceneUpdate, db: Session = Depends(get_db)):
    service = SceneService(db)
    scene = service.update(scene_id, data)
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    return _scene_to_response(scene)


@router.post("/scenes/{scene_id}/start", response_model=SceneResponse)
def start_scene(scene_id: str, db: Session = Depends(get_db)):
    service = SceneService(db)
    scene = service.start_scene(scene_id)
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    return _scene_to_response(scene)


@router.post("/scenes/{scene_id}/end", response_model=SceneResponse)
def end_scene(scene_id: str, db: Session = Depends(get_db)):
    service = SceneService(db)
    scene = service.end_scene(scene_id)
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    return _scene_to_response(scene)


@router.post("/scenes/{scene_id}/characters", response_model=SceneResponse)
def add_scene_character(scene_id: str, character_id: str, db: Session = Depends(get_db)):
    service = SceneService(db)
    scene = service.add_character_to_scene(scene_id, character_id)
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    return _scene_to_response(scene)


@router.get("/scenes/{scene_id}/characters", response_model=list[CharacterResponse])
def list_scene_characters(scene_id: str, db: Session = Depends(get_db)):
    service = SceneService(db)
    char_service = CharacterService(db)
    char_ids = service.get_scene_characters(scene_id)
    characters = []
    for cid in char_ids:
        char = char_service.get(cid)
        if char:
            characters.append(_char_to_response(char))
    return characters


def _scene_to_response(scene) -> SceneResponse:
    return SceneResponse(
        id=scene.id,
        character_id=scene.character_id,
        character_ids=scene.character_ids.split(",") if scene.character_ids else [],
        name=scene.name,
        description=scene.description,
        status=scene.status,
        created_at=scene.created_at.isoformat() if scene.created_at else "",
        ended_at=scene.ended_at.isoformat() if scene.ended_at else None,
    )
