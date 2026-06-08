# Character Engine

## Character Schema

```json
{
  "name":"Captain Aric",
  "race":"Human",
  "class":"Fighter",
  "alignment":"Lawful Good"
}
```

## Personality Model

### Traits
Behavioral tendencies.

### Ideals
Core values.

### Bonds
Attachments.

### Flaws
Weaknesses.

## Relationship Model

```json
{
  "target":"Player A",
  "trust":75,
  "respect":40,
  "fear":10
}
```

## Emotional State

Current values:
- anger
- fear
- joy
- sadness
- confidence

## Character Import

Supported:
- PDF
- JSON
- Markdown
- YAML

## Scope Definition

Each character has a scope that defines what it knows and can talk about:

```json
{
  "world_type": "fantasy",
  "knowledge_focus": ["military", "local politics", "trade routes"],
  "knowledge_era": "medieval"
}
```

### world_type

Categories like fantasy, sci-fi, modern, historical, cyberpunk, custom. Used by the intent classifier to determine out-of-scope topics.

### knowledge_focus

Topics the character is knowledgeable about. The character may have incorrect or incomplete knowledge outside these topics.

### knowledge_era

Broad temporal setting. Used to detect anachronistic references.

## Guardrails Config

```json
{
  "guardrails": {
    "enabled": true,
    "ooc_allowed": true,
    "block_out_of_scope": true,
    "block_meta_gaming": true,
    "convincing_enabled": true,
    "convincing_difficulty": "medium",
    "strictness": 3,
    "dm_override": true,
    "log_violations": true,
    "custom_scope_rules": []
  }
}
```

See `CONVERSATION_CONTROL.md` for full details.

## Behavior Modes

- Deterministic
- Balanced
- Creative
- Chaotic
