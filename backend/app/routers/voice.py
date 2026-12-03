import base64
import json
import logging

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.responses import StreamingResponse

from app.config import settings
from app.database import get_db
from app.services.stt import stt_service
from app.services.stt_prompt import build_initial_prompt_from_context
from app.services.tts import (
    InvalidVoiceError,
    float_to_pcm16,
    tts_service,
)
from app.services.tts_style import InvalidStyleError, resolve_style

logger = logging.getLogger(__name__)

router = APIRouter()


class TTSRequest(BaseModel):
    text: str = Field(max_length=5000)
    voice: str = ""
    speed: float = Field(1.0, ge=0.25, le=4.0)
    style: str = Field("", max_length=40)


# Plain `def` endpoints: FastAPI runs them in a worker thread, so model loading,
# downloads and inference never block the event loop.

@router.post("/tts", response_class=Response)
def text_to_speech(request: TTSRequest):
    if not request.text.strip():
        raise HTTPException(status_code=400, detail="Text is required")
    try:
        audio = tts_service.synthesize(
            request.text,
            voice=request.voice,
            speed=request.speed,
            style=request.style,
        )
    except (InvalidVoiceError, InvalidStyleError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except httpx.HTTPError as exc:
        logger.warning("Voice download failed: %s", exc)
        raise HTTPException(status_code=502, detail="Could not download the requested voice")
    except Exception:
        logger.exception("TTS failed")
        raise HTTPException(status_code=500, detail="Speech synthesis failed")
    return Response(content=audio, media_type="audio/wav")


@router.post("/tts/stream")
def stream_text_to_speech(request: TTSRequest):
    """Stream synthesized speech as Server-Sent Events with base64 PCM16 audio.

    `event: start` names the voice and precedes model loading; each `audio`
    event is one Piper sentence chunk; `done` ends the stream. A synthesis
    failure after headers is reported as an `error` event because the status
    code is already committed.
    """
    if not request.text.strip():
        raise HTTPException(status_code=400, detail="Text is required")
    try:
        voice = tts_service.validate_voice(
            request.voice or settings.default_voice_preset
        )
        style = resolve_style(request.style)
    except (InvalidVoiceError, InvalidStyleError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    def events():
        yield _sse("start", {"voice": voice, "style": style.name})
        count = 0
        try:
            for index, (audio, sample_rate) in enumerate(
                tts_service.stream(
                    request.text,
                    voice=voice,
                    speed=request.speed,
                    style=request.style,
                )
            ):
                count = index + 1
                yield _sse(
                    "audio",
                    {
                        "index": index,
                        "sample_rate": sample_rate,
                        "duration_seconds": round(len(audio) / sample_rate, 3),
                        "pcm": base64.b64encode(float_to_pcm16(audio)).decode("ascii"),
                    },
                )
            yield _sse("done", {"chunks": count})
        except InvalidVoiceError as exc:
            logger.warning("Unknown voice: %s", exc)
            yield _sse("error", {"detail": str(exc)})
        except httpx.HTTPError as exc:
            logger.warning("Voice download failed: %s", exc)
            yield _sse("error", {"detail": "Could not download the requested voice"})
        except Exception:
            logger.exception("Streaming TTS failed")
            yield _sse("error", {"detail": "Speech synthesis failed"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, separators=(',', ':'))}\n\n"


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
