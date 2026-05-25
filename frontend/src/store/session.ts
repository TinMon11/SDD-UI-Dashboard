import React, { createContext, useContext, useReducer } from 'react'

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export type AgentStatus = 'running' | 'completed' | 'orphaned'
export type WsStatus = 'connecting' | 'connected' | 'reconnecting' | 'disconnected'

export interface AgentEntry {
  agent_id: string
  agent_type: string
  status: AgentStatus
  started_at: number | null
  stopped_at: number | null
  tokens: number
  elapsed_seconds: number
  output: string[]
  expanded: boolean
  current_tool: string
}

export interface SessionState {
  agents: Record<string, AgentEntry>
  total_tokens: number
  session_elapsed: number
  ws_status: WsStatus
  orchestrator_lines: string[]
  project_name: string
  session_id: string
}

// ---------------------------------------------------------------------------
// Actions
// ---------------------------------------------------------------------------

export type Action =
  | {
      type: 'SNAPSHOT'
      agents: Record<string, { agent_id: string; agent_type: string; status: 'running' | 'completed' | 'orphaned'; transcript_path: string | null; started_at: number | null; stopped_at: number | null }>
      total_tokens: number
      started_at: number | null
      project_name?: string
      session_id?: string
    }
  | { type: 'AGENT_START'; agent_id: string; agent_type: string; timestamp: string }
  | { type: 'AGENT_OUTPUT'; agent_id: string; content: string; tokens: number; elapsed_seconds: number }
  | { type: 'AGENT_STOP'; agent_id: string; tokens: number; elapsed_seconds: number }
  | { type: 'SESSION_UPDATE'; total_tokens: number; elapsed_seconds: number }
  | { type: 'WS_STATUS'; status: WsStatus }
  | { type: 'TOGGLE_EXPAND'; agent_id: string }
  | { type: 'AGENT_TOOL'; agent_id: string; tool: string }
  | { type: 'SESSION_RESET'; project_name: string; session_id?: string }
  | { type: 'AGENT_ORPHAN'; agent_id: string }
  | { type: 'ORPHAN_RUNNING' }

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const MAX_OUTPUT_LINES = 500

function isOrchestratorType(agent_type: string): boolean {
  return agent_type.toLowerCase().includes('orchestrator')
}

function addOrchestratorLines(current: string[], newLines: string[]): string[] {
  const filtered = newLines.filter(l => l.startsWith('→ ') || l.startsWith('▸ '))
  const combined = [...current, ...filtered]
  if (combined.length > MAX_OUTPUT_LINES) {
    return combined.slice(combined.length - MAX_OUTPUT_LINES)
  }
  return combined
}

function addOutputLines(current: string[], content: string): string[] {
  const lines = content.split('\n').filter(l => l.trim().length > 0)
  const combined = [...current, ...lines]
  if (combined.length > MAX_OUTPUT_LINES) {
    return combined.slice(combined.length - MAX_OUTPUT_LINES)
  }
  return combined
}

// ---------------------------------------------------------------------------
// Initial state
// ---------------------------------------------------------------------------

const initialState: SessionState = {
  agents: {},
  total_tokens: 0,
  session_elapsed: 0,
  ws_status: 'connecting',
  orchestrator_lines: [],
  project_name: '',
  session_id: '',
}

// ---------------------------------------------------------------------------
// Reducer
// ---------------------------------------------------------------------------

