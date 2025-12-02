function MessageBubble({ role, content, similarityScores, queryEmbedding, showSimilarity, showEmbedding }) {
  const isUser = role === 'user'

  return (
    <div className={isUser ? 'message message-user' : 'message message-assistant'}>
      <div className="message-role">{isUser ? 'You' : 'Assistant'}</div>
      <div className="message-content">{content}</div>
      {!isUser && showSimilarity && similarityScores && (
        <div className="message-meta">
          Similarities: {similarityScores.map((s) => s.toFixed(3)).join(', ')}
        </div>
      )}
      {!isUser && showEmbedding && queryEmbedding && (
        <details className="message-meta">
          <summary>Query embedding ({queryEmbedding.length} dims)</summary>
          <pre>{JSON.stringify(queryEmbedding, null, 2)}</pre>
        </details>
      )}
    </div>
  )
}

export default MessageBubble


