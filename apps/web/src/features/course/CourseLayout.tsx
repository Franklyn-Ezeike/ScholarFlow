import { BarChart3, BookOpen, Brain, CalendarDays, FileText, GraduationCap, Layers, MessageSquare, Network, ScrollText } from 'lucide-react'
import { NavLink, Outlet, useParams } from 'react-router-dom'
import { useCourse } from '@/api/hooks'
import { Badge, ErrorState, Skeleton } from '@/components/ui/misc'
import { cn, daysUntil } from '@/lib/utils'

const tabs = [
  { to: '', label: 'Overview', icon: BookOpen, end: true },
  { to: 'documents', label: 'Documents', icon: FileText },
  { to: 'tutor', label: 'Tutor', icon: MessageSquare },
  { to: 'flashcards', label: 'Flashcards', icon: Layers },
  { to: 'exams', label: 'Exams', icon: ScrollText },
  { to: 'mastery', label: 'Mastery', icon: Brain },
  { to: 'graph', label: 'Graph', icon: Network },
  { to: 'planner', label: 'Planner', icon: CalendarDays },
  { to: 'analytics', label: 'Analytics', icon: BarChart3 },
]

export function CourseLayout() {
  const { courseId = '' } = useParams()
  const { data: c, error, refetch } = useCourse(courseId)
  const days = daysUntil(c?.exam_date)
  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-border px-4 pt-4 md:px-8">
        {error ? <ErrorState error={error} retry={refetch} /> : (
          <div className="flex items-center gap-2.5">
            <span className="size-3 rounded-full" style={{ background: c?.color ?? 'var(--muted)' }} />
            {c ? <h1 className="truncate text-[17px] font-semibold tracking-tight">{c.name}</h1> : <Skeleton className="h-5 w-48" />}
            {c?.is_sample && <Badge tone="warning">Sample data</Badge>}
            {days != null && days >= 0 && <Badge tone={days <= 7 ? 'danger' : 'neutral'}><GraduationCap className="size-3" />Exam in {days}d</Badge>}
          </div>
        )}
        <nav className="-mb-px mt-3 flex gap-1 overflow-x-auto" aria-label="Course sections">
          {tabs.map((t) => (
            <NavLink key={t.label} to={t.to} end={t.end} className={({ isActive }) => cn('flex items-center gap-1.5 whitespace-nowrap border-b-2 px-2.5 py-2 text-[13px] font-medium transition-colors [&_svg]:size-3.5', isActive ? 'border-primary text-foreground' : 'border-transparent text-muted-foreground hover:text-foreground')}>
              <t.icon />{t.label}
            </NavLink>
          ))}
        </nav>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto"><Outlet context={{ courseId }} /></div>
    </div>
  )
}
