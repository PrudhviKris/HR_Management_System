import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

const login = vi.fn()
vi.mock('../../auth/AuthContext', () => ({ useAuth: () => ({ login }) }))

// DEMO is decided when the module loads, so import a fresh copy after setting the env
async function renderLogin(demo) {
  vi.resetModules()
  if (demo !== undefined) vi.stubEnv('VITE_DEMO_MODE', demo)
  const { default: Login } = await import('./Login')
  vi.unstubAllEnvs()
  return render(<MemoryRouter><Login /></MemoryRouter>)
}

describe('Login page', () => {
  it('hides demo accounts when demo mode is off', async () => {
    await renderLogin('false')
    expect(screen.queryByText(/demo accounts/i)).not.toBeInTheDocument()
  })

  it('shows demo accounts in development', async () => {
    await renderLogin()
    expect(screen.getByText(/demo accounts/i)).toBeInTheDocument()
  })

  it('fills and submits a demo account', async () => {
    login.mockResolvedValue({ must_change_password: false })
    await renderLogin('true')
    await userEvent.click(screen.getByRole('button', { name: 'HR' }))
    await userEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(login).toHaveBeenCalledWith('hr@example.com', 'Hr@12345')
  })

  it('shows the API error on failure', async () => {
    login.mockRejectedValue({ response: { data: { error: { message: 'Invalid email or password' } } } })
    await renderLogin()
    await userEvent.type(screen.getByLabelText(/email/i), 'a@example.com')
    await userEvent.type(screen.getByLabelText(/^password/i), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password')
  })
})
