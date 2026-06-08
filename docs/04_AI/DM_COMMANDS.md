# DM Commands

DM commands are prefixed with `/` and processed before any NPC response generation. They allow the DM to control the scene, force NPC actions, and manage the conversation.

## Commands

### `/act <NPC> <action description>`
Forces an NPC to perform a described action without generating dialogue.
```
/act Guard Captain He draws his sword and steps forward menacingly.
```

### `/say <NPC> <dialogue>`
Forces an NPC to speak exact dialogue text. Skips generation entirely.
```
/say Guard Captain "State your business in the city."
```

### `/narrate <description>`
Inserts pure narration into the scene. No NPC responds.
```
/narrate The wind howls through the mountain pass as snow begins to fall.
```

### `/ooc <message>`
Sends an out-of-character message to the player. The NPC does not respond.
```
/ooc This encounter is meant to be stealth-focused, but you can fight if you prefer.
```

### `/retry`
Regenerates the last NPC response. Uses the same conversation context but with a new generation call.

### `/scene set <name> [description]`
Sets or updates the current scene. If no scene exists, creates one.
```
/scene set The Dark Forest A spooky forest at night, filled with strange sounds.
```

### `/inject <memory>`
Injects a memory into the current scene context. The NPC will have access to this memory in subsequent responses.
```
/inject The tavern keeper is secretly a retired adventurer who knows the password.
```

### `/strictness <1-5>`
Temporarily overrides the guardrail strictness level for the current conversation.
- 1 = Minimal — only block direct derail attempts
- 3 = Balanced — default, block violations with convincing enabled
- 5 = Maximum — no OOC, character cannot be convinced

### `/character <id> <json_update>`
Modifies a character on the fly. Accepts partial JSON update.
```
/character abc-123 {"alignment": "Chaotic Evil", "personality": {"traits": ["scheming"]}}
```

### `/help`
Lists all available DM commands.
