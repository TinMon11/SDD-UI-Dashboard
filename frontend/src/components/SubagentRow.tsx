import { useSessionStore } from '../store/session'
import { SubagentColumn } from './SubagentColumn'

export function SubagentRow() {
  const [state] = useSessionStore()

  // Exclude orchestrator agents; one column per agent_type — latest run wins, ordered by latest start
  const allSubagents = Object.values(state.agents)
    .filter(a => !a.agent_type.toLowerCase().includes('orchestrator'))

  // Keep only the most recent agent per type, then sort by that agent's started_at
  const latestByType = new Map<string, (typeof allSubagents)[number]>()
  for (const agent of allSubagents) {
    const existing = latestByType.get(agent.agent_type)
    if (!existing || (agent.started_at ?? 0) > (existing.started_at ?? 0)) {
      latestByType.set(agent.agent_type, agent)
    }
  }
  const subagents = Array.from(latestByType.values())
    .sort((a, b) => (a.started_at ?? 0) - (b.started_at ?? 0))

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
