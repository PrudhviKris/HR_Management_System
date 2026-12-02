import { describe, expect, it } from 'vitest'
import { passwordRules } from './passwordRules'

describe('password rules (mirror the API policy)', () => {
  it('accepts a password with upper, lower and digit', () => {
    expect(passwordRules.validate('Better-Pass9')).toBe(true)
  })

  it.each(['alllower1', 'ALLUPPER1', 'NoDigitsHere'])('rejects %s', (pwd) => {
    expect(passwordRules.validate(pwd)).toMatch(/uppercase/)
  })
})
