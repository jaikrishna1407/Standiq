import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { askStandIQ } from './services/assistantService'
import { submitAnswerFeedback } from './services/feedbackService'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

const initialMessage = {
    from: 'assistant',
    text: 'Hello. I can help you find a standard, understand certification, or locate a BIS service.',
    confidence: 'High',
    sources: [],
}

const initialMessageByLanguage = {
    en: initialMessage.text,
    te: 'నమస్కారం. ప్రమాణం కనుగొనడం, ధృవీకరణను అర్థం చేసుకోవడం లేదా BIS సేవను గుర్తించడంలో నేను సహాయం చేయగలను.',
    hi: 'नमस्कार। मैं मानक खोजने, प्रमाणन समझने या BIS सेवा ढूँढने में आपकी सहायता कर सकता हूँ।'
}

const assistantLanguages = [
    { code: 'en', label: 'English' },
    { code: 'te', label: 'తెలుగు' },
    { code: 'hi', label: 'हिन्दी' }
]

const UI_TRANSLATIONS = {
    en: {
        sources: 'Sources and evidence',
        certification: 'Certification',
        qco: 'QCO',
        yes: 'Yes',
        no: 'No',
        viewSource: 'View source',
        talkToConsultant: 'Talk to a consultant',
        responseLanguage: 'Response language'
        , basedOn: 'Based on retrieved BIS data'
        , evidenceIncomplete: 'Some information could not be verified from the available BIS records.'
        , copyAnswer: 'Copy answer'
        , copied: 'Copied'
        , evidence: 'Evidence'
    },
    te: {
        sources: 'మూలాలు మరియు ఆధారాలు',
        certification: 'ధృవీకరణ',
        qco: 'QCO',
        yes: 'అవును',
        no: 'కాదు',
        viewSource: 'మూలాన్ని చూడండి',
        talkToConsultant: 'సలహాదారునితో మాట్లాడండి',
        responseLanguage: 'సమాధాన భాష'
    },
    hi: {
        sources: 'स्रोत और प्रमाण',
        certification: 'प्रमाणन',
        qco: 'QCO',
        yes: 'हाँ',
        no: 'नहीं',
        viewSource: 'स्रोत देखें',
        talkToConsultant: 'सलाहकार से बात करें',
        responseLanguage: 'उत्तर की भाषा'
        , basedOn: 'प्राप्त BIS डेटा पर आधारित'
        , evidenceIncomplete: 'कुछ जानकारी उपलब्ध BIS रिकॉर्ड से सत्यापित नहीं हो सकी।'
        , copyAnswer: 'उत्तर कॉपी करें'
        , copied: 'कॉपी किया गया'
        , evidence: 'प्रमाण'
    }
}

function getOfficialSourceUrl(source) {
    return source.url || source.document_url || source.source_url || null
}

function copyText(value, setCopied) {
    if (!value || !navigator.clipboard) return
    navigator.clipboard.writeText(value).then(() => {
        setCopied(true)
        window.setTimeout(() => setCopied(false), 1600)
    })
}

function buildCategorySections(message) {
    const sections = []

    if (message.knowledge?.length > 0) {
        sections.push({
            type: 'overview',
            title: 'Overview',
            content: message.knowledge
                .slice(0, 3)
                .map((item) => item.text || item.title || item.description)
                .filter(Boolean)
                .join('\n\n')
        })
    }

    if (message.standards?.length > 0) {
        sections.push({
            type: 'standards',
            title: 'Relevant Standards',
            items: message.standards.slice(0, 12).map((item) => ({
                standard_number: item.standard_number || item.is_number || item.number,
                title: item.title || item.name || 'BIS standard',
                description: item.description || item.summary || item.text || 'Retrieved BIS standard record.',
                evidence_id: item.document_id || item.chunk_id || item.standard_id
            }))
        })
    }

    if (message.tests?.length > 0) {
        sections.push({
            type: 'testing',
            title: 'Testing & Requirements',
            content: 'Testing evidence retrieved from BIS LIMS records.',
            tests: message.tests.slice(0, 50).map((item) => ({
                standard_number: item.standard_number || item.indian_standard_no,
                product: item.product || item.designation || 'BIS test record',
                designation: item.designation,
                lab_name: item.lab_name,
                lab_code: item.lab_code,
                evidence: item.clause_raw || item.testing_charge_raw || item.remark || 'Verified BIS LIMS test relationship.'
            }))
        })
    }

    if (message.laboratories?.length > 0) {
        sections.push({
            type: 'laboratories',
            title: 'BIS Laboratories',
            content: 'Laboratories linked through verified BIS LIMS relationships.',
            labs: message.laboratories.slice(0, 20).map((item) => ({
                lab_name: item.lab_name,
                lab_code: item.lab_code,
                capability: item.capability || item.product || item.relevant_test,
                standard_number: item.standard_number || item.indian_standard_no
            }))
        })
    }

    if (message.qcos?.length > 0) {
        sections.push({
            type: 'qco',
            title: 'QCO / Regulatory Information',
            content: 'QCO relationships retrieved from the BIS relationship dataset.',
            qcos: message.qcos.slice(0, 20).map((item) => ({
                qco_document_id: item.qco_document_id,
                relationship: item.relationship,
                evidence: item.evidence,
                standard_number: item.standard_number
            }))
        })
    }

    return sections
}

