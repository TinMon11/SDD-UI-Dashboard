import { useWebSocket } from './hooks/useWebSocket'
import { Header } from './components/Header'
import { OrchestratorPanel } from './components/OrchestratorPanel'
import { SubagentRow } from './components/SubagentRow'

function AppInner() {
  useWebSocket()

  return (
    <div
      style={{
        height: '100vh',
        display: 'flex',
        flexDirection: 'column',
        background: 'var(--bg)',
        overflow: 'hidden',
      }}
    >
      <Header />
      <OrchestratorPanel />
      <SubagentRow />
    </div>
  )
}

export function App() {
  return <AppInner />
}
