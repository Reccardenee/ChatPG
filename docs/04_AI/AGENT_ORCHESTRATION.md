# Agent Orchestration

## Problem

Multiple NPCs in the same conversation need to decide who speaks when.

## Solution

Agent Router.

### Flow

```
Player Message

    ↓

Router

    ↓

NPC A   NPC B   NPC C
  |       |       |
  ↓       ↓       ↓
priority priority priority
 0.92    0.45    0.10

    ↓

Response Selection
(only highest priority speaks)

    ↓

Output
```

### Speaking Logic

Each NPC evaluates:

```json
{
  "should_respond": true,
  "priority": 0.92,
  "reason": "directly addressed"
}
```

Only NPCs above a configurable threshold respond. Multiple NPCs can respond if their priorities are close (within configured margin).

### Provider Abstraction

```python
Provider
 ├─ Ollama
 ├─ LMStudio
 ├─ OpenAI
 └─ Anthropic
```
