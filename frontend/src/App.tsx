import { useTranslation } from 'react-i18next'

function App() {
  const { t } = useTranslation()

  return (
    <div style={{ padding: '2rem', fontFamily: 'sans-serif' }}>
      <h1>{t('app.title')}</h1>
      <p>{t('app.loading')}</p>
    </div>
  )
}

export default App
