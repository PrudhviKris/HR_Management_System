import axios from 'axios'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { errorMessage, refreshSession } from './client'

afterEach(() => vi.restoreAllMocks())

describe('errorMessage', () => {
  it('prefers the API error message', () => {
    expect(errorMessage({ response: { data: { error: { message: 'Payroll is locked' } } } })).toBe('Payroll is locked')
  })

  it('falls back sensibly', () => {
    expect(errorMessage({ response: { data: new Blob() } }, 'Download failed')).toBe('Download failed')
    expect(errorMessage(null)).toBe('Something went wrong')
  })
})

describe('refreshSession', () => {
  it('sends one refresh request for concurrent callers', async () => {
    let resolve
    const post = vi.spyOn(axios, 'post').mockReturnValue(new Promise((r) => { resolve = r }))
    const a = refreshSession()
    const b = refreshSession()
    resolve({ data: { access_token: 't', user: { id: 1 } } })
    await expect(Promise.all([a, b])).resolves.toHaveLength(2)
    expect(post).toHaveBeenCalledTimes(1)
  })

  it('serialises refreshes across tabs with the Web Locks API', async () => {
    const request = vi.fn((_name, fn) => fn())
    vi.stubGlobal('navigator', { locks: { request } })
    vi.spyOn(axios, 'post').mockResolvedValue({ data: { access_token: 't' } })
    await refreshSession()
    expect(request).toHaveBeenCalledWith('hrms-refresh', expect.any(Function))
    vi.unstubAllGlobals()
  })
})
