import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api, ApiError, type S } from './client'

const qk = {
  config: ['config'] as const,
  courses: ['courses'] as const,
  course: (id: string) => ['course', id] as const,
  docs: (id: string) => ['docs', id] as const,
  cards: (id: string) => ['cards', id] as const,
  queue: (id: string) => ['queue', id] as const,
  cardStats: (id: string) => ['cardStats', id] as const,
  exams: (id: string) => ['exams', id] as const,
  exam: (id: string) => ['exam', id] as const,
  mastery: (id: string) => ['mastery', id] as const,
  recs: (id: string) => ['recs', id] as const,
  graph: (id: string) => ['graph', id] as const,
  concept: (id: string) => ['concept', id] as const,
  plan: (id: string) => ['plan', id] as const,
  analytics: (id: string) => ['analytics', id] as const,
  overview: ['overview'] as const,
  convs: (id: string) => ['convs', id] as const,
  conv: (id: string) => ['conv', id] as const,
}
export { qk }

export function errMessage(e: unknown): string {
  return e instanceof ApiError || e instanceof Error ? e.message : 'Something went wrong'
}

/** Invalidate everything derived from learning activity in a course. */
export function invalidateLearning(qc: QueryClient, courseId: string) {
  for (const k of [qk.mastery(courseId), qk.recs(courseId), qk.analytics(courseId), qk.cardStats(courseId), qk.graph(courseId), qk.course(courseId), qk.overview, qk.courses])
    qc.invalidateQueries({ queryKey: k })
}

function useMut<TVars, TData>(fn: (v: TVars) => Promise<TData>, onOk?: (d: TData, v: TVars) => void, successMsg?: string) {
  return useMutation({
    mutationFn: fn,
    onSuccess: (d, v) => {
      if (successMsg) toast.success(successMsg)
      onOk?.(d, v)
    },
    onError: (e) => toast.error(errMessage(e)),
  })
}

// ---------------------------------------------------------------- config / auth
export const useConfig = () => useQuery({ queryKey: qk.config, queryFn: () => api<S['PublicConfig']>('/config'), staleTime: Infinity })

// ---------------------------------------------------------------- courses
export const useCourses = () => useQuery({ queryKey: qk.courses, queryFn: () => api<S['CourseOut'][]>('/courses') })
export const useCourse = (id: string) => useQuery({ queryKey: qk.course(id), queryFn: () => api<S['CourseOut']>(`/courses/${id}`) })
export function useSaveCourse() {
  const qc = useQueryClient()
  return useMut(
    ({ id, body }: { id?: string; body: S['CourseIn'] | S['CoursePatch'] }) =>
      id ? api<S['CourseOut']>(`/courses/${id}`, { method: 'PATCH', body }) : api<S['CourseOut']>('/courses', { method: 'POST', body }),
    (_d, v) => {
      qc.invalidateQueries({ queryKey: qk.courses })
      if (v.id) qc.invalidateQueries({ queryKey: qk.course(v.id) })
    },
  )
}
export function useDeleteCourse() {
  const qc = useQueryClient()
  return useMut((id: string) => api<void>(`/courses/${id}`, { method: 'DELETE' }), () => qc.invalidateQueries({ queryKey: qk.courses }), 'Course deleted')
}

// ---------------------------------------------------------------- documents
export const useDocuments = (courseId: string) =>
  useQuery({
    queryKey: qk.docs(courseId),
    queryFn: () => api<S['DocumentOut'][]>(`/courses/${courseId}/documents`),
    // poll while anything is still being processed
    refetchInterval: (q) => (q.state.data?.some((d) => d.status === 'queued' || d.status === 'processing') ? 1200 : false),
  })
