import { useTranslation } from 'react-i18next'

export default function LanguageSwitcher() {
  const { i18n, t } = useTranslation()

  const langs = ['en', 'uz', 'ru'] as const

  return (
    <div style={{ display: 'flex', gap: '0.5rem' }}>
      {langs.map((lang) => (
        <button
          key={lang}
          onClick={() => i18n.changeLanguage(lang)}
          style={{
            padding: '0.25rem 0.5rem',
            background: i18n.language === lang ? '#333' : '#eee',
            color: i18n.language === lang ? '#fff' : '#333',
            border: '1px solid #ccc',
            borderRadius: '4px',
            cursor: 'pointer',
            fontSize: '0.8rem',
          }}
        >
          {t(`language.${lang}`)}
        </button>
      ))}
    </div>
  )
}
