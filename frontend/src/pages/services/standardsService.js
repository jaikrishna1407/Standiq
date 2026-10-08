import { apiRequest } from './apiClient'

export const listStandards = (params = {}) => {
    const searchParams = new URLSearchParams()
    if (params.query) searchParams.set('query', params.query)
    if (params.department && params.department !== 'All categories' && params.department !== 'All') {
        searchParams.set('department', params.department)
    }
    if (params.limit) searchParams.set('limit', String(params.limit))
    if (params.offset) searchParams.set('offset', String(params.offset))
    const qs = searchParams.toString()
    return apiRequest(`/api/standards${qs ? `?${qs}` : ''}`)
}

export const getStandard = (standardId) => apiRequest(`/api/standards/${encodeURIComponent(standardId)}`)

export const listDiscovery = (params = {}) => {
    const searchParams = new URLSearchParams()
    if (params.query) searchParams.set('query', params.query)
    if (params.department) searchParams.set('department', params.department)
    if (params.industry) searchParams.set('industry', params.industry)
    if (params.limit) searchParams.set('limit', String(params.limit))
    const qs = searchParams.toString()
    return apiRequest(`/api/discovery${qs ? `?${qs}` : ''}`)
}
