import { auth } from '../firebase'

const configuredApiBaseUrl = (
    import.meta.env.VITE_API_BASE_URL?.trim() ||
    import.meta.env.VITE_API_URL?.trim()
)

// Default directly to http://127.0.0.1:8000 on development to avoid Windows IPv6 localhost connection stalls
const API_BASE_URL = configuredApiBaseUrl || (
    import.meta.env.DEV ? 'http://127.0.0.1:8000' : ''
)

export const apiRequest = async (path, options = {}) => {
    if (!API_BASE_URL) {
        throw new Error('The API URL is not configured. Set VITE_API_BASE_URL or VITE_API_URL.')
    }

    const headers = new Headers(options.headers || {})
    headers.set('Accept', 'application/json')

    if (options.body && !headers.has('Content-Type')) {
        headers.set('Content-Type', 'application/json')
    }

    if (auth.currentUser) {
        try {
            headers.set('Authorization', `Bearer ${await auth.currentUser.getIdToken()}`)
        } catch (e) {
            console.warn('Could not attach auth token:', e)
        }
    }

    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), 30000)

    const requestUrl = `${API_BASE_URL}${path}`
    let response
    try {
        response = await fetch(requestUrl, {
            ...options,
            headers,
            signal: options.signal || controller.signal
        })
    } catch (error) {
        if (error.name === 'AbortError') {
            throw new Error(`Request to ${requestUrl} timed out after 30s.`)
        }
        throw new Error(`Failed to connect to ${requestUrl}: ${error.message || 'Network error'}`)
    } finally {
        window.clearTimeout(timeout)
    }

    const data = await response.json().catch(() => ({}))

    if (!response.ok) {
        const detailMsg = typeof data.detail === 'string'
            ? data.detail
            : (data.detail ? JSON.stringify(data.detail) : '')
        throw new Error(
            detailMsg || `Request to ${requestUrl} failed with status ${response.status} (${response.statusText})`
        )
    }

    return data
}

export { API_BASE_URL }