import { BookOpen, MoreHorizontal, Pencil, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { S } from '@/api/client'
import { useCourses, useDeleteCourse, useSaveCourse } from '@/api/hooks'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { DropdownContent, DropdownItem, DropdownMenu, DropdownTrigger } from '@/components/ui/dropdown'
import { Field, Input, Textarea } from '@/components/ui/form'
import { Badge, EmptyState, ErrorState, PageHeader, Panel, Progress, Skeleton } from '@/components/ui/misc'
import { daysUntil, pct } from '@/lib/utils'

const COLORS = ['#327468', '#0ea5e9', '#10b981', '#f59e0b', '#ec4899', '#8b5cf6', '#64748b']

export function CourseDialog({ open, onOpenChange, course }: { open: boolean; onOpenChange: (o: boolean) => void; course?: S['CourseOut'] }) {
  const save = useSaveCourse()
  const [name, setName] = useState(course?.name ?? '')
  const [description, setDescription] = useState(course?.description ?? '')
  const [color, setColor] = useState(course?.color ?? COLORS[0])
  const [examDate, setExamDate] = useState(course?.exam_date ?? '')
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={course ? 'Edit course' : 'New course'} description="A course groups your documents, flashcards, exams and progress.">
        <form className="space-y-3" onSubmit={(e) => {
          e.preventDefault()
          save.mutate({ id: course?.id, body: { name, description, color, exam_date: examDate || null } }, { onSuccess: () => onOpenChange(false) })
        }}>
          <Field label="Name" htmlFor="cname"><Input id="cname" required autoFocus maxLength={160} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Organic Chemistry" /></Field>
          <Field label="Description" htmlFor="cdesc"><Textarea id="cdesc" value={description} onChange={(e) => setDescription(e.target.value)} rows={2} /></Field>
          <Field label="Exam date (optional)" htmlFor="cexam"><Input id="cexam" type="date" value={examDate ?? ''} onChange={(e) => setExamDate(e.target.value)} /></Field>
          <div>
            <p className="mb-1.5 text-xs font-medium text-muted-foreground">Colour</p>
            <div className="flex gap-2" role="radiogroup" aria-label="Course colour">
              {COLORS.map((c) => <button type="button" key={c} role="radio" aria-checked={color === c} aria-label={c} onClick={() => setColor(c)} className="size-6 rounded-full ring-offset-2 ring-offset-surface" style={{ background: c, boxShadow: color === c ? `0 0 0 2px var(--surface), 0 0 0 4px ${c}` : undefined }} />)}
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" variant="primary" loading={save.isPending}>{course ? 'Save' : 'Create course'}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function NewCourseButton({ label = 'New course' }: { label?: string }) {
  const [open, setOpen] = useState(false)
  return (<><Button variant="primary" onClick={() => setOpen(true)}><Plus />{label}</Button>{open && <CourseDialog open onOpenChange={setOpen} />}</>)
}

export function CourseCard({ c }: { c: S['CourseOut'] }) {
  const del = useDeleteCourse()
  const [edit, setEdit] = useState(false)
  const d = daysUntil(c.exam_date)
  const s = c.stats
  return (
    <Panel className="group relative overflow-hidden p-5 transition-colors hover:border-border-strong">
      <div className="flex items-start gap-2">
        <span className="absolute inset-y-0 left-0 w-1" style={{ background: c.color }} />
        <div className="min-w-0 flex-1">
          <Link to={`/courses/${c.id}`} className="block break-words text-base font-semibold after:absolute after:inset-0">{c.name}</Link>
          <p className="mt-1 line-clamp-2 text-[13px] text-muted-foreground">{c.description}</p>
        </div>
        <DropdownMenu>
          <DropdownTrigger asChild><button className="relative z-10 rounded p-1 text-muted-foreground hover:bg-muted" aria-label={`Actions for ${c.name}`}><MoreHorizontal className="size-4" /></button></DropdownTrigger>
          <DropdownContent>
            <DropdownItem onSelect={() => setEdit(true)}><Pencil />Edit</DropdownItem>
            <DropdownItem danger onSelect={() => confirm(`Delete “${c.name}” and everything in it? This cannot be undone.`) && del.mutate(c.id)}><Trash2 />Delete</DropdownItem>
          </DropdownContent>
        </DropdownMenu>
      </div>
      <div className="mt-4 space-y-2">
        <div className="flex justify-between text-xs text-muted-foreground"><span>Topics assessed</span><span className="tabular-nums">{s ? `${s.topics_assessed}/${s.topics}` : '—'}</span></div>
        <Progress value={(s?.progress ?? 0) * 100} />
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5">
        {c.is_sample && <Badge tone="warning">Sample data</Badge>}
        <Badge>{s?.documents_ready ?? 0} docs</Badge>
        {!!s?.flashcards_due && <Badge tone="primary">{s.flashcards_due} due</Badge>}
        {s?.avg_mastery != null && <Badge tone={s.avg_mastery >= 0.7 ? 'success' : s.avg_mastery < 0.5 ? 'danger' : 'neutral'}>{pct(s.avg_mastery)} mastery</Badge>}
        {d != null && d >= 0 && <Badge tone={d <= 7 ? 'danger' : 'neutral'}>exam in {d}d</Badge>}
      </div>
      {edit && <CourseDialog open onOpenChange={setEdit} course={c} />}
    </Panel>
  )
}

export default function CoursesPage() {
  const { data, isLoading, error, refetch } = useCourses()
  return (
    <div className="mx-auto max-w-5xl p-4 md:p-8">
      <PageHeader title="Courses" description="Each course has its own documents, tutor, flashcards and progress." actions={<NewCourseButton />} />
      {error ? <ErrorState error={error} retry={refetch} /> : isLoading ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-40" />)}</div>
      ) : data?.length === 0 ? (
        <EmptyState icon={BookOpen} title="Create your first course" description="Then upload lecture notes or PDFs and start studying with cited answers." action={<NewCourseButton label="Create course" />} />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{data?.map((c) => <CourseCard key={c.id} c={c} />)}</div>
      )}
    </div>
  )
}
