import httpx
import streamlit as st
from typing import Optional

API_BASE = "http://localhost:8000"


def _client() -> httpx.Client:
    return httpx.Client(base_url=API_BASE, timeout=120)


def health_llm() -> dict:
    try:
        r = _client().get("/health/llm", timeout=5)
        return r.json()
    except Exception as e:
        return {"status": "error", "message": str(e)}


def list_characters() -> list[dict]:
    r = _client().get("/characters")
    r.raise_for_status()
    return r.json()


def create_character(name: str, race: str = "", character_class: str = "",
                     alignment: str = "", personality: str = "{}") -> dict:
    import json
    try:
        personality_dict = json.loads(personality) if personality.strip() else {}
    except json.JSONDecodeError:
        personality_dict = {}
    r = _client().post("/characters", json={
        "name": name,
        "race": race,
        "character_class": character_class,
        "alignment": alignment,
        "personality": personality_dict,
    })
    r.raise_for_status()
    return r.json()


def update_character(char_id: str, data: dict) -> dict:
    r = _client().put(f"/characters/{char_id}", json=data)
    r.raise_for_status()
    return r.json()


def delete_character(char_id: str) -> None:
    r = _client().delete(f"/characters/{char_id}")
    r.raise_for_status()


def get_character(char_id: str) -> dict:
    r = _client().get(f"/characters/{char_id}")
    r.raise_for_status()
    return r.json()


def list_scenes(character_id: str) -> list[dict]:
    r = _client().get(f"/scenes/character/{character_id}")
    r.raise_for_status()
    return r.json()


def create_scene(character_id: str, name: str, description: str = "") -> dict:
    r = _client().post("/scenes", json={
        "character_id": character_id,
        "name": name,
        "description": description,
    })
    r.raise_for_status()
    return r.json()


def start_scene(scene_id: str) -> dict:
    r = _client().post(f"/scenes/{scene_id}/start")
    r.raise_for_status()
    return r.json()


def end_scene(scene_id: str) -> dict:
    r = _client().post(f"/scenes/{scene_id}/end")
    r.raise_for_status()
    return r.json()


def get_scene_characters(scene_id: str) -> list[dict]:
    r = _client().get(f"/scenes/{scene_id}/characters")
    r.raise_for_status()
    return r.json()


def add_scene_character(scene_id: str, character_id: str) -> dict:
    r = _client().post(f"/scenes/{scene_id}/characters?character_id={character_id}")
    r.raise_for_status()
    return r.json()


def get_messages(session_id: str) -> list[dict]:
    r = _client().get(f"/messages/{session_id}")
    r.raise_for_status()
    return r.json()


def chat(character_id: str, message: str,
         session_id: Optional[str] = None,
         scene_id: Optional[str] = None,
         provider: Optional[str] = None,
         target_npc: Optional[str] = None) -> dict:
    body = {
        "character_id": character_id,
        "message": message,
    }
    if session_id:
        body["session_id"] = session_id
    if scene_id:
        body["scene_id"] = scene_id
    if provider:
        body["provider"] = provider
    if target_npc:
        body["target_npc"] = target_npc
    r = _client().post("/chat", json=body)
    r.raise_for_status()
    return r.json()


def list_memories(character_id: str, memory_type: str = "") -> list[dict]:
    params = {}
    if memory_type:
        params["memory_type"] = memory_type
    r = _client().get(f"/memories/character/{character_id}", params=params)
    r.raise_for_status()
    return r.json()


def get_memory(memory_id: str) -> dict:
    r = _client().get(f"/memories/{memory_id}")
    r.raise_for_status()
    return r.json()


def update_memory(memory_id: str, data: dict) -> dict:
    r = _client().put(f"/memories/{memory_id}", json=data)
    r.raise_for_status()
    return r.json()


def delete_memory(memory_id: str) -> None:
    r = _client().delete(f"/memories/{memory_id}")
    r.raise_for_status()


def list_voices() -> list[str]:
    try:
        r = _client().get("/voices")
        return r.json().get("voices", [])
    except Exception:
        return []


def tts(text: str, voice: str = "") -> bytes:
    r = _client().post("/tts", json={"text": text, "voice": voice})
    r.raise_for_status()
    return r.content


def stt(audio_bytes: bytes) -> str:
    r = _client().post("/stt", files={"file": ("audio.wav", audio_bytes, "audio/wav")})
    r.raise_for_status()
    return r.json()["text"]
