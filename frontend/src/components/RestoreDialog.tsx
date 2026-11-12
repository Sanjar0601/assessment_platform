import { useState } from 'react'
import { useTranslation } from 'react-i18next'

interface Props {
  onConfirm: (reason: string, newTimerMin: number | null) => void
  onCancel: () => void
}

export default function RestoreDialog({ onConfirm, onCancel }: Props) {
  const { t } = useTranslation()
  const [reason, setReason] = useState('')
  const [newTimer, setNewTimer] = useState('')

  function handleConfirm() {
    if (!reason.trim()) return
    const min = newTimer ? parseInt(newTimer, 10) : null
    onConfirm(reason.trim(), min && !isNaN(min) ? min : null)
  }

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(0,0,0,0.5)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 1000,
      }}
    >
      <div
        style={{
          background: '#fff',
          borderRadius: '8px',
          padding: '1.5rem',
          width: '400px',
          maxWidth: '95vw',
        }}
      >
        <h3 style={{ marginTop: 0 }}>{t('staff.restore.title')}</h3>
        <div style={{ marginBottom: '1rem' }}>
          <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 500 }}>
            {t('staff.restore.reason')} *
          </label>
          <textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            rows={3}
            style={{
              width: '100%',
              padding: '0.5rem',
              border: '1px solid #ccc',
              borderRadius: '4px',
              fontSize: '0.9rem',
              boxSizing: 'border-box',
            }}
            placeholder={t('staff.restore.reason_placeholder')}
          />
        </div>
        <div style={{ marginBottom: '1.5rem' }}>
          <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 500 }}>
            {t('staff.restore.new_timer')}
          </label>
          <input
            type="number"
            min={1}
            value={newTimer}
            onChange={(e) => setNewTimer(e.target.value)}
            placeholder={t('staff.restore.new_timer_placeholder')}
            style={{
              width: '100%',
              padding: '0.5rem',
              border: '1px solid #ccc',
              borderRadius: '4px',
              fontSize: '0.9rem',
              boxSizing: 'border-box',
            }}
          />
        </div>
        <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
          <button
            onClick={onCancel}
            style={{
              padding: '0.5rem 1rem',
              border: '1px solid #ccc',
              borderRadius: '4px',
              background: '#fff',
              cursor: 'pointer',
            }}
          >
            {t('staff.cancel')}
          </button>
          <button
            onClick={handleConfirm}
            disabled={!reason.trim()}
            style={{
              padding: '0.5rem 1rem',
              border: 'none',
              borderRadius: '4px',
              background: reason.trim() ? '#1a73e8' : '#ccc',
              color: '#fff',
              cursor: reason.trim() ? 'pointer' : 'not-allowed',
            }}
          >
            {t('staff.restore.confirm')}
          </button>
        </div>
      </div>
    </div>
  )
}
