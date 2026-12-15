import { ArrowRight, BookOpen } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis } from 'recharts'
import { useAuth } from '@/stores/auth'
import { useConfig, useOverview, useSeedDemo } from '@/api/hooks'
import { Button } from '@/components/ui/button'
import { ErrorState, PageHeader, Panel, Skeleton } from '@/components/ui/misc'
import { CourseCard, NewCourseButton } from '../course/CoursesPage'
import { ActivityTooltip } from '../analytics/charts'

export default function DashboardPage() {
  const { data, isLoading, error, refetch } = useOverview()
  const user = useAuth((s) => s.user)
  const { data: cfg } = useConfig()
  const seed = useSeedDemo()
  const hour = new Date().getHours()
  const greet = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'
  const first = (user?.display_name || user?.email || '').split(/[ @]/)[0]
  const upcoming = (data?.upcoming_sessions ?? []) as { id: string; course: string; course_id: string; date: string; title: string; minutes: number }[]
  const firstDue = data?.courses.find((c) => (c.stats?.flashcards_due ?? 0) > 0)
  return (
    <div className="mx-auto max-w-5xl p-4 md:p-8">
      <PageHeader title={`${greet}${first ? `, ${first}` : ''}`} description={new Date().toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })} actions={data?.courses.length ? <NewCourseButton /> : null} />
      {error ? <ErrorState error={error} retry={refetch} /> : isLoading || !data ? (
        <div className="space-y-4"><Skeleton className="h-28" /><Skeleton className="h-40" /></div>
      ) : (
        <div className="space-y-8">
          {data.courses.length > 0 && (
          <Panel className="grid overflow-hidden md:grid-cols-[1.2fr_1fr]">
            <div className="flex min-w-0 items-center justify-between gap-2 bg-primary-soft p-6">
              <div className="min-w-0">
                <h2 className="display text-2xl">{data.due_cards ? `${data.due_cards} ${data.due_cards === 1 ? 'card' : 'cards'} due` : 'No cards due'}</h2>
                {firstDue ? (
                  <Button asChild variant="primary" className="mt-3 max-w-full">
                    <Link to={`/courses/${firstDue.id}/flashcards`}>
                      <span className="sm:hidden">Review cards</span><span className="hidden truncate sm:inline">Review {firstDue.name}</span><ArrowRight className="shrink-0" />
                    </Link>
                  </Button>
                ) : <p className="mt-1 text-sm text-muted-foreground">Your review queue is clear.</p>}
              </div>
              <img src="/book.svg" alt="" className="w-1/3 max-w-36" />
            </div>
            <div className="min-w-0 p-6">
              <div className="mb-3 flex flex-wrap justify-between gap-2 text-xs">
                <span className="text-muted-foreground">Activity · Last 30 days</span>
                <span className="font-medium">{data.streak_days}-day streak</span>
              </div>
              <div className="h-16 border-b">
                {data.activity.some((day) => Number(day.total) > 0) ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.activity} margin={{ top: 4, right: 0, bottom: 0, left: 0 }}>
                    <XAxis dataKey="date" hide />
                    <Tooltip content={<ActivityTooltip />} cursor={{ fill: 'var(--muted)' }} />
                    <Bar dataKey="total" fill="var(--primary)" radius={[2, 2, 0, 0]} maxBarSize={8} />
                  </BarChart>
                </ResponsiveContainer>
                ) : <p className="pt-4 text-[13px] text-muted-foreground">Study activity will appear here.</p>}
              </div>
            </div>
          </Panel>
          )}

          {upcoming.length > 0 && (
            <section aria-labelledby="up">
              <h2 id="up" className="display mb-3 text-2xl">Upcoming study sessions</h2>
              <Panel className="divide-y divide-border">
                {upcoming.map((s) => (
                  <Link key={s.id} to={`/courses/${s.course_id}/planner`} className="flex items-center gap-3 px-4 py-2.5 text-[13px] hover:bg-muted/50">
                    <span className="w-20 shrink-0 tabular-nums text-muted-foreground">{new Date(s.date + 'T00:00').toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })}</span>
                    <span className="min-w-0 flex-1 truncate">{s.title}</span>
                    <span className="hidden text-xs text-muted-foreground sm:inline">{s.course}</span>
                    <span className="text-xs tabular-nums text-muted-foreground">{s.minutes}m</span>
                  </Link>
                ))}
              </Panel>
            </section>
          )}

          <section aria-labelledby="cs">
            <h2 id="cs" className={data.courses.length ? "display mb-3 text-2xl" : "sr-only"}>Your courses</h2>
            {data.courses.length === 0 ? (
              <Panel className="flex flex-col items-center gap-3 p-10 text-center">
                <img src="/book.svg" alt="" className="mb-3 w-48" />
                <div><p className="display text-2xl">Start with a course</p><p className="mt-1 text-[13px] text-muted-foreground">Add your notes to make flashcards and practise for exams.</p></div>
                <div className="mt-2 flex flex-wrap justify-center gap-2"><NewCourseButton label="Create course" />{cfg?.demo_mode && <Button onClick={() => seed.mutate()} loading={seed.isPending}><BookOpen />Load sample course</Button>}</div>
              </Panel>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{data.courses.map((c) => <CourseCard key={c.id} c={c} />)}</div>
            )}
            {cfg?.demo_mode && data.courses.length > 0 && !data.courses.some((c) => c.is_sample) && (
              <Button className="mt-3" variant="ghost" onClick={() => seed.mutate()} loading={seed.isPending}><BookOpen />Add sample course</Button>
            )}
          </section>
        </div>
      )}
    </div>
  )
}
