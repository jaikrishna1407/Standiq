import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { clearHistory, deleteHistoryItem, listHistory } from './services/historyService'

function formatTimestamp(ts) {
    if (!ts) return ''
    try {
        if (typeof ts === 'string') return new Date(ts).toLocaleString()
        if (ts.seconds) return new Date(ts.seconds * 1000).toLocaleString()
        return String(ts)
    } catch {
        return ''
    }
}

function HistoryPage() {
    const [history, setHistory] = useState([])
    const [error, setError] = useState('')
    const [loading, setLoading] = useState(true)

    const refresh = () => {
        setLoading(true)
        listHistory()
            .then((data) => {
                setHistory(data.history || [])
                setError('')
            })
            .catch((requestError) => setError(requestError.message))
            .finally(() => setLoading(false))
    }

    useEffect(() => {
        refresh()
    }, [])

    const clear = async () => {
        if (!window.confirm('Clear your entire search history?')) return
        try {
            await clearHistory()
            setHistory([])
        } catch (err) {
            setError(err.message)
        }
    }

    const remove = async (id) => {
        try {
            await deleteHistoryItem(id)
            setHistory((prev) => prev.filter((item) => item.id !== id))
        } catch (err) {
            setError(err.message)
        }
    }

    return (
        <section className="data-page history-page">
            <div className="page-intro-row">
                <div>
                    <p className="eyebrow">
                        <span></span> Compliance Trail
                    </p>
                    <h1>Your search history.</h1>
                    <p>
                        Track past regulatory queries, cited Indian Standards, and verification evidence statuses.
                    </p>
                </div>
                {history.length > 0 && (
                    <button className="button" type="button" onClick={clear}>
                        Clear history
                    </button>
                )}
            </div>

            {error && <p className="auth-error">{error}</p>}

            {loading ? (
                <div className="dashboard-card" style={{ padding: '32px', textAlign: 'center' }}>
                    <p>Loading compliance trail...</p>
                </div>
            ) : history.length === 0 ? (
                <div className="dashboard-card" style={{ padding: '40px', textAlign: 'center' }}>
                    <h3>No saved searches yet</h3>
                    <p style={{ marginTop: '8px', color: '#64748b' }}>
                        Queries submitted to the StandIQ Assistant will automatically appear here with their cited standards.
                    </p>
                    <Link
                        className="button"
                        to="/assistant"
                        style={{ display: 'inline-block', marginTop: '16px' }}
                    >
                        Ask StandIQ Assistant →
                    </Link>
                </div>
            ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
                    {history.map((item) => {
                        const isSupported = item.evidence_status === 'supported'
                        const cited = Array.isArray(item.cited_standards)
                            ? item.cited_standards
                            : Array.isArray(item.sources)
                            ? item.sources
                            : []

                        return (
                            <article
                                className="dashboard-card"
                                key={item.id}
                                style={{
                                    display: 'flex',
                                    flexDirection: 'column',
                                    gap: '10px',
                                    position: 'relative'
                                }}
                            >
                                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '12px' }}>
                                    <div style={{ flex: 1 }}>
                                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap', marginBottom: '6px' }}>
                                            <span
                                                style={{
                                                    fontSize: '11px',
                                                    fontWeight: 600,
                                                    padding: '2px 8px',
                                                    borderRadius: '4px',
                                                    background: isSupported ? '#dcfce7' : '#fef3c7',
                                                    color: isSupported ? '#166534' : '#92400e',
                                                    border: `1px solid ${isSupported ? '#bbf7d0' : '#fde68a'}`
                                                }}
                                            >
                                                {isSupported ? '✓ Grounded' : '⚠ Insufficient'}
                                            </span>
                                            {item.created_at && (
                                                <small style={{ color: '#94a3b8', fontSize: '11px' }}>
                                                    {formatTimestamp(item.created_at)}
                                                </small>
                                            )}
                                        </div>
                                        <h3 style={{ fontSize: '16px', fontWeight: 600, color: '#0f172a', margin: '0 0 6px 0' }}>
                                            {item.query}
                                        </h3>
                                        {item.answer && (
                                            <p style={{ fontSize: '13px', color: '#475569', lineHeight: 1.5, margin: '0 0 8px 0' }}>
                                                {item.answer.length > 280 ? `${item.answer.slice(0, 280)}...` : item.answer}
                                            </p>
                                        )}
                                    </div>
                                    <button
                                        type="button"
                                        onClick={() => remove(item.id)}
                                        aria-label={`Delete search ${item.query}`}
                                        style={{
                                            background: 'none',
                                            border: 'none',
                                            color: '#94a3b8',
                                            fontSize: '18px',
                                            cursor: 'pointer',
                                            padding: '4px 8px',
                                            lineHeight: 1
                                        }}
                                        title="Delete this query from trail"
                                    >
                                        ×
                                    </button>
                                </div>

                                {cited.length > 0 && (
                                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                                        <small style={{ color: '#64748b', fontSize: '11px', fontWeight: 600 }}>
                                            Cited Standards:
                                        </small>
                                        {cited.slice(0, 5).map((std, idx) => (
                                            <Link
                                                key={`${std}-${idx}`}
                                                to={`/standards?search=${encodeURIComponent(std)}`}
                                                style={{
                                                    fontFamily: "'DM Mono', monospace",
                                                    fontSize: '11px',
                                                    background: '#f1f5f9',
                                                    color: '#1e293b',
                                                    padding: '2px 7px',
                                                    borderRadius: '4px',
                                                    border: '1px solid #cbd5e1',
                                                    textDecoration: 'none'
                                                }}
                                            >
                                                {std}
                                            </Link>
                                        ))}
                                    </div>
                                )}

                                <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: '8px', display: 'flex', gap: '12px' }}>
                                    <Link
                                        to={`/assistant?query=${encodeURIComponent(item.query)}`}
                                        style={{
                                            fontSize: '12px',
                                            fontWeight: 600,
                                            color: '#d97706',
                                            textDecoration: 'none'
                                        }}
                                    >
                                        Ask StandIQ again →
                                    </Link>
                                </div>
                            </article>
                        )
                    })}
                </div>
            )}

            <div style={{ marginTop: '24px' }}>
                <Link className="back-link" to="/assistant">
                    ← Back to StandIQ Assistant
                </Link>
            </div>
        </section>
    )
}

export default HistoryPage
