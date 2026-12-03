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

### Goals

A character can have two kinds of goals:

- **Persistent** goals belong to the character and apply in every scene.
- **Scene-local** goals apply only in the scene they were created for.

Each goal carries a `priority` (`low`, `normal`, `high`), a `status` (`active`,
`achieved`, `abandoned`) and a `secret` flag. Active goals are included in the
prompt: scene-local goals first, then persistent goals. The prompt marks the
goal scope and priority. Private goals add an instruction not to state the goal
verbatim, call it a goal, or admit it exists; the character should pursue it
through choices, questions and subtext. Completed goals are not included.

Goals are stored in `character_goals` and managed through
`/characters/{id}/goals` and `/goals/{goal_id}`. The character editor's Goals
tab is the UI. `personality.goal`/`goals` remains the free-form drive line; it
is independent of these structured goals.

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
    "block_out_of_scope": false,
    "block_meta_gaming": false,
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
