import { useEffect, useRef, useState } from 'react'
import { api } from '../services/api'
import MessageBubble from './MessageBubble'

function ChatInterface({ selectedFile }) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [conversationId, setConversationId] = useState(null)
  const [conversations, setConversations] = useState([])
  const [showSimilarity, setShowSimilarity] = useState(false)
  const [showEmbedding, setShowEmbedding] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // Reset conversation when file changes
  useEffect(() => {
    setMessages([])
    setConversationId(null)
    setInput('')
    if (selectedFile?.file_id) {
      // Load conversations for this file
      api
        .listConversations()
        .then((all) => {
          const filtered = (all || []).filter((c) => c.file_id === selectedFile.file_id)
          setConversations(filtered)
        })
        .catch(() => {
          setConversations([])
        })
    } else {
      setConversations([])
    }
  }, [selectedFile?.file_id])

  const loadConversationMessages = async (convId) => {
    try {
      const data = await api.getConversation(convId)
      const msgs = (data.messages || []).map((m) => ({
        role: m.role,
        content: m.content,
      }))
      setMessages(msgs)
      setConversationId(convId)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load conversation')
    }
  }

  const handleSelectConversation = (convId) => {
    loadConversationMessages(convId)
  }

  const handleNewConversation = () => {
    setMessages([])
    setConversationId(null)
  }

  const handleSend = async (e) => {
    e?.preventDefault()
    if (!selectedFile || !input.trim()) return

    const newUserMessage = { role: 'user', content: input.trim() }
    const history = messages.map(({ role, content }) => ({ role, content }))

    setMessages((prev) => [...prev, newUserMessage])
    setInput('')
    setLoading(true)
    setError('')

    try {
      const resp = await api.query({
        file_id: selectedFile.file_id,
        query: newUserMessage.content,
        conversation_id: conversationId,
        message_history: history,
        show_similarity: showSimilarity,
        show_query_embedding: showEmbedding,
      })

      setConversationId(resp.conversation_id)
      // Refresh conversation list on first creation
      if (!conversationId) {
        try {
          const all = await api.listConversations()
          const filtered = (all || []).filter((c) => c.file_id === selectedFile.file_id)
          setConversations(filtered)
        } catch {
          // ignore
        }
      }

      const assistantMessage = {
        role: 'assistant',
        content: resp.answer,
        similarity_scores: resp.similarity_scores,
        query_embedding: resp.query_embedding,
      }

      setMessages((prev) => [...prev, assistantMessage])
    } catch (err) {
      setError(err.response?.data?.detail || 'Query failed')
    } finally {
      setLoading(false)
    }
  }

  if (!selectedFile) {
    return <div className="chat-placeholder">Select or upload a file to start chatting.</div>
  }

  return (
    <div className="chat-root">
      <header className="chat-header">
        <div>
          <h2>{selectedFile.filename}</h2>
          <div className="chat-subtitle">
            {selectedFile.chunks_count} chunks · {selectedFile.vectors_count} vectors
          </div>
        </div>
        <div className="chat-options">
          <button type="button" className="link-button" onClick={handleNewConversation}>
            New conversation
          </button>
          <label>
            <input
              type="checkbox"
              checked={showSimilarity}
              onChange={(e) => setShowSimilarity(e.target.checked)}
            />
            Show similarity
          </label>
          <label>
            <input
              type="checkbox"
              checked={showEmbedding}
              onChange={(e) => setShowEmbedding(e.target.checked)}
            />
            Show query embedding
          </label>
        </div>
      </header>

      <div className="chat-body">
        <aside className="conversation-list">
          <div className="conversation-list-header">Conversations</div>
          <ul>
            {conversations.map((c) => (
              <li
                key={c.conversation_id}
                className={
                  c.conversation_id === conversationId
                    ? 'conversation-item selected'
                    : 'conversation-item'
                }
                onClick={() => handleSelectConversation(c.conversation_id)}
              >
                <div className="conversation-title">
                  {c.conversation_id.slice(0, 8)}…{c.conversation_id.slice(-4)}
                </div>
                <div className="conversation-meta">{new Date(c.updated_at).toLocaleString()}</div>
              </li>
            ))}
            {!conversations.length && (
              <li className="conversation-empty">No conversations yet for this file.</li>
            )}
          </ul>
        </aside>

        <section className="chat-messages">
          {messages.map((m, idx) => (
            <MessageBubble
              key={idx}
              role={m.role}
              content={m.content}
              similarityScores={m.similarity_scores}
              queryEmbedding={m.query_embedding}
              showSimilarity={showSimilarity}
              showEmbedding={showEmbedding}
            />
          ))}
          <div ref={bottomRef} />
        </section>
      </div>

      {error && <div className="error">{error}</div>}

      <form className="chat-input-row" onSubmit={handleSend}>
        <textarea
          rows={2}
          placeholder="Ask a question about this document…"
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
        <button type="submit" disabled={loading || !input.trim()}>
          {loading ? 'Thinking…' : 'Send'}
        </button>
      </form>
    </div>
  )
}

export default ChatInterface


