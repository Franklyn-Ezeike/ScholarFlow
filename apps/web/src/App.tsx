import { lazy, Suspense, useEffect } from 'react'
import { useConfig } from './api/hooks'
import { getSupabase } from './lib/supabase'
import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/layout/AppShell'
import { CourseLayout } from './features/course/CourseLayout'
import { LoginPage } from './features/auth/LoginPage'
import { Skeleton } from './components/ui/misc'
import { useAuth } from './stores/auth'

const Dashboard = lazy(() => import('./features/dashboard/DashboardPage'))
const Courses = lazy(() => import('./features/course/CoursesPage'))
const Overview = lazy(() => import('./features/course/OverviewPage'))
const Documents = lazy(() => import('./features/documents/DocumentsPage'))
const Tutor = lazy(() => import('./features/tutor/TutorPage'))
const Flashcards = lazy(() => import('./features/flashcards/FlashcardsPage'))
const Exams = lazy(() => import('./features/exams/ExamsPage'))
const ExamRun = lazy(() => import('./features/exams/ExamRunPage'))
const Mastery = lazy(() => import('./features/mastery/MasteryPage'))
const Graph = lazy(() => import('./features/graph/GraphPage'))
const Planner = lazy(() => import('./features/planner/PlannerPage'))
const Analytics = lazy(() => import('./features/analytics/AnalyticsPage'))

function Guard({ children }: { children: React.ReactNode }) {
  const token = useAuth((s) => s.token)
  return token ? <>{children}</> : <Navigate to="/login" replace />
}

const Fallback = () => (
  <div className="space-y-4 p-1">
    <Skeleton className="h-7 w-48" />
    <Skeleton className="h-32" />
    <Skeleton className="h-32" />
  </div>
)

export default function App() {
  const { data: cfg } = useConfig()
  // Supabase mode: create the client early so the persisted session is restored/refreshed on every page load.
  useEffect(() => { if (cfg?.auth_mode === 'supabase' && cfg.supabase_url && cfg.supabase_anon_key) getSupabase(cfg.supabase_url, cfg.supabase_anon_key) }, [cfg])
  return (
    <Suspense fallback={<Fallback />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<Guard><AppShell /></Guard>}>
          <Route index element={<Dashboard />} />
          <Route path="courses" element={<Courses />} />
          <Route path="courses/:courseId" element={<CourseLayout />}>
            <Route index element={<Overview />} />
            <Route path="documents" element={<Documents />} />
            <Route path="tutor" element={<Tutor />} />
            <Route path="flashcards" element={<Flashcards />} />
            <Route path="exams" element={<Exams />} />
            <Route path="exams/:examId" element={<ExamRun />} />
            <Route path="mastery" element={<Mastery />} />
            <Route path="graph" element={<Graph />} />
            <Route path="planner" element={<Planner />} />
            <Route path="analytics" element={<Analytics />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Suspense>
  )
}