function CompactFeedback({ query, answer, sources }) {
    const [rating, setRating] = useState(null)
    const [submitted, setSubmitted] = useState(false)

    const handleVote = async (selectedRating) => {
        setRating(selectedRating)
        setSubmitted(true)
        try {
            await submitAnswerFeedback({
                query: query || '',
                answer: answer || '',
                rating: selectedRating,
                comment: '',
                sources: (sources || []).map((s) => s.standard_number || s.id || s.title || '').filter(Boolean)
            })
        } catch (e) {
            console.error('Feedback submit error:', e)
        }
    }

    return (
        <div className="compact-feedback-controls">
            <button
                type="button"
                className={`compact-vote-btn ${rating === 'helpful' ? 'active-helpful' : ''}`}
                onClick={() => handleVote('helpful')}
                title="Helpful"
                aria-label="Helpful"
            >
                👍
            </button>
            <button
                type="button"
                className={`compact-vote-btn ${rating === 'not_helpful' ? 'active-not-helpful' : ''}`}
                onClick={() => handleVote('not_helpful')}
                title="Needs improvement"
                aria-label="Needs improvement"
            >
                👎
            </button>
            {submitted && (
                <span className="compact-feedback-ack">
                    {rating === 'helpful' ? '✓ Helpful' : '✓ Feedback noted'}
                </span>
            )}
        </div>
    )
}

