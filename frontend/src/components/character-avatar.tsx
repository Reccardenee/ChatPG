import { cn } from "@/lib/utils"

function nameHue(name: string): number {
  return name.split("").reduce((a, c) => a + c.charCodeAt(0), 0) % 360
}

export function CharacterAvatar({ name, className }: { name: string; className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "size-10 rounded-full flex items-center justify-center text-white text-sm font-bold shrink-0",
        className
      )}
      style={{ backgroundColor: `hsl(${nameHue(name || "?")}, 60%, 50%)` }}
    >
      {name[0]?.toUpperCase() ?? "?"}
    </div>
  )
}
