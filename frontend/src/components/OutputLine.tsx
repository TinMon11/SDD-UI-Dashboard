interface OutputLineProps {
  line: string
}

export function OutputLine({ line }: OutputLineProps) {
  const trimmed = line.trim()
  if (!trimmed) return null

  const isError = trimmed.startsWith('Error') || trimmed.startsWith('✗')
  const isPrompt = line.startsWith('▸ ')
  const isDispatch = line.startsWith('→ ')
  const isToolCall = line.startsWith('  ') && !isError && !isPrompt

  const color = isError
    ? 'var(--red)'
    : isDispatch
    ? 'var(--green)'
    : isPrompt
    ? 'var(--amber)'
    : isToolCall
    ? 'var(--muted)'
    : 'var(--text)'

  const display = isPrompt && trimmed.length > 500
    ? trimmed.slice(0, 500) + '...'
    : trimmed

  return (
    <div
      style={{
        color,
        whiteSpace: 'pre-wrap',
        wordBreak: 'break-word',
        lineHeight: '1.6',
        padding: '0 2px',
      }}
    >
      {display}
    </div>
  )
}
