import logging

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.services.stt import stt_service
from app.services.stt_prompt import build_initial_prompt_from_context
from app.services.tts import InvalidVoiceError, tts_service

logger = logging.getLogger(__name__)

router = APIRouter()


class TTSRequest(BaseModel):
    text: str = Field(max_length=5000)
    voice: str = ""
    speed: float = Field(1.0, ge=0.25, le=4.0)


# Plain `def` endpoints: FastAPI runs them in a worker thread, so model loading,
# downloads and inference never block the event loop.

@router.post("/tts", response_class=Response)
def text_to_speech(request: TTSRequest):
    if not request.text.strip():
        raise HTTPException(status_code=400, detail="Text is required")
    try:
        audio = tts_service.synthesize(request.text, voice=request.voice, speed=request.speed)
    except InvalidVoiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except httpx.HTTPError as exc:
        logger.warning("Voice download failed: %s", exc)
        raise HTTPException(status_code=502, detail="Could not download the requested voice")
    except Exception:
        logger.exception("TTS failed")
        raise HTTPException(status_code=500, detail="Speech synthesis failed")
    return Response(content=audio, media_type="audio/wav")


@router.post("/stt")
def speech_to_text(
    file: UploadFile = File(...),
    character_id: str = Form(""),
    scene_id: str = Form(""),
    session_id: str = Form(""),
    db: Session = Depends(get_db),
):
    limit = settings.max_upload_mb * 1024 * 1024
    audio_bytes = file.file.read(limit + 1)
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="No audio uploaded")
    if len(audio_bytes) > limit:
        raise HTTPException(status_code=413, detail=f"Audio larger than {settings.max_upload_mb} MB")
    initial_prompt = ""
    if settings.whisper_initial_prompt_enabled:
        initial_prompt = build_initial_prompt_from_context(
            db,
            character_id=character_id,
            scene_id=scene_id,
            session_id=session_id,
        )
    try:
        result = stt_service.transcribe_detailed(
            audio_bytes, initial_prompt=initial_prompt,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Unreadable audio: {exc}")
    except Exception:
        logger.exception("STT failed")
        raise HTTPException(status_code=500, detail="Speech recognition failed")
    return result.to_dict()


@router.get("/voices")
def list_voices(all: bool = False):
    try:
        voices = tts_service.list_voices(include_catalog=all)
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Could not fetch the Piper voice catalog")
    return {"voices": voices, "installed": tts_service.installed_voices()}
