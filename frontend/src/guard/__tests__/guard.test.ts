import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { startGuard } from '../index'

// Mock the API module
vi.mock('../../api/student', () => ({
  sendEvents: vi.fn().mockResolvedValue({ recorded: 1, strikes: 0, terminated: false }),
  sendHeartbeat: vi.fn().mockResolvedValue({ paused: false, terminated: false }),
}))

import { sendEvents } from '../../api/student'

const mockSendEvents = vi.mocked(sendEvents)

describe('guard module', () => {
  let cleanup: (() => void) | undefined
  const sessionId = 'test-session-id'
  const onTerminated = vi.fn()

  beforeEach(() => {
    vi.useFakeTimers()
    mockSendEvents.mockClear()
    onTerminated.mockClear()
    cleanup = undefined
  })

  afterEach(() => {
    if (cleanup) cleanup()
    vi.useRealTimers()
  })

  it('emits fullscreen_exit when fullscreen exits', async () => {
    cleanup = startGuard(sessionId, onTerminated)

    // In jsdom, document.fullscreenElement is null by default (not in fullscreen)
    // So dispatching fullscreenchange should emit fullscreen_exit
    const event = new Event('fullscreenchange')
    document.dispatchEvent(event)

    // Allow the async sendEvents promise to resolve
    await vi.advanceTimersByTimeAsync(0)
    await Promise.resolve()

    expect(mockSendEvents).toHaveBeenCalledWith(
      sessionId,
      expect.arrayContaining([
        expect.objectContaining({ type: 'fullscreen_exit' }),
      ]),
    )
  })

  it('emits tab_hidden when visibility changes to hidden', async () => {
    cleanup = startGuard(sessionId, onTerminated)

    Object.defineProperty(document, 'visibilityState', {
      value: 'hidden',
      configurable: true,
    })

    const event = new Event('visibilitychange')
    document.dispatchEvent(event)

    await vi.advanceTimersByTimeAsync(0)
    await Promise.resolve()

    expect(mockSendEvents).toHaveBeenCalledWith(
      sessionId,
      expect.arrayContaining([
        expect.objectContaining({ type: 'tab_hidden' }),
      ]),
    )

    // Restore
    Object.defineProperty(document, 'visibilityState', {
      value: 'visible',
      configurable: true,
    })
  })

  it('emits blur after 1.5s without focus return', async () => {
    // Mock hasFocus to return false (window not focused after blur)
    vi.spyOn(document, 'hasFocus').mockReturnValue(false)

    cleanup = startGuard(sessionId, onTerminated)

    window.dispatchEvent(new Event('blur'))

    // Advance time past 1.5s
    await vi.advanceTimersByTimeAsync(1600)
    await Promise.resolve()

    expect(mockSendEvents).toHaveBeenCalledWith(
      sessionId,
      expect.arrayContaining([
        expect.objectContaining({ type: 'blur' }),
      ]),
    )

    vi.restoreAllMocks()
  })

  it('emits blur_short when focus returns within 1.5s and fullscreen is intact', async () => {
    // Mock fullscreen as active
    Object.defineProperty(document, 'fullscreenElement', {
      value: document.documentElement,
      configurable: true,
    })

    cleanup = startGuard(sessionId, onTerminated)

    window.dispatchEvent(new Event('blur'))

    // Return focus within 1.5s
    await vi.advanceTimersByTimeAsync(500)
    window.dispatchEvent(new Event('focus'))

    await vi.advanceTimersByTimeAsync(0)
    await Promise.resolve()

    expect(mockSendEvents).toHaveBeenCalledWith(
      sessionId,
      expect.arrayContaining([
        expect.objectContaining({ type: 'blur_short' }),
      ]),
    )

    // Restore
    Object.defineProperty(document, 'fullscreenElement', {
      value: null,
      configurable: true,
    })
  })

  it('blocks paste/copy/cut and emits clipboard event', async () => {
    cleanup = startGuard(sessionId, onTerminated)

    // Dispatch a paste event using the base Event constructor
    // (jsdom's ClipboardEvent may not be fully implemented but Event works)
    const pasteEvent = new Event('paste', { bubbles: true, cancelable: true })
    const preventDefaultSpy = vi.spyOn(pasteEvent, 'preventDefault')
    document.dispatchEvent(pasteEvent)

    await vi.advanceTimersByTimeAsync(0)
    await Promise.resolve()

    expect(preventDefaultSpy).toHaveBeenCalled()
    expect(mockSendEvents).toHaveBeenCalledWith(
      sessionId,
      expect.arrayContaining([
        expect.objectContaining({ type: 'clipboard' }),
      ]),
    )
  })
})
