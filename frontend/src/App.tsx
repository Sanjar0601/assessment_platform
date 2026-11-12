import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import BrowserCheck from './pages/BrowserCheck'
import Login from './pages/Login'
import AssessmentList from './pages/AssessmentList'
import PreStart from './pages/PreStart'
import WorkingScreen from './pages/WorkingScreen'
import ResultScreen from './pages/ResultScreen'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/browser-check" replace />} />
        <Route path="/browser-check" element={<BrowserCheck />} />
        <Route path="/login" element={<Login />} />
        <Route path="/assessments" element={<AssessmentList />} />
        <Route path="/assessments/:id/pre-start" element={<PreStart />} />
        <Route path="/sessions/:id" element={<WorkingScreen />} />
        <Route path="/sessions/:id/result" element={<ResultScreen />} />
        <Route path="*" element={<Navigate to="/browser-check" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
