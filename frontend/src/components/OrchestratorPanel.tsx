import { useRef, useEffect } from 'react'
import { useSessionStore } from '../store/session'
import { OutputLine } from './OutputLine'

export function OrchestratorPanel() {
  const [state] = useSessionStore()
  const { orchestrator_lines } = state
  const scrollRef = useRef<HTMLDivElement>(null)
  const isUserScrolledRef = useRef(false)

  // Auto-scroll to bottom unless user has scrolled up
  useEffect(() => {
    const el = scrollRef.current
    if (!el || isUserScrolledRef.current) return
    el.scrollTop = el.scrollHeight
  }, [orchestrator_lines])

  function handleScroll() {
    const el = scrollRef.current
    if (!el) return
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 8
    isUserScrolledRef.current = !atBottom
  }

  return (
    <section
      style={{
        height: '340px',
        flexShrink: 0,
        borderBottom: '1px solid var(--border)',
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      {/* Title bar */}
      <div
        style={{
          padding: '6px 16px 4px',
          fontSize: 'var(--fs-xs)',
          fontVariant: 'small-caps',
          letterSpacing: '0.12em',
          color: 'var(--muted)',
          borderBottom: '1px solid var(--border)',
          flexShrink: 0,
        }}
      >
        ORCHESTRATOR
      </div>

      {/* Output area */}
      <div
        ref={scrollRef}
        onScroll={handleScroll}
        style={{
          flex: 1,
          overflowY: 'auto',
          padding: '8px 16px',
        }}
      >
        {orchestrator_lines.length === 0 ? (
          <div style={{ color: 'var(--dim)', fontStyle: 'italic' }}>
            Waiting for orchestrator...
          </div>
        ) : (
          orchestrator_lines.map((line, i) => (
            <OutputLine key={i} line={line} />
          ))
        )}
      </div>
    </section>
  )
}
