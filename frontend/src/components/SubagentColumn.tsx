import { useRef, useEffect, useState } from 'react'
import type { AgentEntry } from '../store/session'
import { useSessionStore } from '../store/session'
import { StatusIcon } from './StatusIcon'
import { OutputLine } from './OutputLine'
import { formatTokens, formatElapsed } from '../lib/formatters'

interface SubagentColumnProps {
  agent: AgentEntry
}

export function SubagentColumn({ agent }: SubagentColumnProps) {
  const [, dispatch] = useSessionStore()
  const scrollRef = useRef<HTMLDivElement>(null)
  const isUserScrolledRef = useRef(false)

  // Live elapsed timer for running agents
  const [liveElapsed, setLiveElapsed] = useState(agent.elapsed_seconds)

  useEffect(() => {
    if (agent.status !== 'running') {
      setLiveElapsed(agent.elapsed_seconds)
      return
    }
    // Tick every second
    const id = setInterval(() => {
      setLiveElapsed(prev => prev + 1)
    }, 1000)
    return () => clearInterval(id)
  }, [agent.status, agent.elapsed_seconds])

  // Sync elapsed when agent updates (keeps it from drifting)
  useEffect(() => {
    if (agent.status === 'running') {
      setLiveElapsed(agent.elapsed_seconds)
    }
  }, [agent.elapsed_seconds, agent.status])

  // Auto-scroll to bottom on new output
  useEffect(() => {
    const el = scrollRef.current
    if (!el || isUserScrolledRef.current) return
    el.scrollTop = el.scrollHeight
  }, [agent.output])

  function handleScroll() {
    const el = scrollRef.current
    if (!el) return
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 8
    isUserScrolledRef.current = !atBottom
  }

  function handleToggle() {
    dispatch({ type: 'TOGGLE_EXPAND', agent_id: agent.agent_id })
  }

  const isRunning = agent.status === 'running'
  const isCompleted = agent.status === 'completed'
  const isExpanded = isRunning || agent.expanded
  const elapsedDisplay = isRunning ? liveElapsed : agent.elapsed_seconds

  const borderColor = isRunning ? 'var(--border-active)' : 'var(--border)'
  const cardBg = isRunning ? 'rgba(255,255,255,0.03)' : 'var(--surface)'

  // Compact card shown when not expanded — always visible as the base state
  const compactCard = (
    <div
      onClick={handleToggle}
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: '8px',
        padding: '8px 12px',
        cursor: 'pointer',
        borderBottom: isExpanded ? '1px solid var(--border)' : undefined,
        flexShrink: 0,
      }}
      title={isExpanded ? 'Click to collapse' : 'Click to expand'}
    >
      <StatusIcon status={agent.status} />
      <span
        style={{
          flex: 1,
          color: isCompleted ? 'var(--muted)' : 'var(--text)',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          whiteSpace: 'nowrap',
          fontWeight: isRunning ? 500 : 400,
        }}
      >
        {agent.agent_type}
      </span>
      <span style={{ color: 'var(--dim)', fontSize: '11px', whiteSpace: 'nowrap' }}>
        {formatTokens(agent.tokens)}
      </span>
      <span style={{ color: 'var(--dim)', fontSize: '11px', whiteSpace: 'nowrap' }}>
        {formatElapsed(elapsedDisplay)}
      </span>
    </div>
  )

  return (
    <div
      style={{
        width: '320px',
        flexShrink: 0,
        border: `1px solid ${borderColor}`,
        borderRadius: '4px',
        background: cardBg,
        display: 'flex',
        flexDirection: 'column',
        overflow: 'hidden',
        animation: 'slideIn 0.25s ease-out',
        transition: 'border-color 0.2s, background 0.2s',
        alignSelf: isExpanded ? 'stretch' : 'flex-start',
      }}
    >
      {compactCard}

      {agent.current_tool && (
        <div style={{
          padding: '4px 12px',
          color: 'var(--muted)',
          fontSize: '11px',
          borderBottom: isExpanded ? '1px solid var(--border)' : undefined,
          whiteSpace: 'nowrap',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
        }}>
          {agent.current_tool}
        </div>
      )}

      {isExpanded && (
        <>
          {/* Stats row */}
          <div
            style={{
              display: 'flex',
              gap: '12px',
              padding: '4px 12px',
              borderBottom: '1px solid var(--border)',
              fontSize: '11px',
              flexShrink: 0,
            }}
          >
            <span>
              <span style={{ color: 'var(--dim)' }}>tokens </span>
              <span style={{ color: 'var(--text)' }}>{formatTokens(agent.tokens)}</span>
            </span>
            <span>
              <span style={{ color: 'var(--dim)' }}>time </span>
              <span style={{ color: 'var(--text)' }}>{formatElapsed(elapsedDisplay)}</span>
            </span>
          </div>

          {/* Output scroll area */}
          <div
            ref={scrollRef}
            onScroll={handleScroll}
            style={{
              flex: 1,
              overflowY: 'auto',
              padding: '8px 12px',
              minHeight: 0,
            }}
          >
            {agent.output.length === 0 ? (
              <div style={{ color: 'var(--dim)', fontStyle: 'italic' }}>
                {isRunning ? 'Waiting for output...' : 'No output captured.'}
              </div>
            ) : (
              agent.output.map((line, i) => <OutputLine key={i} line={line} />)
            )}
          </div>
        </>
      )}
    </div>
  )
}
