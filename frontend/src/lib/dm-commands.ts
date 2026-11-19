// Mirrors backend/app/services/dm_commands.py (shown in the chat command palette).
export interface DmCommand {
  command: string
  args: string
  description: string
}

export const DM_COMMANDS: DmCommand[] = [
  { command: "/say", args: "<NPC> <dialogue>", description: "Make an NPC say exactly this" },
  { command: "/act", args: "<NPC> <action>", description: "Make an NPC perform an action" },
  { command: "/narrate", args: "<description>", description: "Add narration to the scene" },
  { command: "/ooc", args: "<message>", description: "Out-of-character note from the DM" },
  { command: "/retry", args: "", description: "Regenerate the last reply" },
  { command: "/scene set", args: "<name> [description]", description: "Create and start a new scene" },
  { command: "/inject", args: "<memory>", description: "Store a memory for this character" },
  { command: "/strictness", args: "<1-5>", description: "Change the guardrail strictness" },
  { command: "/character", args: "<name> <json>", description: "Update a character on the fly" },
  { command: "/help", args: "", description: "List all commands" },
]

/** Commands matching what has been typed so far (only while typing the command word). */
export function matchCommands(input: string): DmCommand[] {
  if (!input.startsWith("/") || /\s\S/.test(input) || input.endsWith("  ")) return []
  const typed = input.trim().toLowerCase()
  return DM_COMMANDS.filter((c) => c.command.startsWith(typed) && c.command !== typed)
}
