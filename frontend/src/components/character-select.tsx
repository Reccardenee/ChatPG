import { useCharacters } from "@/lib/api/characters"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"

interface Props {
  value: string
  onChange: (id: string) => void
  placeholder?: string
  className?: string
  /** Character ids to leave out of the list. */
  exclude?: string[]
  disabled?: boolean
}

export function CharacterSelect({
  value,
  onChange,
  placeholder = "Select character",
  className = "w-64",
  exclude = [],
  disabled,
}: Props) {
  const { data: chars } = useCharacters()
  const options = (chars ?? []).filter((c) => !exclude.includes(c.id))
  // `items` lets the trigger render the name instead of the raw id.
  const items = options.map((c) => ({ value: c.id, label: c.name }))

  return (
    <Select
      value={value || null}
      onValueChange={(v) => onChange((v as string | null) ?? "")}
      items={items}
      disabled={disabled}
    >
      <SelectTrigger className={className} aria-label={placeholder}>
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        {options.map((c) => (
          <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
