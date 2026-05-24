import { useSessionStore } from '../store/session'
import { formatTokens, formatElapsed } from '../lib/formatters'

export function Header() {
  const [state] = useSessionStore()
  const { ws_status, total_tokens, session_elapsed, project_name } = state

  const wsColor =
    ws_status === 'connected'
      ? 'var(--green)'
      : ws_status === 'reconnecting'
      ? 'var(--amber)'
      : 'var(--red)'

  const wsLabel =
    ws_status === 'connected'
      ? 'connected'
      : ws_status === 'reconnecting'
      ? 'reconnecting...'
      : 'disconnected'

  const wsAnimation =
    ws_status === 'reconnecting' ? 'pulse 1s ease-in-out infinite' : 'none'

  return (
    <header
      style={{
        height: '40px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: '0 16px',
        borderBottom: '1px solid var(--border)',
        background: 'var(--surface)',
        flexShrink: 0,
        gap: '24px',
      }}
    >
      {/* Brand */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: '8px',
          fontWeight: 500,
          letterSpacing: '0.05em',
        }}
      >
        <span style={{ color: 'var(--green)', fontSize: '10px' }}>●</span>
        <span style={{ color: 'var(--text)', fontSize: '16px', fontWeight: 700 }}>SDD DASHBOARD</span>
      </div>

      {/* Project name */}
      {project_name && (
        <span style={{ color: 'var(--muted)', letterSpacing: '0.05em' }}>{project_name}</span>
      )}

      {/* Stats */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: '24px',
          color: 'var(--muted)',
          fontSize: '11px',
        }}
      >
        <span>
          <span style={{ color: 'var(--dim)' }}>tokens </span>
          <span style={{ color: 'var(--text)' }}>{formatTokens(total_tokens)}</span>
        </span>

        <span>
          <span style={{ color: 'var(--dim)' }}>elapsed </span>
          <span style={{ color: 'var(--text)' }}>{formatElapsed(session_elapsed)}</span>
        </span>

        {/* WS indicator */}
        <span style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
          <span
            style={{
              color: wsColor,
              fontSize: '10px',
              animation: wsAnimation,
              display: 'inline-block',
            }}
          >
            ●
          </span>
          <span style={{ color: wsColor }}>{wsLabel}</span>
        </span>
      </div>
    </header>
  )
}
