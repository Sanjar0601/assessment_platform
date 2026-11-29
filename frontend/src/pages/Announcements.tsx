import { useState, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import client from '../api/client'

interface Announcement {
  title: string
  content: string
  author: string
}

export default function Announcements() {
  const { t } = useTranslation()
  const [announcements, setAnnouncements] = useState<Announcement[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    client
      .get('/announcements')
      .then((res) => setAnnouncements(res.data))
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  return (
    <div style={{ fontFamily: 'sans-serif', minHeight: '100vh', background: '#f5f5f5' }}>
      <div style={{ padding: '1.5rem', maxWidth: '800px', margin: '0 auto' }}>
        <h2>{t('announcements', 'Announcements')}</h2>

        {loading && <p>Loading...</p>}

        {!loading && announcements.length === 0 && (
          <p style={{ color: '#888' }}>No announcements yet.</p>
        )}

        {announcements.map((a, i) => (
          <div
            key={i}
            style={{
              background: '#fff',
              border: '1px solid #ddd',
              borderRadius: '8px',
              padding: '1rem',
              marginBottom: '1rem',
            }}
          >
            <h3 style={{ margin: '0 0 0.5rem 0' }}>{a.title}</h3>
            {/* Render rich HTML content from the announcement */}
            <div dangerouslySetInnerHTML={{ __html: a.content }} />
            <p style={{ color: '#888', fontSize: '0.85rem', marginTop: '0.5rem' }}>
              — {a.author}
            </p>
          </div>
        ))}
      </div>
    </div>
  )
}