export function useUploadDocument(courseId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData()
      form.append('file', file)
      return api<S['DocumentOut']>(`/courses/${courseId}/documents`, { form })
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: qk.docs(courseId) })
      qc.invalidateQueries({ queryKey: qk.course(courseId) })
    },
    onError: (e, file) => toast.error(`${file.name}: ${errMessage(e)}`),
  })
}
export function useDocumentAction(courseId: string) {
  const qc = useQueryClient()
  const done = () => {
    qc.invalidateQueries({ queryKey: qk.docs(courseId) })
    qc.invalidateQueries({ queryKey: qk.course(courseId) })
  }
  return {
    remove: useMut((id: string) => api<void>(`/documents/${id}`, { method: 'DELETE' }), done, 'Document deleted'),
    reprocess: useMut((id: string) => api<S['DocumentOut']>(`/documents/${id}/reprocess`, { method: 'POST' }), done),
  }
}
export const useChunk = (id: string | null) =>
  useQuery({ queryKey: ['chunk', id], queryFn: () => api<S['ChunkContext']>(`/chunks/${id}`), enabled: !!id, staleTime: Infinity })

// ---------------------------------------------------------------- tutor
export const useConversations = (courseId: string) => useQuery({ queryKey: qk.convs(courseId), queryFn: () => api<S['ConversationOut'][]>(`/courses/${courseId}/conversations`) })
export const useConversation = (id: string | null) =>
  useQuery({ queryKey: qk.conv(id ?? ''), queryFn: () => api<S['ConversationDetail']>(`/conversations/${id}`), enabled: !!id })
export function useDeleteConversation(courseId: string) {
  const qc = useQueryClient()
  return useMut((id: string) => api<void>(`/conversations/${id}`, { method: 'DELETE' }), () => qc.invalidateQueries({ queryKey: qk.convs(courseId) }))
}

// ---------------------------------------------------------------- flashcards
export const useCards = (courseId: string) => useQuery({ queryKey: qk.cards(courseId), queryFn: () => api<S['FlashcardOut'][]>(`/courses/${courseId}/flashcards`) })
export const useQueue = (courseId: string) => useQuery({ queryKey: qk.queue(courseId), queryFn: () => api<S['FlashcardQueueItem'][]>(`/courses/${courseId}/flashcards/queue?limit=50`), staleTime: 0, gcTime: 0 })
export const useCardStats = (courseId: string) => useQuery({ queryKey: qk.cardStats(courseId), queryFn: () => api<S['FlashcardStats']>(`/courses/${courseId}/flashcards/stats`) })
export function useCardMutations(courseId: string) {
  const qc = useQueryClient()
  const refresh = () => {
    qc.invalidateQueries({ queryKey: qk.cards(courseId) })
    invalidateLearning(qc, courseId)
  }
  return {
    create: useMut((body: S['FlashcardIn']) => api<S['FlashcardOut']>(`/courses/${courseId}/flashcards`, { body }), refresh, 'Card added'),
    update: useMut(({ id, body }: { id: string; body: S['FlashcardPatch'] }) => api<S['FlashcardOut']>(`/flashcards/${id}`, { method: 'PATCH', body }), refresh, 'Card updated'),
    remove: useMut((id: string) => api<void>(`/flashcards/${id}`, { method: 'DELETE' }), refresh),
    generate: useMut((body: S['FlashcardGenIn']) => api<S['FlashcardGenOut']>(`/courses/${courseId}/flashcards/generate`, { body }), refresh),
    review: useMutation({
      mutationFn: ({ id, quality }: { id: string; quality: number }) => api<S['ReviewOut']>(`/flashcards/${id}/review`, { body: { quality } }),
      onSuccess: () => invalidateLearning(qc, courseId),
      onError: (e) => toast.error(errMessage(e)),
    }),
  }
}

