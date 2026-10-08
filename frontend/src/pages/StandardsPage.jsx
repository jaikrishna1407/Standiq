import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { listStandards } from './services/standardsService'

const departmentOptions = [
    'All departments',
    'CIVIL ENGINEERING DEPARTMENT (CED)',
    'CHEMICAL DEPARTMENT (CHD)',
    'ELECTROTECHNICAL DEPARTMENT (ETD)',
    'ELECTRONICS AND INFORMATION TECHNOLOGY DEPARTMENT (LITD)',
    'FOOD AND AGRICULTURE DEPARTMENT (FAD)',
    'MECHANICAL ENGINEERING DEPARTMENT (MED)',
    'MEDICAL EQUIPMENT AND HOSPITAL PLANNING DEPARTMENT (MHD)',
    'METALLURGICAL ENGINEERING DEPARTMENT (MTD)',
    'PETROLEUM, COAL AND RELATED PRODUCTS DEPARTMENT (PCD)',
    'PRODUCTION AND GENERAL ENGINEERING DEPARTMENT (PGD)',
    'TEXTILE DEPARTMENT (TXD)',
    'TRANSPORT ENGINEERING DEPARTMENT (TED)',
]

function StandardDetailsModal({ standard, onClose, onAsk }) {
    if (!standard) return null

    return (
        <div
            className="consultant-modal-backdrop"
            role="presentation"
            onMouseDown={(event) => {
                if (event.target === event.currentTarget) onClose()
            }}
        >
            <section
                className="consultant-modal"
                role="dialog"
                aria-modal="true"
                aria-labelledby="standard-modal-title"
                style={{ maxWidth: '640px' }}
            >
                <button
                    className="consultant-modal-close"
                    type="button"
                    onClick={onClose}
                    aria-label="Close standard details"
                >
                    ×
                </button>
                <p className="eyebrow">
                    <span></span> Official BIS Standard
                </p>
                <h2 id="standard-modal-title">
                    {standard.standard_number || standard.number}
                </h2>
                <h3 style={{ fontSize: '16px', fontWeight: 600, color: '#17271f', marginTop: '6px', marginBottom: '16px' }}>
                    {standard.title}
                </h3>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '18px', background: '#ffffff', padding: '14px', borderRadius: '8px', border: '1px solid #dfe4dc' }}>
                    <div>
                        <small style={{ color: '#617067', display: 'block', fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>Department</small>
                        <strong style={{ fontSize: '13px', color: '#17271f' }}>{standard.department || 'General'}</strong>
                    </div>
                    <div>
                        <small style={{ color: '#617067', display: 'block', fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>Sectional Committee</small>
                        <strong style={{ fontSize: '13px', color: '#17271f' }}>{standard.sectional_committee || '—'}</strong>
                    </div>
                    <div>
                        <small style={{ color: '#617067', display: 'block', fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>Published On</small>
                        <strong style={{ fontSize: '13px', color: '#17271f' }}>{standard.published_on || standard.year || '—'}</strong>
                    </div>
                    <div>
                        <small style={{ color: '#617067', display: 'block', fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>Regulatory / QCO Status</small>
                        <span className={`status-badge ${standard.qco_status === 'Mandatory QCO' ? 'status-complete' : 'status-current'}`}>
                            {standard.qco_status || 'Voluntary Standard'}
                        </span>
                    </div>
                </div>

                {standard.text && (
                    <div style={{ marginBottom: '20px' }}>
                        <small style={{ color: '#617067', display: 'block', marginBottom: '6px', fontSize: '12px', fontWeight: 600 }}>Standard Summary & Scope</small>
                        <div style={{ maxHeight: '180px', overflowY: 'auto', background: '#f7f5ef', padding: '12px', borderRadius: '6px', fontSize: '13px', lineHeight: '1.6', color: '#314237' }}>
                            {standard.text}
                        </div>
                    </div>
                )}

                <div className="consultant-modal-actions">
                    <button className="text-button" type="button" onClick={onClose}>
                        Close
                    </button>
                    <button
                        className="button"
                        type="button"
                        onClick={() => onAsk(standard.standard_number || standard.number)}
                    >
                        Ask StandIQ about this Standard <span>↗</span>
                    </button>
                </div>
            </section>
        </div>
    )
}

function StandardsPage() {
    const navigate = useNavigate()
    const [query, setQuery] = useState('')
    const [department, setDepartment] = useState('All departments')
    const [standardsList, setStandardsList] = useState([])
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState('')
    const [selectedStandard, setSelectedStandard] = useState(null)

    const fetchStandards = async (searchTerm = query, dept = department) => {
        setLoading(true)
        setError('')
        try {
            const data = await listStandards({
                query: searchTerm.trim() || undefined,
                department: dept !== 'All departments' ? dept : undefined,
                limit: 24,
            })
            setStandardsList(data.standards || [])
        } catch (err) {
            console.error('Failed to load standards:', err)
            setError('Unable to load standards from the BIS registry. Please try again.')
        } finally {
            setLoading(false)
        }
    }

    useEffect(() => {
        fetchStandards(query, department)
    }, [department])

    const handleSearchSubmit = (event) => {
        event.preventDefault()
        fetchStandards(query, department)
    }

    const handleAskStandIQ = (standardNumber) => {
        navigate(`/assistant?query=${encodeURIComponent(`What are the key requirements and scope of ${standardNumber}?`)}`)
    }

    return (
        <section className="data-page standards-page">
            <div className="page-intro-row">
                <div>
                    <p className="eyebrow">
                        <span></span> Official BIS Standards Catalogue
                    </p>
                    <h1>Find the right <em>standard.</em></h1>
                    <p>
                        Search 24,000+ Indian Standards directly from the live Bureau of Indian Standards database.
                    </p>
                </div>
                <Link className="button" to="/assistant">
                    Ask AI Assistant <span>↗</span>
                </Link>
            </div>

            <form className="search-toolbar" onSubmit={handleSearchSubmit}>
                <input
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder="Search by IS number (e.g. IS 456, IS 10862), product, or keyword..."
                    aria-label="Search Indian Standards"
                />
                <select
                    value={department}
                    onChange={(event) => setDepartment(event.target.value)}
                    aria-label="Filter by department"
                >
                    {departmentOptions.map((option) => (
                        <option key={option} value={option}>
                            {option}
                        </option>
                    ))}
                </select>
                <button className="button button-small" type="submit">
                    Search <span>⌕</span>
                </button>
            </form>

            <div className="results-meta">
                <span>
                    {loading ? 'Retrieving records...' : `${standardsList.length} standards displayed`}
                </span>
                <span>
                    <span className="source-tag">◉ Verified BIS Firestore Data</span>
                </span>
            </div>

            {error && <p className="auth-error" role="alert">{error}</p>}

            {loading ? (
                <div className="consultant-grid">
                    {[1, 2, 3, 4, 5, 6].map((i) => (
                        <div key={i} className="consultant-skeleton" aria-hidden="true" style={{ height: '180px' }} />
                    ))}
                </div>
            ) : standardsList.length === 0 ? (
                <div className="empty-state">
                    <strong>No reliable match found in BIS database</strong>
                    <p>Try searching with an IS number digits (e.g. "456", "10862") or product keyword.</p>
                    <Link className="button" to="/assistant">
                        Ask StandIQ Assistant <span>↗</span>
                    </Link>
                </div>
            ) : (
                <div className="standards-list">
                    {standardsList.map((standard) => {
                        const stdNum = standard.standard_number || standard.number || 'BIS Standard'
                        const isMandatory = standard.qco_status === 'Mandatory QCO'

                        return (
                            <article className="standard-result" key={standard.id || stdNum}>
                                <div className="standard-result-top">
                                    <span className="standard-category-icon" aria-hidden="true">
                                        ◒
                                    </span>
                                    <span className="standard-number">{stdNum}</span>
                                    <span className={`status-badge ${isMandatory ? 'status-complete' : 'status-current'}`}>
                                        {standard.qco_status || 'Voluntary Standard'}
                                    </span>
                                    {standard.year && standard.year !== 'Current' && (
                                        <span className="trend-badge">{standard.year}</span>
                                    )}
                                </div>

                                <h2>{standard.title}</h2>

                                {standard.department && (
                                    <p style={{ color: '#617067', fontSize: '13px', marginTop: '4px' }}>
                                        <strong>Dept:</strong> {standard.department}
                                        {standard.sectional_committee && ` · ${standard.sectional_committee}`}
                                    </p>
                                )}

                                {standard.published_on && (
                                    <p style={{ color: '#88988e', fontSize: '12px', marginTop: '2px' }}>
                                        Published: {standard.published_on}
                                    </p>
                                )}

                                <div className="standard-meta" style={{ marginTop: '16px' }}>
                                    <button
                                        type="button"
                                        className="text-button"
                                        style={{ fontSize: '13px', fontWeight: 600, color: '#17271f', cursor: 'pointer', border: 'none', background: 'transparent' }}
                                        onClick={() => setSelectedStandard(standard)}
                                    >
                                        View Details →
                                    </button>

                                    <button
                                        type="button"
                                        className="button button-small"
                                        onClick={() => handleAskStandIQ(stdNum)}
                                    >
                                        Ask StandIQ <span>↗</span>
                                    </button>
                                </div>
                            </article>
                        )
                    })}
                </div>
            )}

            <p className="page-disclaimer">
                Records retrieved directly from Google Cloud Firestore collection standard_chunks_local. Verify specific clauses before making final certification decisions.
            </p>

            {selectedStandard && (
                <StandardDetailsModal
                    standard={selectedStandard}
                    onClose={() => setSelectedStandard(null)}
                    onAsk={(num) => {
                        setSelectedStandard(null)
                        handleAskStandIQ(num)
                    }}
                />
            )}
        </section>
    )
}

export default StandardsPage
