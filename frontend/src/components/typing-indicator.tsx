export function TypingIndicator({ name }: { name?: string }) {
  return (
    <div className="flex items-end gap-3">
      <div
        className="size-8 rounded-full flex items-center justify-center text-white text-xs font-bold shrink-0 ring-2 ring-background bg-primary/50"
      >
        {name?.[0]?.toUpperCase() ?? "?"}
      </div>
      <div className="bg-muted rounded-2xl rounded-bl-md px-4 py-3">
        <div className="flex items-center gap-1">
          <span className="typing-dot size-2 rounded-full bg-muted-foreground/40 inline-block" />
          <span className="typing-dot size-2 rounded-full bg-muted-foreground/40 inline-block" />
          <span className="typing-dot size-2 rounded-full bg-muted-foreground/40 inline-block" />
        </div>
      </div>
    </div>
  )
}
