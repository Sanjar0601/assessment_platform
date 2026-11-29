import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import BrowserCheck from './pages/BrowserCheck'
import Login from './pages/Login'
import AssessmentList from './pages/AssessmentList'
import PreStart from './pages/PreStart'
import WorkingScreen from './pages/WorkingScreen'
import ResultScreen from './pages/ResultScreen'
import TaskBank from './pages/staff/TaskBank'
import TaskForm from './pages/staff/TaskForm'
import AssessmentListStaff from './pages/staff/AssessmentList'
import AssessmentBuilder from './pages/staff/AssessmentBuilder'
import LiveBoard from './pages/staff/LiveBoard'
import ResultsTable from './pages/staff/ResultsTable'
import SessionDetail from './pages/staff/SessionDetail'
import ViolationLog from './pages/staff/ViolationLog'
import StaffAdmin from './pages/staff/admin/StaffAdmin'
import GroupsAdmin from './pages/staff/admin/GroupsAdmin'
import CoursesAdmin from './pages/staff/admin/CoursesAdmin'
import Announcements from './pages/Announcements'
import StaffGuard from './guard/StaffGuard'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* Student routes */}
        <Route path="/" element={<Navigate to="/browser-check" replace />} />
        <Route path="/browser-check" element={<BrowserCheck />} />
        <Route path="/login" element={<Login />} />
        <Route path="/assessments" element={<AssessmentList />} />
        <Route path="/assessments/:id/pre-start" element={<PreStart />} />
        <Route path="/sessions/:id" element={<WorkingScreen />} />
        <Route path="/sessions/:id/result" element={<ResultScreen />} />
        <Route path="/announcements" element={<Announcements />} />

        {/* Staff routes */}
        <Route path="/staff/login" element={<Navigate to="/login" replace />} />
        <Route
          path="/staff/tasks"
          element={
            <StaffGuard>
              <TaskBank />
            </StaffGuard>
          }
        />
        <Route
          path="/staff/tasks/new"
          element={
            <StaffGuard>
              <TaskForm />
            </StaffGuard>
          }
        />
        <Route
          path="/staff/tasks/:id"
          element={
            <StaffGuard>
              <TaskForm />
            </StaffGuard>
          }
        />
        <Route
          path="/staff/assessments"
          element={
            <StaffGuard>
              <AssessmentListStaff />
            </StaffGuard>
          }
        />
        <Route
          path="/staff/assessments/new"
          element={
            <StaffGuard>
              <AssessmentBuilder />
            </StaffGuard>
          }
        />
        <Route
          path="/staff/assessments/:id"
          element={
            <StaffGuard>
              <AssessmentBuilder />
            </StaffGuard>
          }
        />
        <Route
          path="/staff/assessments/:id/live"
          element={
            <StaffGuard>
              <LiveBoard />
            </StaffGuard>
          }
        />
        <Route
          path="/staff/assessments/:id/results"
          element={
            <StaffGuard>
              <ResultsTable />
            </StaffGuard>
          }
        />
        <Route
          path="/staff/assessments/:id/violations"
          element={
            <StaffGuard>
              <ViolationLog />
            </StaffGuard>
          }
        />
        <Route
          path="/staff/sessions/:id/detail"
          element={
            <StaffGuard>
              <SessionDetail />
            </StaffGuard>
          }
        />
        <Route
          path="/staff/admin/staff"
          element={
            <StaffGuard adminOnly>
              <StaffAdmin />
            </StaffGuard>
          }
        />
        <Route
          path="/staff/admin/groups"
          element={
            <StaffGuard adminOnly>
              <GroupsAdmin />
            </StaffGuard>
          }
        />
        <Route
          path="/staff/admin/courses"
          element={
            <StaffGuard adminOnly>
              <CoursesAdmin />
            </StaffGuard>
          }
        />

        <Route path="*" element={<Navigate to="/browser-check" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
