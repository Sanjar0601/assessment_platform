import { useTranslation } from 'react-i18next'

interface OverlayProps {
  visible: boolean
  onClick: () => void
}

export default function Overlay({ visible, onClick }: OverlayProps) {
  const { t } = useTranslation()

  if (!visible) return null

  return (
    <div
      onClick={onClick}
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(0, 0, 0, 0.92)',
        zIndex: 9999,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        cursor: 'pointer',
        userSelect: 'none',
      }}
    >
      <div
        style={{
          color: '#fff',
          fontSize: '1.5rem',
          textAlign: 'center',
          maxWidth: '500px',
          padding: '2rem',
        }}
      >
        {t('overlay.fullscreen_required')}
      </div>
    </div>
  )
}
