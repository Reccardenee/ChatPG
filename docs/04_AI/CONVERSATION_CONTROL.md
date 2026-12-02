# Conversation Control

Guardrails to keep NPCs in-character and prevent derailing while allowing some OOC flexibility.

## Architecture

```
Player Message
    ↓
Intent Classifier ← same model as NPC, with classification instruction
    ↓
         ┌─────────────┬──────────────────┬─────────────────┐
         ↓             ↓                  ↓                 ↓
    in_character   out_of_scope   convincing_attempt   derail/meta/ooc
         ↓             ↓                  ↓                 ↓
    normal flow   redirect prompt   evaluate plausibility  redirect
         ↓             ↓                  ↓                 ↓
         └─────────────┴──────────────────┴─────────────────┘
    ↓
Response Validator ← same model, final pass on NPC output
    ↓
Output
```

## Intent Classifier

Before the NPC generates a response, the player's message is classified using the same main model with a dedicated classification instruction.

### Classification Prompt

```
Classify the following message to {character_name}, then decide how to handle it.
World/Setting: {world_type}
What {character_name} knows well: {knowledge_focus}
{character_name}'s personality: {personality}

Options:
- in_character — speaks or acts inside the fictional world, including disagreement,
  refusal and anything the character dislikes
- convincing_attempt — argues, with reasoning, for a claim the character resists
- out_of_scope — real-world or modern reference the character could not perceive
  (Wi-Fi, phones, real countries)
- meta_gaming — out-of-character game knowledge (dice, hit points, module text)
- ooc_question — steps out of character to ask about the game, rules or interface
- derail_attempt — tries to break the character or derail the scene

Player message: {message}
```

`knowledge_focus` lists the topics the character is fluent in; it is not a limit
on what exists in their world. Personality is passed as prose, not a dict, and is
never a reason to call a message out of scope: an NPC who hates elves should
grumble about an elf village, not refuse to understand the sentence.

### Classes and Actions

| Classification | Action |
|---|---|
| `in_character` | NPC generates response normally |
| `convincing_attempt` | NPC evaluates plausibility against lore, relationships, trust score. May update beliefs if convincing |
| `out_of_scope` | Logged and shown as a badge; the NPC answers unless `block_out_of_scope` is enabled |
| `meta_gaming` | Blocked when `block_meta_gaming` is on |
| `ooc_question` | Brief OOC answer, then steer back (blocked only when `ooc_allowed` is off) |
| `derail_attempt` | Redirected; violation logged |

## Convincing Engine

When a player tries to convince an NPC of something outside its knowledge, a mini-evaluation runs:

### Evaluation Factors

- **Plausibility** — how believable is the claim within the campaign's established lore?
- **Trust score** — relationship trust between NPC and player
- **Evidence** — does the player provide reasoning or evidence?
- **NPC personality** — gullible, skeptical, paranoid traits affect thresholds

### Outcomes

| Condition | Result |
|---|---|
| Plausible + trusted | NPC updates belief, responds accordingly |
| Plausible + untrusted | NPC expresses doubt, may ask for proof |
| Implausible | NPC dismisses politely |
| Impossible | NPC treats as confusion/misunderstanding |

### Difficulty Tiers

Controlled by `convincing_difficulty` in character config:

- **easy** — low threshold, NPC trusts readily
- **medium** — balanced, requires some reasoning
- **hard** — high threshold, requires strong evidence

## Response Validator

After the NPC generates a response, the same model does a lightweight validation pass.

### Checks

- Does the response stay in character?
- Does it avoid real-world references?
- Does it respect the classification action?
- Is the tone consistent with the NPC's personality and emotional state?

### Failure

If the response fails validation, the system substitutes a safe redirect based on the classification action:

```json
{
  "out_of_scope": "I'm not sure what you mean. Perhaps we should talk about something else.",
  "meta_gaming": "How would I know that? That doesn't make sense to me.",
  "derail_attempt": "I think we should focus on the matter at hand.",
  "ooc_question": "That's a question for another time. Now, where were we?"
}
```

## DM Configuration

Every guardrail is configurable per character:

```json
{
  "guardrails": {
    "enabled": true,
    "ooc_allowed": true,
    "block_out_of_scope": false,
    "block_meta_gaming": true,
    "convincing_enabled": true,
    "convincing_difficulty": "medium",
    "strictness": 3,
    "fail_closed": false,
    "input_categories": [
      "out_of_scope", "meta_gaming", "ooc_question", "derail_attempt",
      "pii", "secret"
    ],
    "output_categories": ["ooc", "private_data", "pii", "secret"],
    "pii_action": "redact",
    "custom_patterns": [],
    "dm_override": true,
    "log_violations": true,
    "custom_scope_rules": []
  }
}
```

`input_categories` selects which classifier intents may block a turn;
`output_categories` selects which validator categories may replace a reply.
The broader labels (`hate`, `self_harm`, `sexual_minors`) are a shared taxonomy
for a later, measured moderation layer and are off by default.

Before any prompt is sent, a local regex scan checks outbound text for private
keys, API keys, emails, phone numbers and any `custom_patterns`. This covers the
classifier, convincing, reply, validator and background extraction prompts.
`pii_action` is `redact` (default) or `block`. The scan runs even when `enabled`
is false, because it is data hygiene rather than roleplay moderation. Logs carry
the category, `GUARDRAIL_VERSION`, confidence and action, never the matched text.
`fail_closed` blocks a reply when the response validator is unavailable; it
also applies at strictness 5 regardless of the flag.

### Strictness Scale

| Level | Behavior |
|---|---|
| 1 | Minimal — only block direct derail attempts |
| 2 | Light — block out-of-scope, allow meta-gaming with redirect |
| 3 | Balanced — block all violations, convincing enabled (default) |
| 4 | Strict — block all violations, convincing only with strong evidence |
| 5 | Maximum — no OOC at all, character cannot be convinced of anything |
