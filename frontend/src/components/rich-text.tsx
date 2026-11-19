import { Fragment, type ReactNode } from "react"

// **emphasis** first, then *action*; an action never spans lines.
const TOKEN_RE = /(\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g

/**
 * Renders roleplay text: `*actions*` in italics and `**emphasis**` in bold.
 * Builds React nodes (no HTML injection); line breaks are kept by the
 * parent's `whitespace-pre-wrap`.
 */
export function RichText({ text }: { text: string }) {
  const parts: ReactNode[] = []
  let last = 0
  for (const match of text.matchAll(TOKEN_RE)) {
    const index = match.index ?? 0
    if (index > last) parts.push(text.slice(last, index))
    const token = match[0]
    parts.push(
      token.startsWith("**") ? (
        <strong key={index} className="font-semibold">{token.slice(2, -2)}</strong>
      ) : (
        <em key={index} className="text-muted-foreground">{token.slice(1, -1)}</em>
      )
    )
    last = index + token.length
  }
  if (last < text.length) parts.push(text.slice(last))
  return <>{parts.map((p, i) => (typeof p === "string" ? <Fragment key={`t${i}`}>{p}</Fragment> : p))}</>
}
