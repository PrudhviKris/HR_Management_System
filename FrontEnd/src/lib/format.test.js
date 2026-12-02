import { describe, expect, it } from 'vitest'
import { fmtDate, fmtTime, initials, money, number, titleCase } from './format'

describe('format helpers', () => {
  it('formats rupees in the Indian grouping', () => {
    expect(money(1234567.5)).toBe('₹12,34,567.50')
    expect(number(100000)).toBe('1,00,000')
  })

  it('shows a dash for missing values', () => {
    expect(money(null)).toBe('—')
    expect(fmtDate(null)).toBe('—')
    expect(fmtDate('not a date')).toBe('—')
  })

  it('formats ISO dates and wall-clock times', () => {
    expect(fmtDate('2026-09-08')).toBe('08 Sep 2026')
    expect(fmtTime('2026-09-08T09:05:00')).toBe('09:05')
  })

  it('builds titles and initials', () => {
    expect(titleCase('half_day')).toBe('Half Day')
    expect(initials('rahul kumar verma')).toBe('RK')
    expect(initials('')).toBe('')
  })
})
