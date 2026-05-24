import { useEffect, useRef, type Dispatch } from 'react'
import { useSessionStore, type Action } from '../store/session'

// ---------------------------------------------------------------------------
// WS message shapes from backend
// ---------------------------------------------------------------------------

interface SnapshotMsg {
  type: 'session_snapshot'
  agents: Record<string, {
    agent_id: string
    agent_type: string
    status: 'running' | 'completed' | 'orphaned'
    transcript_path: string | null
    started_at: number | null
    stopped_at: number | null
  }>
  total_tokens: number
  started_at: number | null
  project_name?: string
}

interface AgentStartMsg {
  type: 'agent_start'
  agent_id: string
  agent_type: string
  timestamp: string
}

interface AgentOutputMsg {
  type: 'agent_output'
  agent_id: string
  content: string
  tokens: number
  elapsed_seconds: number
}

interface AgentStopMsg {
  type: 'agent_stop'
  agent_id: string
  tokens: number
  elapsed_seconds: number
}

interface SessionUpdateMsg {
  type: 'session_update'
  total_tokens: number
  elapsed_seconds: number
}

interface AgentToolMsg {
  type: 'agent_tool'
  agent_id: string
  tool: string
}

interface SessionResetMsg {
  type: 'session_reset'
  project_name: string
}

type WsMessage = SnapshotMsg | AgentStartMsg | AgentOutputMsg | AgentStopMsg | SessionUpdateMsg | AgentToolMsg | SessionResetMsg

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

const MAX_RETRIES = 5
const BASE_DELAY_MS = 1000

function buildWsUrl(): string {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const host = window.location.host
  return `${proto}//${host}/ws`
}

export function useWebSocket(): void {
  const [, dispatch] = useSessionStore()
  const wsRef = useRef<WebSocket | null>(null)
  const retriesRef = useRef(0)
  const unmountedRef = useRef(false)
  const retryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    unmountedRef.current = false

    function connect() {
      if (unmountedRef.current) return

      dispatch({ type: 'WS_STATUS', status: retriesRef.current === 0 ? 'connecting' : 'reconnecting' })

      const url = buildWsUrl()
      const ws = new WebSocket(url)
      wsRef.current = ws

      ws.onopen = () => {
        if (unmountedRef.current) { ws.close(); return }
        retriesRef.current = 0
        dispatch({ type: 'WS_STATUS', status: 'connected' })
      }

      ws.onmessage = (event: MessageEvent) => {
        if (unmountedRef.current) return
        let msg: WsMessage
        try {
          msg = JSON.parse(event.data as string) as WsMessage
        } catch {
          return
        }
        dispatchMessage(msg, dispatch)
      }

      ws.onclose = () => {
        if (unmountedRef.current) return
        scheduleRetry()
      }

      ws.onerror = () => {
        // onclose fires after onerror — retry logic is handled there
      }
    }

    function scheduleRetry() {
      if (unmountedRef.current) return
      if (retriesRef.current >= MAX_RETRIES) {
        dispatch({ type: 'WS_STATUS', status: 'disconnected' })
        return
      }
      const delay = BASE_DELAY_MS * Math.pow(2, retriesRef.current)
      retriesRef.current += 1
      dispatch({ type: 'WS_STATUS', status: 'reconnecting' })
      retryTimerRef.current = setTimeout(() => {
        if (!unmountedRef.current) connect()
      }, delay)
    }

    connect()

    return () => {
      unmountedRef.current = true
      if (retryTimerRef.current) clearTimeout(retryTimerRef.current)
      if (wsRef.current) {
        wsRef.current.onclose = null
        wsRef.current.onerror = null
        wsRef.current.close()
      }
    }
    // dispatch is stable (from useReducer), no need to list it
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
}

function dispatchMessage(msg: WsMessage, dispatch: Dispatch<Action>) {
  switch (msg.type) {
    case 'session_snapshot':
      dispatch({
        type: 'SNAPSHOT',
        agents: msg.agents,
        total_tokens: msg.total_tokens,
        started_at: msg.started_at,
        project_name: msg.project_name,
      })
      break
    case 'agent_start':
      dispatch({
        type: 'AGENT_START',
        agent_id: msg.agent_id,
        agent_type: msg.agent_type,
        timestamp: msg.timestamp,
      })
      break
    case 'agent_output':
      dispatch({
        type: 'AGENT_OUTPUT',
        agent_id: msg.agent_id,
        content: msg.content,
        tokens: msg.tokens,
        elapsed_seconds: msg.elapsed_seconds,
      })
      break
    case 'agent_stop':
      dispatch({
        type: 'AGENT_STOP',
        agent_id: msg.agent_id,
        tokens: msg.tokens,
        elapsed_seconds: msg.elapsed_seconds,
      })
      break
    case 'session_update':
      dispatch({
        type: 'SESSION_UPDATE',
        total_tokens: msg.total_tokens,
        elapsed_seconds: msg.elapsed_seconds,
      })
      break
    case 'agent_tool':
      dispatch({ type: 'AGENT_TOOL', agent_id: msg.agent_id, tool: msg.tool })
      break
    case 'session_reset':
      dispatch({ type: 'SESSION_RESET', project_name: msg.project_name })
      break
  }
}
