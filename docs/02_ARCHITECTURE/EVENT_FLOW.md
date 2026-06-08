# Event Flow

## Process

```
User sends message

    ↓

Orchestrator receives

    ↓

Character Service loads NPC data

    ↓

Scene context loaded from active session

    ↓

Memory Service retrieves relevant memories
    (Working → Scene → Campaign → Relationships)

    ↓

Prompt Engine assembles prompt stack

    ↓

Inference Service sends to model provider
    (Ollama / LM Studio / OpenAI / Anthropic)

    ↓

Response returned to user

    ↓

Memory extraction runs on new interaction

    ↓

New memories stored (vector + relational)
```

## Multi-NPC Flow

```
Player Message

    ↓

Agent Router

    ↓
   /|\
  / | \
 NPC  NPC  NPC
   A   B   C
  \ | /
   \|/

Response Selection
    (highest priority speaks)

    ↓

Output
```
