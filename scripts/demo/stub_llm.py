"""A tiny OpenAI-compatible stub for the user-guide demo.

It exists only so the guide screenshots can include one live chat turn (speaker
attribution, intent badge, validation) without loading a real model.  It answers
the three structured calls the turn makes — classifier, validator, memory
extraction — and streams a canned in-character reply.

Run on its own::

    backend/.venv/Scripts/python.exe -m uvicorn scripts.demo.stub_llm:app --port 5099

The demo backend is pointed at it with KOBOLDCPP_BASE_URL.
"""
from __future__ import annotations

import json
import re

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI(title="ChatPG demo LLM stub")

MODEL = "demo-qwen2.5-7b"


def _system_text(messages: list[dict]) -> str:
    return "\n".join(str(m.get("content", "")) for m in messages if m.get("role") == "system")


def _classifier_reply(system: str) -> dict:
    # The prompt repeats the intent descriptions after the player message, and
    # those descriptions mention dice and hit points.  Match only the message
    # line so an ordinary question is not misread as meta-gaming.
    match = re.search(
        r"Player message:\s*(.*?)\n\s*\nChoose exactly one intent:", system, re.DOTALL
    )
    message = match.group(1) if match else system
    if re.search(r"\b(dice|rolled|hit points?|stat block|initiative)\b", message, re.IGNORECASE):
        return {
            "intent": "meta_gaming",
            "confidence": 0.93,
            "explanation": "Cites dice results to settle an in-world outcome.",
        }
    if re.search(r"\b(out of character|ooc)\b", message, re.IGNORECASE):
        return {
            "intent": "ooc_question",
            "confidence": 0.9,
            "explanation": "Steps outside the fiction to ask about the game.",
        }
    return {
        "intent": "in_character",
        "confidence": 0.9,
        "explanation": "Speaks or acts inside the fiction.",
    }


def _generation_reply(system: str) -> str:
    # The prompt opens with "You are <name>."; other scene characters are
    # mentioned later, so match the speaker, not any name in the text.
    match = re.search(r"You are ([^.\n]+)\.", system)
    speaker = match.group(1) if match else ""
    if "Aldric" in speaker:
        return (
            "*Aldric sets down his cup and glances toward the door.* \"Rain like this "
            "hides a lot of sounds. Stay where the firelight reaches, and keep your "
            "back to the wall.\""
        )
    if "Mirelle" in speaker:
        return (
            "*Mirelle grins and tunes a string.* \"A drowned bell, a sealed letter, "
            "and a Duke who won't name an heir? I'll need more wine.\""
        )
    return (
        "*Lysandra's eyes narrow at the mention of dice.* \"I don't know what game "
        "you're playing, but the Duke's business isn't settled by a throw. Ask me "
        "plainly, and I'll answer plainly.\""
    )


def _content_for(messages: list[dict]) -> str:
    system = _system_text(messages)
    if "Classify the following message" in system:
        return json.dumps(_classifier_reply(system))
    if "Validate this NPC response" in system:
        return json.dumps({
            "passed": True,
            "issues": [],
            "safe_fallback": "",
            "emotion": "neutral",
            "category": "none",
            "confidence": 0.9,
        })
    if "Extract important memories" in system:
        return json.dumps({"memories": []})
    return _generation_reply(system)


def _completion(content: str, *, stream: bool) -> dict:
    return {
        "id": "chatcmpl-demo",
        "object": "chat.completion",
        "model": MODEL,
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": content},
            "finish_reason": "stop",
        }],
        "usage": {
            "prompt_tokens": 120,
            "completion_tokens": max(1, len(content) // 4),
            "total_tokens": 120 + max(1, len(content) // 4),
        },
        "stream": stream,
    }


def _sse(delta: str) -> str:
    return "data: " + json.dumps({
        "id": "chatcmpl-demo",
        "object": "chat.completion.chunk",
        "model": MODEL,
        "choices": [{"index": 0, "delta": {"content": delta}, "finish_reason": None}],
    }) + "\n\n"


@app.get("/v1/models")
def models() -> dict:
    return {"object": "list", "data": [{"id": MODEL, "object": "model"}]}


@app.post("/v1/chat/completions")
async def completions(request: Request):
    body = await request.json()
    messages = body.get("messages") or []
    content = _content_for(messages)

    if body.get("stream"):
        async def events():
            for word in re.findall(r"\S+\s*", content):
                yield _sse(word)
            yield "data: [DONE]\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    return JSONResponse(_completion(content, stream=False))


if __name__ == "__main__":
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(description="Deterministic OpenAI-compatible stub for demos.")
    parser.add_argument("--port", type=int, default=5099)
    args = parser.parse_args()
    uvicorn.run(app, host="127.0.0.1", port=args.port)
