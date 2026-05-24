import { useSessionStore } from '../store/session'

export function Header() {
  const [state] = useSessionStore()
  const { ws_status, project_name, session_id } = state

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
        <span style={{ color: 'var(--green)', fontSize: 'var(--fs-xs)' }}>●</span>
        <span style={{ color: 'var(--text)', fontSize: 'var(--fs-lg)', fontWeight: 700 }}>SDD DASHBOARD</span>
      </div>

      {/* Project name */}
      {project_name && (
        <span style={{ color: 'var(--muted)', letterSpacing: '0.05em' }}>{project_name}</span>
      )}

      {/* Session ID badge */}
      {session_id.length > 0 && (
        <span style={{ display: 'flex', alignItems: 'center', gap: '4px', fontSize: 'var(--fs-sm)' }}>
          <span style={{ color: 'var(--dim)' }}>session </span>
          <span style={{ color: 'var(--text)' }}>{session_id.slice(0, 8)}</span>
        </span>
      )}

      {/* Stats */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: '24px',
          color: 'var(--muted)',
          fontSize: 'var(--fs-sm)',
        }}
      >
        {/* WS indicator */}
        <span style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
          <span
            style={{
              color: wsColor,
              fontSize: 'var(--fs-xs)',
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