// ---------------------------------------------------------------- exams
export const useExams = (courseId: string) => useQuery({ queryKey: qk.exams(courseId), queryFn: () => api<S['ExamOut'][]>(`/courses/${courseId}/exams`) })
export const useExam = (id: string) => useQuery({ queryKey: qk.exam(id), queryFn: () => api<S['ExamOut']>(`/exams/${id}`) })
export function useExamMutations(courseId: string) {
  const qc = useQueryClient()
  return {
    generate: useMut((body: S['ExamGenIn']) => api<S['ExamOut']>(`/courses/${courseId}/exams/generate`, { body }), () => qc.invalidateQueries({ queryKey: qk.exams(courseId) })),
    start: useMut((id: string) => api<S['ExamOut']>(`/exams/${id}/start`, { method: 'POST' }), (d) => qc.setQueryData(qk.exam(d.id), d)),
    submit: useMut(
      ({ id, answers }: { id: string; answers: S['AnswerIn'][] }) => api<S['ExamOut']>(`/exams/${id}/submit`, { body: { answers } }),
      (d) => {
        qc.setQueryData(qk.exam(d.id), d)
        qc.invalidateQueries({ queryKey: qk.exams(courseId) })
        invalidateLearning(qc, courseId)
      },
    ),
    remove: useMut((id: string) => api<void>(`/exams/${id}`, { method: 'DELETE' }), () => qc.invalidateQueries({ queryKey: qk.exams(courseId) })),
  }
}

// ---------------------------------------------------------------- insights
export const useMastery = (courseId: string) => useQuery({ queryKey: qk.mastery(courseId), queryFn: () => api<S['TopicOut'][]>(`/courses/${courseId}/mastery`) })
export const useRecs = (courseId: string) => useQuery({ queryKey: qk.recs(courseId), queryFn: () => api<S['Recommendation'][]>(`/courses/${courseId}/recommendations`) })
export const useGraph = (courseId: string) => useQuery({ queryKey: qk.graph(courseId), queryFn: () => api<S['GraphOut']>(`/courses/${courseId}/graph`) })
export const useConcept = (id: string | null) => useQuery({ queryKey: qk.concept(id ?? ''), queryFn: () => api<S['ConceptDetail']>(`/concepts/${id}`), enabled: !!id })
export function useBuildGraph(courseId: string) {
  const qc = useQueryClient()
  return useMut(() => api<S['GraphBuildOut']>(`/courses/${courseId}/graph/build`, { method: 'POST' }), () => invalidateLearning(qc, courseId))
}
export const usePlan = (courseId: string) => useQuery({ queryKey: qk.plan(courseId), queryFn: () => api<S['PlanOut'] | null>(`/courses/${courseId}/plans/current`) })
export function usePlanMutations(courseId: string) {
  const qc = useQueryClient()
  const refresh = () => {
    qc.invalidateQueries({ queryKey: qk.plan(courseId) })
    qc.invalidateQueries({ queryKey: qk.overview })
    qc.invalidateQueries({ queryKey: qk.analytics(courseId) })
  }
  return {
    create: useMut((body: S['PlanIn']) => api<S['PlanOut']>(`/courses/${courseId}/plans`, { body }), refresh, 'Study plan created'),
    remove: useMut((id: string) => api<void>(`/plans/${id}`, { method: 'DELETE' }), refresh),
    setStatus: useMut(({ id, status }: { id: string; status: 'pending' | 'done' | 'skipped' }) => api<S['SessionOut']>(`/sessions/${id}`, { method: 'PATCH', body: { status } }), refresh),
  }
}
export const useAnalytics = (courseId: string) => useQuery({ queryKey: qk.analytics(courseId), queryFn: () => api<S['AnalyticsOut']>(`/courses/${courseId}/analytics`) })
export const useOverview = () => useQuery({ queryKey: qk.overview, queryFn: () => api<S['OverviewOut']>('/analytics/overview') })
export function useSeedDemo() {
  const qc = useQueryClient()
  return useMut(() => api<S['DemoSeedOut']>('/demo/seed', { method: 'POST' }), () => {
    qc.invalidateQueries()
  })
}
