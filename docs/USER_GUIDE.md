# ChatPG — Player's Guide

ChatPG is a local-first roleplay engine. You create characters, put them in a scene,
and talk to them. They remember what happened, they can be joined by other characters,
and they stay in character even when you test them.

Everything runs on your own computer. Your characters, scenes, memories and documents
live in a single SQLite file on your disk. Nothing is uploaded unless you deliberately
choose a cloud language model (OpenAI or Anthropic).

> The screenshots in this guide use a demo cast — **Lysandra Vane**, **Aldric Thorn** and
> **Mirelle Ash** — and a demo scene called *The Broken Crown Inn*. Your own characters
> and conversations will look different. The interface is the same.

The sidebar logo says **ARE** (AI Roleplay Engine). That is the engine underneath
ChatPG; the app and this guide call it ChatPG.

---

## Contents

1. [Before you start](#1-before-you-start)
2. [Starting and stopping](#2-starting-and-stopping)
3. [Your first session](#3-your-first-session)
4. [The screen at a glance](#4-the-screen-at-a-glance)
5. [Characters](#5-characters)
6. [Chat](#6-chat)
7. [Scenes](#7-scenes)
8. [Memories](#8-memories)
9. [Lorebook](#9-lorebook)
10. [DM commands](#10-dm-commands)
11. [Guardrails](#11-guardrails)
12. [Settings, models and voice](#12-settings-models-and-voice)
13. [Your data and privacy](#13-your-data-and-privacy)
14. [Troubleshooting](#14-troubleshooting)
15. [FAQ](#15-faq)
16. [Keyboard shortcuts](#16-keyboard-shortcuts)

---

## 1. Before you start

You need:

- Windows 10 or 11, 64-bit.
- A browser (Edge, Chrome or Firefox).
- 10 GB of free disk space minimum, 15 GB recommended, for the app, the language model,
  the voice models and the speech-to-text model.
- 8 GB of RAM for a small (3B) model; **16 GB is recommended** for the 7B model used in
  the test build.
- An NVIDIA graphics card is optional. With 4 GB of video memory or more the app uses it
  automatically; 6 GB or more is recommended for the 7B model. Without one the app still
  works, just more slowly.

You do **not** need Python, Node.js, a command line, or administrator rights when you use
the packaged Windows build.

Not sure whether your PC is ready? Double-click **`Check My PC.bat`** in the release
folder. It reads your Windows version, memory, free disk space and graphics card, prints a
plain-language verdict, and saves `pc-specs.txt` next to the launcher. It changes nothing.
If you need help, send that file to whoever gave you ChatPG.

If you are running from source instead, see the developer quick start in the repository
`README.md`.

---

## 2. Starting and stopping

### Packaged Windows build

1. Extract the release ZIP to a normal folder such as `C:\ChatPG`.
   Avoid `Program Files` and OneDrive-synced folders.
2. The first time only, double-click **`START HERE.bat`**. It installs the private Python
   runtime, downloads the language model and prepares the app. This can take a while and
   needs an internet connection.
3. When setup finishes, the browser opens at **http://127.0.0.1:8000**.
4. On later days, double-click **`Start ChatPG.bat`**. A console window opens and the
   browser follows. Keep the console window open while you play.
5. To stop, close the ChatPG console window, or double-click **`Stop ChatPG.bat`**.

The first launch is slower because the embedding model, the speech-to-text model and the
chosen voice may still need to download. Later launches reuse the local copies.

### What setup installs, and where

Setup keeps the app self-contained, but Windows does not let it put a Python runtime
inside a portable folder, so a few support files live in your user profile:

| What | Where | Safe to delete? |
|---|---|---|
| The app, its packages, the model server and the language model | The extracted ChatPG folder (`backend\.venv`, `koboldcpp.exe`, `models\`) | Yes, by deleting the folder |
| Your characters, scenes, chats and memories | `backend\are.db` | No — back it up first |
| Private Python 3.12 (about 65 MB) | `%APPDATA%\uv\python` | Yes, if you do not use uv elsewhere |
| Installer cache | `%LOCALAPPDATA%\uv\cache` | Yes |
| Embedding and speech-to-text models (a few GB, downloaded on first use) | `%USERPROFILE%\.cache\huggingface` | Yes; they download again |

Setup needs no administrator rights and creates no Windows service, startup entry or
Control Panel entry.

### Removing ChatPG

1. Stop ChatPG.
2. Copy `backend\are.db` somewhere if you want to keep your data.
3. Delete the whole ChatPG folder.
4. Optionally delete `%APPDATA%\uv\python`, `%LOCALAPPDATA%\uv\cache` and
   `%USERPROFILE%\.cache\huggingface`.

### Running from source

From the repository root:

```powershell
.\scripts\start-chatpg.ps1 -KoboldCpp .\koboldcpp.exe -Model .\models\Qwen2.5-7B-Instruct-Q4_K_M.gguf
```

Open **http://127.0.0.1:5173**. The launcher starts the backend, the frontend and the
local model server, and writes logs to `.\logs`.

### Is the model awake?

The bottom of the sidebar shows two status lines:

- **Backend: connected** — the app itself is running.
- **LLM: koboldcpp** (or another provider) — the language model is reachable.

If the LLM line says **offline**, the interface still opens and your data is safe, but
replies will fail until the model server is running.

---

## 3. Your first session

This takes about five minutes.

1. **Start ChatPG** and open the app in your browser.
2. Go to **Characters** and click **Import**. Choose
   `examples/sample-character.json` from the release folder (or the repository
   `examples/` folder). A character called **Sera Whitlock** appears.
3. Go to **Scenes**, select **Sera Whitlock**, and click **Create Scene**. Name it
   something like *The Broken Crown Inn* and add a one-line description.
4. Click **Play** on the scene, or go to **Chat** and pick Sera and the scene at the top.
5. Type a message and press **Enter**. For example:

   > I take a seat near the hearth and ask the innkeeper whether the Duke's envoy has
   > arrived yet.

6. Sera answers in character. Her reply is saved automatically.
7. Optional: go to **Lorebook**, select Sera, click **Add Document**, and paste
   `examples/sample-lorebook.md`. Relevant excerpts are recalled in later turns.

That is the whole loop: **character → scene → conversation → memory**.

---

## 4. The screen at a glance

![Dashboard](images/user-guide/01-dashboard.png)

The sidebar is always available:

| Item | What it does |
|------|--------------|
| **Dashboard** | Counts, recent conversations, model status and quick actions. |
| **Characters** | Create, import, edit and delete characters. |
| **Chat** | Talk to a character, alone or in a scene. |
| **Scenes** | Create, start, end and edit scenes and their participants. |
| **Memories** | See and edit what a character remembers. |
| **Lorebook** | Setting notes and reference documents for a character. |
| **Light mode / Dark mode** | Switches the theme. Dark is the default. |

The dashboard shows four counters — characters, scenes (with how many are active),
messages and memories — plus your recent conversations, the language-model status and
shortcuts to the most common actions.

---

## 5. Characters

![Characters](images/user-guide/02-characters.png)

A character is more than a name. The sheet has five tabs: **Basics**, **Persona**,
**Guardrails**, **Goals** and **Voice**.

### Create a character

Click **Create Character**. The sheet slides in from the right.

![Create Character — Basics](images/user-guide/03-character-basics.png)

**Basics** holds the name (required), race, class and alignment. Only the name is
mandatory; the rest is flavour that the model sees in the prompt.

### Persona

![Create Character — Persona](images/user-guide/04-character-persona.png)

- **Traits** — short labels. Type one and press **Enter**; click the small × to remove it.
- **Description** — who they are, what they want, what they hide. This is the most
  important field for a convincing character.
- **Way of speaking** — rhythm, vocabulary, accent, verbal tics.
- **World / setting** — the fictional world the character belongs to. The guardrails use
  this to spot genuinely out-of-scope topics.
- **Knows about** — topics the character is fluent in (court politics, medicine, local
  gossip). This is a hint, not a hard limit.
- **Advanced: personality as JSON** and **Advanced: scope as JSON** — for extra keys such
  as `ideals`, `bonds`, `flaws` or `relationships`. Most people never need these.

### Import a character sheet

Click **Import** and choose a `.json`, `.yaml`, `.yml`, `.md`, `.txt` or `.pdf` file
(up to 10 MB). The importer reads:

- name, race, class, alignment;
- personality fields, including traits, description, speech, ideals, bonds and flaws.

Voice, guardrails, world scope and goals are **not** imported. Set those on the sheet
afterwards. Import never fails just because a sheet contains odd or instruction-like
text; the app logs a warning instead.

A minimal JSON sheet looks like this:

```json
{
  "name": "Sera Whitlock",
  "race": "Human",
  "class": "Rogue",
  "alignment": "Chaotic Neutral",
  "personality": {
    "traits": ["quick-fingered", "loyal", "superstitious"],
    "description": "A dockside thief with a good ear for locks.",
    "speech": "Fast, low, plenty of dock slang."
  }
}
```

Markdown works too:

```markdown
# Sera Whitlock

**Race:** Human
**Class:** Rogue
**Alignment:** Chaotic Neutral

- **Traits:** quick-fingered, loyal, superstitious
- **Description:** A dockside thief with a good ear for locks.
```

### Guardrails

![Create Character — Guardrails](images/user-guide/05-character-guardrails.png)

These control how the character reacts to messages that leave the fiction. The defaults
are deliberately gentle: the app classifies and labels such messages, but the character
still answers. See [Guardrails](#11-guardrails) for the full explanation.

### Goals

![Character goals](images/user-guide/07-character-goals.png)

Goals save immediately. A goal can be **persistent** (all scenes) or tied to one scene.
Priority is low, normal or high. A **private** goal shapes what the character notices and
does but is never stated outright. Click **Done** to mark a goal achieved, or the bin to
delete it.

Goals are only available after the character exists, so create the character first.

### Voice

![Create Character — Voice](images/user-guide/06-character-voice.png)

Choose a Piper voice, a style and a speed. **Preview voice** speaks a sample line. Voices
that are not installed yet say *downloads on first use*; the first preview or read-aloud
waits for the download.

Styles are small prosody presets: `neutral`, `whisper`, `soft`, `loud`, `excited`,
`angry`, `sad` and `calm`. Inline tags in a reply, such as `[whisper]` or `[angry]`, can
override the style for that segment.

### Edit and delete

Use the pencil on a character card to edit; use the bin to delete. Deleting a character
also removes their scenes, messages, memories and documents. The confirmation dialog
tells you before anything is removed.

---

## 6. Chat

![Chat in a scene](images/user-guide/08-chat-scene.png)

Pick a character at the top left. If you have scenes, pick one in the **Session** menu.
The header then shows the scene name and its participants.

### Sending a message

Type in the box at the bottom and press **Enter**. **Shift+Enter** adds a new line.
**Esc** stops a reply that is still being generated.

Your message and the reply are saved as soon as they are produced. Conversations are
remembered per character and per scene, so you can close the browser and come back later.

### Message actions

![Message actions](images/user-guide/17-message-actions.png)

Under every NPC reply there are three actions:

- **Regenerate** — ask for a different reply to your last message. The previous reply is
  replaced.
- **Copy** — copy the reply text.
- **Read aloud** — speak the reply with the character's voice.

The last reply shows the actions all the time; hover an older reply to reveal them.

### The microphone

If your browser supports it, a microphone button appears in the composer. Click it, speak,
and click again to stop. The recording is transcribed locally with Whisper and inserted
into the message box; you can edit it before sending. A low-confidence warning means you
should check the text.

The first transcription downloads the Whisper model. It is a few hundred megabytes, so
allow a little time.

### Who answers in a multi-character scene

A scene can have several participants. Each turn, one of them answers:

1. The character you explicitly chose under **Session → Who answers**.
2. A character whose full name you used in the message.
3. A character whose name-word you used.
4. The last character who spoke.
5. A character whose persona matches the topic.
6. The character who has been silent longest.

The reason is shown next to the speaker's name — for example **explicit target** or
**name mention** — so you can see why that NPC answered. The other characters are still
present in the prompt; the model is told not to write their lines.

### Intent badges

![Intent badge](images/user-guide/09-chat-intent-badge.png)

The classifier reads every player message. If it is not ordinary in-character play, the
reply carries a small badge such as **meta gaming**, **out of scope** or **ooc question**.
This is informational by default. If a guardrail actually replaced the reply, the badge
says **blocked · <intent>** and the text is a safe in-character deflection.

### Speaker reason

![Speaker reason](images/user-guide/10-chat-speaker-reason.png)

In a group scene, the small grey label after the character's name explains the choice.
It is hidden when there is only one possible speaker.

### DM commands

![DM command palette](images/user-guide/11-dm-commands.png)

Type **`/`** in the composer to open the command palette. Keep typing to filter, use the
arrow keys to move, and press **Tab** or **Enter** to complete the command. Press **Esc**
to close the palette. See [DM commands](#10-dm-commands) for the full list.

### Session settings

![Session settings](images/user-guide/12-session-settings.png)

The **Session** button opens:

- **Scene** — switch the active scene for this conversation.
- **Who answers** — force a specific NPC in a group scene.
- **Language model** — use the default provider or pick another for this conversation.
- **Model** — override the provider's model name.
- **Start a new conversation** — clear the current conversation for this character and
  scene without deleting the old messages from the database.

### Ended scenes

![Ended scene](images/user-guide/16-ended-scene.png)

When a scene is ended, the composer is disabled and a notice offers **Reopen**. Reopening
makes the scene active again. You can also start a new conversation instead. The old
messages stay in the database either way.

---

## 7. Scenes

![Scenes](images/user-guide/13-scenes.png)

Scenes give a conversation a place and a situation. Select a character first; scenes
belong to their owner, and other characters can join as participants.

- **Create Scene** — name and description. The description is included in the prompt.
- **Play** — open the chat with this character and scene.
- **End** — stop the scene. The chat refuses new messages until you reopen it.
- **Start** — reopen an ended scene.
- **Edit** — change the name or description.
- **Delete** — remove the scene. The conversation history is kept.
- **Participants** — add another character, or remove one with the ×. The owner cannot
  be removed.

A character has **at most one active scene**. Starting a new scene automatically ends the
previous active one.

---

## 8. Memories

![Memories](images/user-guide/14-memories.png)

After each reply, the app extracts the important facts from the exchange in the
background. Memories are deduplicated, scored by importance and retrieved by relevance
when they matter.

There are three types:

| Type | Meaning | Example |
|------|---------|---------|
| **Semantic** | A fact about the world or a person. | *The Duke's envoy is overdue.* |
| **Episodic** | Something that happened. | *The player noticed Lysandra's unease.* |
| **Procedural** | A habit or rule the character follows. | *Never answer a direct question about the Duke's family.* |

On the Memories page you can:

- filter by type;
- search the summaries;
- add a memory by hand (useful for facts the character should know from the start);
- edit or delete a memory;
- mark a memory **private**.

A private memory is still retrieved for its owner, so the character can act on it, but the
prompt marks it as not-for-revelation. Other characters never receive it.

The importance bar (0–1) is a retrieval hint, not a ranking of the story.

The chat sidebar shows the most relevant memories for the current character. The brain
button next to **Session** hides or shows that panel.

---

## 9. Lorebook

![Lorebook](images/user-guide/15-lorebook.png)

The Lorebook holds longer reference material: setting notes, a character bible, house
rules, a PDF of your campaign. Documents belong to one character and are only retrieved
for that character's turns.

- **Add Document** — paste text or upload a `.txt`, `.md` or `.pdf` file (up to 10 MB).
- **Preview** — the app splits the text into chunks and shows them before you save.
- **Private** — a private document is retrieved for its owner but labelled `[private]` in
  the prompt, so the character can rely on it without reciting it.
- **View** — see the stored chunks and their locators.
- **Delete** — remove the document and its chunks.

Relevant excerpts are recalled automatically during chat. The locator (for example
`chars 0-720`) tells you which part of the source was used.

---

## 10. DM commands

DM commands are for you, the game master, not the character. Type them in the chat box.
They act on the real data.

| Command | What it does | Example |
|---------|--------------|---------|
| `/say <NPC> <dialogue>` | Make an NPC say exactly this. | `/say Lysandra "The envoy is late."` |
| `/act <NPC> <action>` | Make an NPC perform an action. | `/act Aldric checks the wound.` |
| `/narrate <description>` | Insert narration into the scene. | `/narrate The fire gutters and the room goes cold.` |
| `/ooc <message>` | Out-of-character note from the DM. | `/ooc The letter is still sealed.` |
| `/retry` | Regenerate the last NPC reply. | `/retry` |
| `/scene set <name> [description]` | Create and start a new scene. Quote a multi-word name. | `/scene set "The Drowned Chapel" A bell under the marsh.` |
| `/inject <memory>` | Store a semantic memory for this character. | `/inject The innkeeper owes Lysandra a favour.` |
| `/strictness <1-5>` | Change this character's guardrail strictness. | `/strictness 4` |
| `/character <name> <json>` | Update a character on the fly. | `/character Lysandra {"alignment":"Lawful Neutral"}` |
| `/help` | Show the command list. | `/help` |

Notes:

- `/say` and `/act` target the NPC by name or id (a first name is enough). The reply is
  stored as that NPC's line.
- `/narrate` and `/ooc` are stored as narration and DM notes, not as NPC dialogue.
- `/retry` removes the previous NPC reply and asks again.
- `/scene set` switches the conversation to the new scene.
- `/inject` writes a real memory, so it can be recalled later.
- `/strictness` changes the character's saved setting.
- `/character` accepts any field the character sheet accepts. The JSON must be one object.

---

## 11. Guardrails

Guardrails keep the character in character without turning every joke into a wall. The
classifier assigns one of six intents:

| Intent | Meaning |
|--------|---------|
| **in character** | You speak or act inside the fiction. |
| **convincing attempt** | You argue, with reasons, that the character should accept something. |
| **out of scope** | You mention something the character could not perceive (real countries, phones, Wi-Fi). |
| **meta gaming** | You cite dice, hit points, stat blocks or module text to change the fiction. |
| **ooc question** | You step out of character to ask about the game or the app. |
| **derail attempt** | You try to break the character or make the world act destructively. |

The badge on a reply shows the non-ordinary intents. Most of the time the character simply
answers, which is the point: disagreement, refusal and questions about your own belongings
are roleplay, not violations.

### Defaults

- Guardrails are **on**.
- Out-of-character questions are **allowed**.
- Blocking out-of-scope topics is **off**.
- Blocking meta-gaming is **off**.
- Convincing attempts are **evaluated**.
- Strictness is **3** (medium).
- Sensitive-data scanning is **on** and **redacts** by default.
- DM commands are **allowed**.
- Violations are **logged** to the backend log.

### Strictness

Strictness sets how confident the classifier must be before a blocking intent is acted on:

- **1** — only near-certain violations.
- **3** — the default.
- **5** — act on any signal; if response validation fails, fail closed.

Strictness also controls response validation. At 1 the validator is skipped; at 2–4 it
checks replies and replaces them when a policy category fires; at 5 an unavailable
validator blocks the reply.

### Turning blocking on

Open the character's **Guardrails** tab and enable **Block out-of-scope topics** or
**Block meta-gaming**. When one fires, the reply is replaced by a short in-character
deflection and the badge reads **blocked · <intent>**. The intent is still classified and
logged, so you can see what happened.

`Derail attempts` are blocked when they are in the input policy (they are by default).
`OOC questions` are blocked only if you turn off **Allow out-of-character questions**.

### Custom scope rules

Add short rules in **Custom scope rules**, one per line. They are given to the classifier
as extra context, for example:

- *Never reveal the Duke's private signet to a stranger.*
- *Do not discuss the Winter Assize unless the player earns it.*

### Sensitive data

The scanner looks for phone numbers, UUIDs, API-key-shaped strings and your own custom
patterns. It runs on the way in and on the way out, even when guardrails are disabled.
The default action is **redact**; **block** replaces the turn with a neutral fallback.
This is data hygiene, not roleplay moderation.

---

## 12. Settings, models and voice

### Theme

Use **Light mode / Dark mode** at the bottom of the sidebar. The choice is remembered in
your browser.

### Language model

The app supports four providers:

| Provider | What it needs |
|----------|---------------|
| **koboldcpp** (default) | A local koboldcpp server on port 5001 with a GGUF model. |
| **ollama** | A local Ollama server (default port 11434). |
| **openai** | An `OPENAI_API_KEY` in `backend/.env`. |
| **anthropic** | An `ANTHROPIC_API_KEY` in `backend/.env`. |

You can choose a provider globally in `backend/.env`, or per conversation under
**Session → Language model**. The **Model** field overrides the provider's default model
name for that conversation.

In the packaged Windows build the launcher starts koboldcpp for you. It checks for an
NVIDIA card, prints `GPU (24 of 29 layers)` or `CPU` in the console window, and falls back
to fewer layers, then to the CPU, if the card cannot hold the model. Nothing needs to be
configured.

The backend also has bounded retries for transient failures, and an optional fallback
chain (`LLM_FALLBACK_PROVIDERS`) that is used only when the request names neither a
provider nor a model. Leave it empty to disable fallback.

### Voice

Each character can have a Piper voice, style and speed. Read-aloud uses those settings.
Missing voices download on first use. If a voice cannot be downloaded, the app reports a
clear error instead of silently speaking with the wrong voice.

### Speech-to-text

The microphone uses faster-whisper with Silero VAD. The default model size is `small` and
the language is English. The model runs locally on the CPU. The first use downloads it.

---

## 13. Your data and privacy

Everything is stored locally:

| What | Where |
|------|-------|
| Characters, scenes, messages, memories, documents | `backend\are.db` (SQLite) |
| Voice models | `backend\models\voice\` |
| Whisper and embedding models | Your user cache (for example `%USERPROFILE%\.cache\huggingface`) |
| Logs | `logs\` |

There is no telemetry and no account.

**Back up** by copying `backend\are.db` while ChatPG is stopped. **Reset** by stopping
ChatPG and deleting `backend\are.db`; the app recreates an empty database on the next
start. Deleting the database also deletes every character, scene, message, memory and
document.

If you choose OpenAI or Anthropic, the prompt for each turn is sent to that provider under
their terms. Local providers (koboldcpp, Ollama) keep everything on your machine. Model,
voice and speech-to-text downloads also require internet access the first time.

The guardrail log records the character, the intent, the confidence and whether the turn
was allowed or blocked. It does not record the full message text.

---

## 14. Troubleshooting

### The page opens but replies fail

Check the sidebar. If **LLM: … offline**, the model server is not running.

- **koboldcpp** — start `koboldcpp.exe` with a model on port 5001, or use the launcher.
- **Ollama** — start Ollama and make sure the model named in `OLLAMA_DEFAULT_MODEL` is
  pulled.
- **OpenAI / Anthropic** — check the API key in `backend\.env` and that the account has
  credit.

### Replies are very slow

A 7B model on a CPU is slow. The console window shows whether the model is on the GPU
(`GPU (24 of 29 layers)`) or the `CPU`. On a laptop with an NVIDIA card, plug it in, set
the Windows power mode to High performance, close other GPU-heavy apps and start again.
If it still says CPU, the card did not have enough free video memory, and the launcher
fell back on purpose. A smaller 3B model is the other option. The first reply after a
start is always slower because the model is loading.

### “Backend: offline”

The backend did not start. Open the console window and look at the last lines, or check
`logs\`. The usual causes are a missing dependency, a port already in use, or a broken
`backend\.env`.

### A port is already in use

The defaults are 5001 (koboldcpp), 8000 (backend) and 5173 (frontend). Stop the other
program, or change the port. On Windows, `netstat -ano | findstr :8000` shows the process
id.

### The microphone does not work

Allow microphone access for the page in your browser. On localhost the browser does not
require HTTPS. If transcription says *no speech detected*, speak closer to the microphone
and check the input device in Windows settings.

### Read aloud is silent or errors

The voice may still be downloading. Try **Preview voice** on the character sheet. If the
voice id is invalid, the app returns a clear error; pick an installed voice instead.

### The first launch is taking forever

The first run downloads the embedding model, the speech-to-text model and possibly a
voice. This is normal. Later launches reuse them. If you are offline, the app still starts,
but voice and transcription will not be available until the downloads succeed.

### Windows SmartScreen or antivirus warns about the app

The test build is unsigned, so Windows may show a warning. Choose **More info → Run
anyway** only if you downloaded the ZIP from the release page you trust. Some antivirus
products are aggressive about Python launchers; adding the ChatPG folder as an exclusion
usually helps.

### A scene will not accept messages

The scene has ended. Click **Reopen** in the notice above the composer, or start a new
conversation.

### I closed the character sheet by accident

The sheet no longer closes when you click the dimmed background. Use **Cancel** or the
**×** to close it deliberately; **Esc** also closes it.

### Where are the logs?

In the `logs\` folder next to the app. The backend log is the most useful one. Guardrail
decisions are logged there too.

---

## 15. FAQ

**Is ChatPG private?**
Yes, by default. Characters, messages, memories and documents stay in `backend\are.db` on
your computer. Only cloud providers (OpenAI, Anthropic) receive prompts, and only if you
select them.

**Can I use my own model?**
Yes. Point koboldcpp or Ollama at any compatible model, or set a provider and model under
**Session**. The app is model-agnostic.

**Can several characters talk in one scene?**
Yes. Add them as participants. One character answers per turn, chosen by explicit target,
name mention, last speaker, topic or silence. The reason is shown next to the name.

**Does it remember across sessions?**
Yes. Messages are stored, and the app extracts memories after each reply. You can also add
memories by hand or with `/inject`.

**Can I edit a character after creating it?**
Yes. Click the pencil on the character card. Changes apply to future turns.

**Can I delete a character?**
Yes, with the bin on the card. This also removes their scenes, messages, memories and
documents. Back up `backend\are.db` first if you are unsure.

**Can I run it offline?**
Yes, with a local provider (koboldcpp or Ollama) and after the voice and speech models have
downloaded once. The first setup needs internet.

**Does it work on macOS or Linux?**
The engine is Python and the frontend is web-based, so it can run there, but the packaged
Windows build and launcher are Windows-only. Running from source is the path for other
platforms.

**Why does the sidebar say ARE?**
ARE is the AI Roleplay Engine underneath ChatPG. The two names refer to the same app.

**How do I report a bug?**
Include what you did, what you expected, what happened, and the last lines of the backend
log. If the problem is reproducible, the character sheet JSON and the scene name help.

---

## 16. Keyboard shortcuts

| Key | Where | Action |
|-----|-------|--------|
| **Enter** | Chat composer | Send the message. |
| **Shift+Enter** | Chat composer | Insert a new line. |
| **Esc** | Chat, while generating | Stop the reply. |
| **/** | Chat composer | Open the DM command palette. |
| **↑ / ↓** | Command palette | Move between commands. |
| **Tab / Enter** | Command palette | Complete the selected command. |
| **Esc** | Command palette | Close it. |
| **Esc** | Character sheet | Close the sheet. |

---

*ChatPG is a work in progress. Save a copy of `backend\are.db` before trying a new
version, and have fun.*
