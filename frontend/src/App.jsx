import { useEffect, useState } from 'react'
import './App.css'
import { api } from './services/api'
import Login from './components/Login'
import ChatInterface from './components/ChatInterface'
import FileSidebar from './components/FileSidebar'
import VectorInspector from './components/VectorInspector'

function App() {
  const [token, setToken] = useState(() => localStorage.getItem('token') || '')
  const [user, setUser] = useState(null)
  const [selectedFile, setSelectedFile] = useState(null)
  const [showInspector, setShowInspector] = useState(false)

  useEffect(() => {
    if (!token) return
    api.setToken(token)
    api
      .getMe()
      .then((u) => setUser(u))
      .catch(() => {
        setToken('')
        setUser(null)
        localStorage.removeItem('token')
      })
  }, [token])

  const handleLoginSuccess = (loginResult) => {
    const { token: newToken, user_id } = loginResult
    setToken(newToken)
    api.setToken(newToken)
    localStorage.setItem('token', newToken)
    setUser({ user_id })
  }

  const handleLogout = () => {
    setToken('')
    setUser(null)
    localStorage.removeItem('token')
    api.setToken(null)
  }

  if (!token || !user) {
    return (
      <div className="app-root">
        <Login onLoginSuccess={handleLoginSuccess} />
      </div>
    )
  }

  return (
    <div className="app-root">
      <aside className="sidebar">
        <FileSidebar
          selectedFile={selectedFile}
          onSelectFile={setSelectedFile}
          onLogout={handleLogout}
        />
      </aside>
      <main className="main-content">
        <div className="main-toolbar">
          <button
            type="button"
            className="link-button"
            onClick={() => setShowInspector((v) => !v)}
          >
            {showInspector ? 'Hide inspector' : 'Show inspector'}
          </button>
        </div>
        <div className="main-panels">
          <div className={showInspector ? 'panel panel-chat' : 'panel panel-chat full'}>
            <ChatInterface selectedFile={selectedFile} />
          </div>
          {showInspector && (
            <div className="panel panel-inspector">
              <VectorInspector selectedFile={selectedFile} />
            </div>
          )}
        </div>
      </main>
    </div>
  )
}

export default App
