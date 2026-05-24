import { useSessionStore } from '../store/session'
import { SubagentColumn } from './SubagentColumn'

export function SubagentRow() {
  const [state] = useSessionStore()

  // Exclude orchestrator agents; running agents first
  const subagents = Object.values(state.agents)
    .filter(a => !a.agent_type.toLowerCase().includes('orchestrator'))
    .sort((a, b) => {
      if (a.status === 'running' && b.status !== 'running') return -1
      if (b.status === 'running' && a.status !== 'running') return 1
      return (a.started_at ?? 0) - (b.started_at ?? 0)
    })

  return (
    <div
      style={{
        flex: 1,
        overflowX: 'auto',
        overflowY: 'hidden',
        display: 'flex',
        alignItems: 'stretch',
        padding: '12px 16px',
        gap: '8px',
        minHeight: 0,
      }}
    >
      {subagents.length === 0 ? (
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            flex: 1,
            color: 'var(--dim)',
            fontStyle: 'italic',
          }}
        >
          No subagents yet
        </div>
      ) : (
        subagents.map(agent => (
          <SubagentColumn key={agent.agent_id} agent={agent} />
        ))
      )}
    </div>
  )
}