function reducer(state: SessionState, action: Action): SessionState {
  switch (action.type) {
    case 'SNAPSHOT': {
      const agents: Record<string, AgentEntry> = {}
      for (const [id, raw] of Object.entries(action.agents)) {
        agents[id] = {
          agent_id: raw.agent_id,
          agent_type: raw.agent_type,
          status: raw.status,
          started_at: raw.started_at,
          stopped_at: raw.stopped_at,
          tokens: 0,
          elapsed_seconds: 0,
          output: [],
          expanded: false,
          current_tool: '',
        }
      }
      const sessionElapsed = action.started_at
        ? Math.floor((Date.now() / 1000) - action.started_at)
        : 0
      return {
        ...state,
        agents,
        total_tokens: action.total_tokens,
        session_elapsed: sessionElapsed,
        project_name: action.project_name ?? state.project_name,
        session_id: action.session_id ?? state.session_id,
      }
    }

    case 'AGENT_START': {
      const newAgent: AgentEntry = {
        agent_id: action.agent_id,
        agent_type: action.agent_type,
        status: 'running',
        started_at: Math.floor(new Date(action.timestamp).getTime() / 1000),
        stopped_at: null,
        tokens: 0,
        elapsed_seconds: 0,
        output: [],
        expanded: false,
        current_tool: '',
      }
      return {
        ...state,
        agents: { ...state.agents, [action.agent_id]: newAgent },
      }
    }

    case 'AGENT_OUTPUT': {
      const agent = state.agents[action.agent_id]
      const newLines = action.content.split('\n').filter(l => l.trim().length > 0)

      // Update orchestrator_lines if this is the orchestrator
      const isOrch = agent ? isOrchestratorType(agent.agent_type) : false

      if (!agent) {
        // Unknown agent — treat as orchestrator output if no agent_id matches
        return {
          ...state,
          orchestrator_lines: isOrch
            ? addOrchestratorLines(state.orchestrator_lines, newLines)
            : state.orchestrator_lines,
        }
      }

      const updatedAgent: AgentEntry = {
        ...agent,
        tokens: action.tokens,
        elapsed_seconds: action.elapsed_seconds,
        output: addOutputLines(agent.output, action.content),
      }

      return {
        ...state,
        agents: { ...state.agents, [action.agent_id]: updatedAgent },
        orchestrator_lines: isOrch
          ? addOrchestratorLines(state.orchestrator_lines, newLines)
          : state.orchestrator_lines,
      }
    }

    case 'AGENT_STOP': {
      const agent = state.agents[action.agent_id]
      if (!agent) return state
      const updatedAgent: AgentEntry = {
        ...agent,
        status: 'completed',
        stopped_at: Math.floor(Date.now() / 1000),
        tokens: action.tokens,
        elapsed_seconds: action.elapsed_seconds,
        current_tool: '',
        expanded: true,
      }
      return {
        ...state,
        agents: { ...state.agents, [action.agent_id]: updatedAgent },
      }
    }

    case 'SESSION_UPDATE': {
      return {
        ...state,
        total_tokens: action.total_tokens,
        session_elapsed: action.elapsed_seconds,
      }
    }

    case 'WS_STATUS': {
      return { ...state, ws_status: action.status }
    }

    case 'TOGGLE_EXPAND': {
      const agent = state.agents[action.agent_id]
      if (!agent) return state
      return {
        ...state,
        agents: {
          ...state.agents,
          [action.agent_id]: { ...agent, expanded: !agent.expanded },
        },
      }
    }

    case 'AGENT_TOOL': {
      const agent = state.agents[action.agent_id]
      if (!agent) return state
      return {
        ...state,
        agents: {
          ...state.agents,
          [action.agent_id]: { ...agent, current_tool: action.tool },
        },
      }
    }

    case 'SESSION_RESET': {
      return {
        ...initialState,
        ws_status: state.ws_status,
        project_name: action.project_name,
        session_id: action.session_id ?? '',
      }
    }

    case 'AGENT_ORPHAN': {
      const agent = state.agents[action.agent_id]
      if (!agent) return state
      return {
        ...state,
        agents: {
          ...state.agents,
          [action.agent_id]: { ...agent, status: 'orphaned', current_tool: '' },
        },
      }
    }

    case 'ORPHAN_RUNNING': {
      const updated: Record<string, AgentEntry> = {}
      for (const [id, agent] of Object.entries(state.agents)) {
        updated[id] = agent.status === 'running'
          ? { ...agent, status: 'orphaned', current_tool: '' }
          : agent
      }
      return { ...state, agents: updated }
    }

    default:
      return state
  }
}

// ---------------------------------------------------------------------------
// Context
// ---------------------------------------------------------------------------

type SessionContextValue = [SessionState, React.Dispatch<Action>]

const SessionContext = createContext<SessionContextValue | null>(null)

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const value = useReducer(reducer, initialState)
  return React.createElement(SessionContext.Provider, { value }, children)
}

export function useSessionStore(): SessionContextValue {
  const ctx = useContext(SessionContext)
  if (!ctx) throw new Error('useSessionStore must be used inside SessionProvider')
  return ctx
}
