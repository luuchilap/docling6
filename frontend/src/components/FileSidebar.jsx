import { useEffect, useState } from 'react'
import { api } from '../services/api'

function FileSidebar({ selectedFile, onSelectFile, onLogout }) {
  const [files, setFiles] = useState([])
  const [stats, setStats] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')

  const loadFiles = async () => {
    try {
      const data = await api.listFiles()
      setFiles(data.files || [])
      setStats(data.stats || null)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load files')
    }
  }

  useEffect(() => {
    loadFiles()
  }, [])

  const handleUpload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploading(true)
    setError('')
    try {
      const resp = await api.uploadFile(file)
      await loadFiles()
      onSelectFile(resp)
    } catch (err) {
      setError(err.response?.data?.detail || 'Upload failed')
    } finally {
      setUploading(false)
      e.target.value = ''
    }
  }

  return (
    <div className="sidebar-inner">
      <div className="sidebar-header">
        <h2>Files</h2>
        <button className="link-button" onClick={onLogout}>
          Logout
        </button>
      </div>

      <label className="upload-button">
        <span>{uploading ? 'Uploading…' : 'Upload document'}</span>
        <input type="file" onChange={handleUpload} disabled={uploading} hidden />
      </label>

      {error && <div className="error">{error}</div>}

      <ul className="file-list">
        {files.map((f) => (
          <li
            key={f.file_id}
            className={selectedFile?.file_id === f.file_id ? 'file-item selected' : 'file-item'}
            onClick={() => onSelectFile(f)}
          >
            <div className="file-name">{f.filename}</div>
            <div className="file-meta">
              {f.file_type} · {f.chunks_count} chunks · {f.vectors_count} vectors
            </div>
          </li>
        ))}
        {!files.length && <li className="file-empty">No files yet. Upload one to start.</li>}
      </ul>

      {stats && (
        <div className="sidebar-footer">
          <div>Total files: {stats.total_files}</div>
          <div>Total chunks: {stats.total_chunks}</div>
          <div>Total vectors: {stats.total_vectors}</div>
        </div>
      )}
    </div>
  )
}

export default FileSidebar


