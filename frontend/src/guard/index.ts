import { sendEvents, sendHeartbeat } from '../api/student'
import type { EventIn } from '../types'

interface GuardState {
  sessionId: string
  onTerminated: () => void
  seq: number
  blurTimer: ReturnType<typeof setTimeout> | null
  heartbeatInterval: ReturnType<typeof setInterval> | null
  currentTaskId: string | null
  blurTime: number | null
}

function isFullscreen(): boolean {
  return !!document.fullscreenElement
}

function isFocused(): boolean {
  return document.hasFocus()
}

async function emitEvents(state: GuardState, events: EventIn[]): Promise<void> {
  if (events.length === 0) return
  try {
    const res = await sendEvents(state.sessionId, events)
    if (res.terminated) {
      state.onTerminated()
    }
  } catch {
    // best-effort: ignore network errors for event sending
  }
}

function makeEvent(type: string, details?: Record<string, unknown>): EventIn {
  return {
    type,
    client_ts: new Date().toISOString(),
    details: details ?? {},
  }
}

export function startGuard(
  sessionId: string,
  onTerminated: () => void,
  getCurrentTaskId: () => string | null = () => null,
): () => void {
  const state: GuardState = {
    sessionId,
    onTerminated,
    seq: 0,
    blurTimer: null,
    heartbeatInterval: null,
    currentTaskId: null,
    blurTime: null,
  }

  // --- fullscreen_exit ---
  const handleFullscreenChange = () => {
    if (!isFullscreen()) {
      emitEvents(state, [makeEvent('fullscreen_exit')])
    }
  }

  // --- tab_hidden ---
  const handleVisibilityChange = () => {
    if (document.visibilityState === 'hidden') {
      emitEvents(state, [makeEvent('tab_hidden')])
    }
  }

  // --- blur / blur_short ---
  const handleBlur = () => {
    state.blurTime = Date.now()
    state.blurTimer = setTimeout(() => {
      // still away after 1.5s -> strike
      if (!isFocused()) {
        emitEvents(state, [makeEvent('blur')])
      }
      state.blurTimer = null
    }, 1500)
  }

  const handleFocus = () => {
    if (state.blurTimer !== null) {
      // returned within 1.5s
      clearTimeout(state.blurTimer)
      state.blurTimer = null
      if (isFullscreen()) {
        emitEvents(state, [makeEvent('blur_short')])
      }
    }
    state.blurTime = null
  }

  // --- resize_small ---
  const handleResize = () => {
    const widthOk = window.innerWidth >= screen.width * 0.95
    const heightOk = window.innerHeight >= screen.height * 0.95
    if (!widthOk || !heightOk) {
      emitEvents(state, [makeEvent('resize_small')])
    }
  }

  // --- clipboard ---
  const handleClipboard = (e: ClipboardEvent) => {
    e.preventDefault()
    emitEvents(state, [makeEvent('clipboard', { action: e.type })])
  }

  // --- context_menu ---
  const handleContextMenu = (e: MouseEvent) => {
    e.preventDefault()
    emitEvents(state, [makeEvent('context_menu')])
  }

  // --- heartbeat every 5s ---
  state.heartbeatInterval = setInterval(async () => {
    state.seq += 1
    state.currentTaskId = getCurrentTaskId()
    try {
      const res = await sendHeartbeat(
        state.sessionId,
        state.seq,
        isFullscreen(),
        isFocused(),
        state.currentTaskId,
      )
      if (res.terminated) {
        state.onTerminated()
      }
    } catch {
      // best-effort
    }
  }, 5000)

  document.addEventListener('fullscreenchange', handleFullscreenChange)
  document.addEventListener('visibilitychange', handleVisibilityChange)
  window.addEventListener('blur', handleBlur)
  window.addEventListener('focus', handleFocus)
  window.addEventListener('resize', handleResize)
  document.addEventListener('paste', handleClipboard)
  document.addEventListener('copy', handleClipboard)
  document.addEventListener('cut', handleClipboard)
  document.addEventListener('contextmenu', handleContextMenu)

  // cleanup function
  return () => {
    document.removeEventListener('fullscreenchange', handleFullscreenChange)
    document.removeEventListener('visibilitychange', handleVisibilityChange)
    window.removeEventListener('blur', handleBlur)
    window.removeEventListener('focus', handleFocus)
    window.removeEventListener('resize', handleResize)
    document.removeEventListener('paste', handleClipboard)
    document.removeEventListener('copy', handleClipboard)
    document.removeEventListener('cut', handleClipboard)
    document.removeEventListener('contextmenu', handleContextMenu)
    if (state.blurTimer) clearTimeout(state.blurTimer)
    if (state.heartbeatInterval) clearInterval(state.heartbeatInterval)
  }
}