function StructuredResponse({ message, language, onFollowup }) {
    const t = UI_TRANSLATIONS[language] || UI_TRANSLATIONS.en
    const [copied, setCopied] = useState(false)

    if (message.from === 'user') return null
    if (!message.confidence && !message.answer && !message.text) return null
    if (!message.answer && !message.standards?.length && !message.sources?.length) return null

    // Clean answer text: remove duplicate "## Sources & Evidence" if Groq or renderer appended it
    let cleanAnswerText = message.answer || message.text || ''
    if (cleanAnswerText) {
        const sourcesIdx = cleanAnswerText.search(/##\s*Sources\s*(&|and)\s*Evidence/i)
        if (sourcesIdx !== -1) {
            cleanAnswerText = cleanAnswerText.slice(0, sourcesIdx).trim()
        }
    }

    // Consolidate unique standards
    const allStandards = []
    const seenStd = new Set()

    const rawCandidates = [
        ...(message.standards || []),
        ...(message.sources || []).filter((s) => s.standard_number || s.id)
    ]

    for (const item of rawCandidates) {
        const num = (
            item.standard_number ||
            item.is_number ||
            item.number ||
            item.identifier ||
            item.id ||
            ''
        ).trim()
        if (!num || !/^IS\b/i.test(num)) continue
        const norm = num.toUpperCase().replace(/\s+/g, ' ')
        if (seenStd.has(norm)) continue
        seenStd.add(norm)
        allStandards.push({
            standard_number: num,
            title: item.title || item.name || 'BIS Standard Specification',
            department: item.department || item.dept,
            url: item.url || item.source_url || item.document_url
        })
    }

    const topStandards = allStandards.slice(0, 4)
    const extraStandards = allStandards.slice(4)

    // Filter non-standard sources for expandable "View more sources"
    const otherSources = (message.sources || []).filter((s) => {
        const id = s.standard_number || s.id || ''
        return !/^IS\b/i.test(id)
    })

    // Determine if QCO is specifically relevant to user query
    const queryLower = (message.userQuery || '').toLowerCase()
    const isQcoRelevant = (
        message.intent === 'qco' ||
        /\b(qco|quality control order|mandatory order|gazette order)\b/i.test(queryLower)
    )

    // Determine if Consultancy is specifically requested
    const isConsultantRelevant = /\b(consultant|consulting|certification assistance|help me get certified|how to get certified|testing assistance|compliance support|testing service|laboratory service|lab service)\b/i.test(queryLower)

    return (
        <div className="assistant-structured-clean">
            {/* 1. AI Answer (concise, rendered once) */}
            {cleanAnswerText && (
                <div className="clean-answer-body">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                        {cleanAnswerText}
                    </ReactMarkdown>
                </div>
            )}

            {/* 2. Action Controls: Copy & compact 👍 / 👎 */}
            <div className="clean-answer-controls">
                <button
                    type="button"
                    className="clean-copy-btn"
                    onClick={() => copyText(cleanAnswerText, setCopied)}
                    title={t.copyAnswer}
                >
                    {copied ? t.copied : '📋 Copy'}
                </button>
                <CompactFeedback
                    query={message.userQuery}
                    answer={cleanAnswerText}
                    sources={allStandards}
                />
            </div>

            {/* 3. Relevant Standards (Top 3-5 only) */}
            {topStandards.length > 0 && (
                <div className="clean-standards-section">
                    <h3 className="clean-standards-heading">Relevant Standards</h3>
                    <div className="clean-standards-list">
                        {topStandards.map((std) => (
                            <article className="clean-standard-card" key={std.standard_number}>
                                <div className="clean-std-header">
                                    <span className="clean-std-number">{std.standard_number}</span>
                                </div>
                                <div className="clean-std-title">{std.title}</div>
                                <div className="clean-std-footer">
                                    <Link
                                        to={`/standards?search=${encodeURIComponent(std.standard_number)}`}
                                        className="clean-view-std-btn"
                                    >
                                        View Standard →
                                    </Link>
                                </div>
                            </article>
                        ))}
                    </div>
                </div>
            )}

            {/* 4. Compact Expandable: "View more sources" */}
            {(extraStandards.length > 0 || otherSources.length > 0) && (
                <details className="clean-more-sources">
                    <summary>View more sources ({extraStandards.length + otherSources.length})</summary>
                    <div className="clean-more-sources-content">
                        {extraStandards.map((std) => (
                            <div className="clean-source-row" key={std.standard_number}>
                                <span className="clean-source-code">{std.standard_number}</span>
                                <span className="clean-source-title">{std.title}</span>
                                <Link to={`/standards?search=${encodeURIComponent(std.standard_number)}`} className="clean-source-link">
                                    View
                                </Link>
                            </div>
                        ))}
                        {otherSources.map((source, idx) => (
                            <div className="clean-source-row" key={`src-${idx}`}>
                                <span className="clean-source-code">{source.type || 'Source'}</span>
                                <span className="clean-source-title">{source.title || source.source || source.evidence}</span>
                                {(source.url || source.source_url) && (
                                    <a href={source.url || source.source_url} target="_blank" rel="noreferrer" className="clean-source-link">
                                        View
                                    </a>
                                )}
                            </div>
                        ))}
                    </div>
                </details>
            )}

            {/* 5. QCO (Displayed ONLY when query is QCO-relevant) */}
            {isQcoRelevant && message.qcos?.length > 0 && (
                <div className="clean-qco-section">
                    <h3 className="clean-qco-heading">Quality Control Orders (QCO)</h3>
                    <div className="clean-qco-list">
                        {message.qcos.slice(0, 3).map((qco, idx) => (
                            <article className="clean-qco-card" key={`qco-${idx}`}>
                                <div className="clean-qco-id">{qco.qco_document_id || qco.order_number || 'QCO'}</div>
                                <p className="clean-qco-rel">{qco.relationship || qco.evidence}</p>
                                {qco.standard_number && <small className="clean-qco-std">Standard: {qco.standard_number}</small>}
                            </article>
                        ))}
                    </div>
                </div>
            )}

            {/* 6. Consultancy CTA (Displayed ONLY when query asks about certification/consultants) */}
            {isConsultantRelevant && (
                <div className="clean-consultant-cta">
                    <span>Need certified testing or BIS conformity assessment assistance? </span>
                    <Link to="/consultants" className="clean-consultant-link">
                        {t.talkToConsultant} →
                    </Link>
                </div>
            )}

            {/* 7. Follow-ups */}
            {message.followups?.length > 0 && (
                <div className="followup-row">
                    {message.followups.map((followup) => (
                        <button type="button" key={followup.query} onClick={() => onFollowup(followup.query)}>
                            {followup.label}
                        </button>
                    ))}
                </div>
            )}
        </div>
    )
}

function AssistantPage({ language = 'en', onLanguageChange }) {
    const [searchParams] = useSearchParams()
    const [message, setMessage] = useState('')
    const [messages, setMessages] = useState(() => [{
        ...initialMessage,
        text: initialMessageByLanguage[language] || initialMessage.text
    }])
    const [isThinking, setIsThinking] = useState(false)
    const [isListening, setIsListening] = useState(false)
    const [voiceSupported] = useState(() => Boolean(window.SpeechRecognition || window.webkitSpeechRecognition))
    const recognitionRef = useRef(null)
    const conversationRef = useRef(null)

    useEffect(() => {
        const query = searchParams.get('query')
        if (query) setMessage(query)
    }, [searchParams])

    useEffect(() => {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
        if (!SpeechRecognition) return undefined
        const recognition = new SpeechRecognition()
        recognition.continuous = false
        recognition.interimResults = false
        recognition.lang = {
            en: 'en-IN',
            hi: 'hi-IN',
            te: 'te-IN'
        }[language] || 'en-IN'
        recognition.onresult = (event) => setMessage((currentMessage) => `${currentMessage} ${event.results[0][0].transcript}`.trim())
        recognition.onend = () => setIsListening(false)
        recognition.onerror = () => setIsListening(false)
        recognitionRef.current = recognition
        return () => recognition.stop()
    }, [language])

    useEffect(() => {
        const conversation = conversationRef.current
        if (!conversation) return

        conversation.scrollTo({
            top: conversation.scrollHeight,
            behavior: 'smooth'
        })
    }, [messages, isThinking])

    const sendMessage = async (event) => {
        event.preventDefault()

        const trimmedMessage = message.trim()

        if (!trimmedMessage || isThinking) return

        // Add user's message to the conversation
        setMessages((currentMessages) => [
            ...currentMessages,
            {
                from: 'user',
                text: trimmedMessage
            }
        ])

        setMessage('')
        setIsThinking(true)

        try {
            // Send query to the real StandIQ backend
            const data = await askStandIQ(trimmedMessage, language)

            // Add backend response to the conversation
            setMessages((currentMessages) => [
                ...currentMessages,
                {
                    from: 'assistant',
                    userQuery: trimmedMessage,
                    text: data.answer,
                    answer: data.answer,
                    title: data.title,
                    summary: data.summary,
                    confidence: data.in_scope ? 'High' : 'Insufficient evidence',
                    sources: data.in_scope ? (data.sources || []) : [],
                    sections: data.sections || [],
                    standards: data.in_scope ? (data.standards || []) : [],
                    tests: data.in_scope ? (data.tests || []) : [],
                    laboratories: data.in_scope ? (data.laboratories || []) : [],
                    qcos: data.in_scope ? (data.qcos || []) : [],
                    knowledge: data.in_scope ? (data.knowledge || []) : [],
                    structuredStatus: data.structured_status,
                    qcoStatus: data.qco_status,
                    evidenceStatus: data.evidence_status || 'supported',
                    followups: data.followups || [],
                    languageName: data.language_name
                }
            ])
        } catch (error) {
            console.error('StandIQ API error:', error)
            const errorMsg = error?.message || 'Connection failure'

            setMessages((currentMessages) => [
                ...currentMessages,
                {
                    from: 'assistant',
                    text: `Could not connect to StandIQ backend: ${errorMsg}`,
                    confidence: 'Insufficient evidence',
                    verdict: 'Backend connection error',
                    sources: [],
                    sections: [],
                    followups: []
                }
            ])
        } finally {
            setIsThinking(false)
        }
    }
    const handleComposerKeyDown = (event) => {
        if (event.key === 'Enter' && !event.shiftKey) {
            sendMessage(event)
        }
    }

    const toggleListening = () => {
        if (!recognitionRef.current) return
        if (isListening) recognitionRef.current.stop()
        else {
            recognitionRef.current.lang = {
                en: 'en-IN',
                hi: 'hi-IN',
                te: 'te-IN'
            }[language] || 'en-IN'
            setIsListening(true)
            recognitionRef.current.start()
        }
    }

    return <section className="assistant-page">
        <div className="assistant-topline"><Link className="back-link" to="/">Back to home</Link><span className="assistant-status"><i></i> BIS assistant online</span></div>
        <div className="assistant-intro"><p className="eyebrow"><span></span> Your BIS guide</p><h1>Ask with <em>confidence.</em></h1><p>Describe a product, standard, certification question, or hallmarking need. Use text or your voice.</p><label className="assistant-language-picker" htmlFor="assistant-language">{(UI_TRANSLATIONS[language] || UI_TRANSLATIONS.en).responseLanguage}<select id="assistant-language" value={language} onChange={(event) => onLanguageChange?.(event.target.value)}>{assistantLanguages.map((option) => <option key={option.code} value={option.code}>{option.label}</option>)}</select></label></div>
        <div className="assistant-window">
            <div className="assistant-window-head"><div className="assistant-head-identity"><img src="/logo.jpeg" alt="standIQ logo" /><span><strong>standIQ assistant</strong><small>Source-backed guidance for Indian standards</small></span></div><span className="header-sparkle">*</span></div>
            <div ref={conversationRef} className="assistant-conversation" aria-live="polite">
                {messages.map((chatMessage, index) => (
                    <div className={`assistant-message ${chatMessage.from}`} key={`${chatMessage.from}-${index}`}>
                        <span className="message-label">
                            {chatMessage.from === 'assistant' ? <><span className="assistant-avatar">*</span> standIQ</> : 'You'}
                        </span>
                        {chatMessage.from === 'user' ? (
                            <div className="message-text">
                                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                                    {chatMessage.text}
                                </ReactMarkdown>
                            </div>
                        ) : (
                            !chatMessage.answer && !chatMessage.sections?.length ? (
                                <div className="message-text">
                                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                                        {chatMessage.text}
                                    </ReactMarkdown>
                                </div>
                            ) : null
                        )}
                        <StructuredResponse message={chatMessage} language={language} onFollowup={setMessage} />
                    </div>
                ))}
                {isThinking && (
                    <div className="assistant-message assistant thinking-message">
                        <span className="message-label"><span className="assistant-avatar">*</span> standIQ</span>
                        <p className="typing-indicator" aria-label="Assistant is thinking"><i></i><i></i><i></i></p>
                    </div>
                )}
            </div>
            <div className="suggestion-row"><button type="button" onClick={() => setMessage('Which BIS standard applies to my product?')}>Find a product standard</button><button type="button" onClick={() => setMessage('How do I apply for BIS certification?')}>Understand certification</button><button type="button" onClick={() => setMessage('How does hallmarking work?')}>Learn about hallmarking</button></div>
            <form className="assistant-composer" onSubmit={sendMessage}><textarea value={message} onChange={(event) => setMessage(event.target.value)} onKeyDown={handleComposerKeyDown} placeholder="Ask anything about BIS standards..." aria-label="Ask the BIS assistant" rows="1" /><div className="composer-actions"><span className="voice-hint">{voiceSupported ? (isListening ? 'Listening...' : 'Text or voice input') : 'Voice input is not supported in this browser'}</span><button className={`voice-button ${isListening ? 'listening' : ''}`} type="button" onClick={toggleListening} disabled={!voiceSupported} aria-label={isListening ? 'Stop voice input' : 'Start voice input'}><span className="mic-icon" aria-hidden="true"></span></button><button className="send-button" type="submit" aria-label="Send message">&uarr;</button></div></form>
        </div>
        <p className="assistant-disclaimer">standIQ can make mistakes. Check important information against official BIS sources.</p>
    </section>
}

export default AssistantPage