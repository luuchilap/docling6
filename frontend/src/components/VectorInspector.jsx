import { useEffect, useState } from 'react'
import { api } from '../services/api'

function VectorInspector({ selectedFile }) {
  const [fileId, setFileId] = useState('')
  const [limit, setLimit] = useState(20)
  const [fullContent, setFullContent] = useState(false)
  const [showVectors, setShowVectors] = useState(false)
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (selectedFile?.file_id) {
      setFileId(selectedFile.file_id)
    }
  }, [selectedFile?.file_id])

  const handleInspect = async (e) => {
    e?.preventDefault()
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams()
      if (fileId) params.set('file_id', fileId)
      params.set('limit', String(limit))
      if (fullContent) params.set('full_content', 'true')
      if (showVectors) params.set('show_vectors', 'true')
      const { data } = await api.client.get(`/inspect-vectors?${params.toString()}`)
      setItems(data.items || [])
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to inspect vectors')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="inspector-root">
      <header className="inspector-header">
        <h3>Vector Inspector</h3>
      </header>
      <form className="inspector-controls" onSubmit={handleInspect}>
        <label>
          file_id
          <input value={fileId} onChange={(e) => setFileId(e.target.value)} />
        </label>
        <label>
          limit
          <input
            type="number"
            min={1}
            max={200}
            value={limit}
            onChange={(e) => setLimit(Number(e.target.value) || 1)}
          />
        </label>
        <label>
          <input
            type="checkbox"
            checked={fullContent}
            onChange={(e) => setFullContent(e.target.checked)}
          />
          Full content
        </label>
        <label>
          <input
            type="checkbox"
            checked={showVectors}
            onChange={(e) => setShowVectors(e.target.checked)}
          />
          Show vectors
        </label>
        <button type="submit" disabled={loading}>
          {loading ? 'Loading…' : 'Inspect'}
        </button>
      </form>

      {error && <div className="error">{error}</div>}

      <div className="inspector-results">
        {items.map((it, idx) => (
          <article key={idx} className="inspector-item">
            <div className="inspector-item-header">
              <span className="inspector-file-id">{it.file_id}</span>
              {showVectors && it.embedding && (
                <span className="inspector-embed-meta">{it.embedding.length} dims</span>
              )}
            </div>
            <div className="inspector-chunk">{it.chunk_text}</div>
            {showVectors && it.embedding && (
              <details className="inspector-embedding">
                <summary>Embedding</summary>
                <pre>{JSON.stringify(it.embedding, null, 2)}</pre>
              </details>
            )}
          </article>
        ))}
        {!items.length && !loading && (
          <div className="inspector-empty">No results yet. Run an inspection.</div>
        )}
      </div>
    </div>
  )
}

export default VectorInspector


