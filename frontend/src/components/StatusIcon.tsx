import type { AgentStatus } from '../store/session'

interface StatusIconProps {
  status: AgentStatus
}

export function StatusIcon({ status }: StatusIconProps) {
  switch (status) {
    case 'running':
      return (
        <span
          style={{
            color: 'var(--text)',
            animation: 'pulse 1.2s ease-in-out infinite',
            display: 'inline-block',
          }}
        >
          ●
        </span>
      )
    case 'completed':
      return <span style={{ color: 'var(--green)' }}>✓</span>
    case 'orphaned':
      return <span style={{ color: 'var(--muted)' }}>○</span>
  }
}
