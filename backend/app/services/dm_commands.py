from typing import Optional
from pydantic import BaseModel


class CommandResult(BaseModel):
    type: str  # "npc_say", "npc_act", "narrate", "ooc", "retry", "scene", "inject", "strictness", "character", "help", "error"
    content: str
    target_npc: Optional[str] = None
    metadata: Optional[dict] = None


class DMCommandParser:

    def parse(self, message: str) -> Optional[CommandResult]:
        if not message.startswith("/"):
            return None

        parts = message.strip().split(maxsplit=1)
        command = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""

        handlers = {
            "/act": self._cmd_act,
            "/say": self._cmd_say,
            "/narrate": self._cmd_narrate,
            "/ooc": self._cmd_ooc,
            "/retry": self._cmd_retry,
            "/scene": self._cmd_scene,
            "/inject": self._cmd_inject,
            "/strictness": self._cmd_strictness,
            "/character": self._cmd_character,
            "/help": self._cmd_help,
        }

        handler = handlers.get(command)
        if not handler:
            return CommandResult(type="error", content=f"Unknown command: {command}. Try /help")

        return handler(args)

    def _cmd_act(self, args: str) -> CommandResult:
        # Format: /act <NPC name> <action description>
        parts = args.strip().split(maxsplit=1)
        if len(parts) < 2:
            return CommandResult(type="error", content="Usage: /act <NPC> <action description>")
        return CommandResult(
            type="npc_act",
            content=parts[1],
            target_npc=parts[0],
            metadata={"action_type": "force_act"},
        )

    def _cmd_say(self, args: str) -> CommandResult:
        # Format: /say <NPC name> <dialogue>
        parts = args.strip().split(maxsplit=1)
        if len(parts) < 2:
            return CommandResult(type="error", content="Usage: /say <NPC> <dialogue text>")
        return CommandResult(
            type="npc_say",
            content=parts[1],
            target_npc=parts[0],
            metadata={"action_type": "force_say"},
        )

    def _cmd_narrate(self, args: str) -> CommandResult:
        if not args.strip():
            return CommandResult(type="error", content="Usage: /narrate <description>")
        return CommandResult(
            type="narrate",
            content=args.strip(),
        )

    def _cmd_ooc(self, args: str) -> CommandResult:
        if not args.strip():
            return CommandResult(type="error", content="Usage: /ooc <message>")
        return CommandResult(
            type="ooc",
            content=args.strip(),
        )

    def _cmd_retry(self, args: str) -> CommandResult:
        return CommandResult(
            type="retry",
            content="",
        )

    def _cmd_scene(self, args: str) -> CommandResult:
        parts = args.strip().split(maxsplit=1)
        if not parts:
            return CommandResult(type="error", content="Usage: /scene set <name> [description]")
        subcommand = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        if subcommand == "set":
            rest = rest.strip()
            # A quoted name may contain spaces: /scene set "Dark Forest" A spooky place
            if rest.startswith('"') and '"' in rest[1:]:
                end = rest.index('"', 1)
                scene_name, scene_desc = rest[1:end], rest[end + 1:]
            else:
                scene_parts = rest.split(maxsplit=1)
                scene_name = scene_parts[0] if scene_parts else ""
                scene_desc = scene_parts[1] if len(scene_parts) > 1 else ""
            scene_desc = scene_desc.strip().strip('"').strip()
            if not scene_name.strip():
                return CommandResult(type="error", content="Usage: /scene set <name> [description]")
            return CommandResult(
                type="scene",
                content=scene_name,
                metadata={"description": scene_desc, "action": "set"},
            )
        return CommandResult(type="error", content="Usage: /scene set <name> [description]")

    def _cmd_inject(self, args: str) -> CommandResult:
        if not args.strip():
            return CommandResult(type="error", content="Usage: /inject <memory text>")
        return CommandResult(
            type="inject",
            content=args.strip(),
            metadata={"memory_type": "semantic"},
        )

    def _cmd_strictness(self, args: str) -> CommandResult:
        try:
            level = int(args.strip())
            if level < 1 or level > 5:
                return CommandResult(type="error", content="Strictness must be 1-5")
            return CommandResult(
                type="strictness",
                content=str(level),
                metadata={"level": level},
            )
        except ValueError:
            return CommandResult(type="error", content="Usage: /strictness <1-5>")

    def _cmd_character(self, args: str) -> CommandResult:
        parts = args.strip().split(maxsplit=1)
        if len(parts) < 2:
            return CommandResult(type="error", content="Usage: /character <id|name> <json_update>")
        return CommandResult(
            type="character",
            content=parts[1],
            target_npc=parts[0],
            metadata={"action": "update"},
        )

    def _cmd_help(self, args: str) -> CommandResult:
        help_text = """Available DM commands:
/act <NPC> <action> — Force an NPC to perform an action
/say <NPC> <dialogue> — Force an NPC to speak specific text
/narrate <description> — Insert narration
/ooc <message> — Out-of-character message from the DM
/retry — Regenerate last NPC response
/scene set <name|"long name"> [desc] — Create and activate a scene
/inject <memory> — Store a memory for the current character
/strictness <1-5> — Change the character's guardrail strictness
/character <id|name> <json> — Update a character on the fly
/help — Show this help"""
        return CommandResult(
            type="help",
            content=help_text,
        )


dm_parser = DMCommandParser()
