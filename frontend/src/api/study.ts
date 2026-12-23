import { useMutation, useQuery } from '@tanstack/react-query'
import { queryClient, refresh } from '@/app/query'
import { t } from '@/i18n'
import { toast } from '@/ui/Feedback'
import { data, http, type Schemas } from './client'
import { keys } from './keys'
import type { CourseDetail, Material } from './types'

export const useCourse = (id: string) =>
  useQuery({ queryKey: keys.course(id), queryFn: () => data(http.GET('/api/courses/{course_id}', { params: { path: { course_id: id } } })) })

const after = () => refresh('course', 'courses', 'goals', 'insights')

export const useCreateCourse = () =>
  useMutation({ mutationFn: (body: Partial<Schemas['CourseIn']> & { title: string }) => data(http.POST('/api/courses', { body: body as never })), onSuccess: after })

export const useUpdateCourse = (id: string) =>
  useMutation({
    mutationFn: (body: Partial<Schemas['CoursePatch']>) => data(http.PATCH('/api/courses/{course_id}', { params: { path: { course_id: id } }, body: body as never })),
    onMutate: (body) => {
      const before = queryClient.getQueryData<CourseDetail>(keys.course(id))
      if (before) queryClient.setQueryData(keys.course(id), { ...before, course: { ...before.course, ...body } })
      return () => queryClient.setQueryData(keys.course(id), before)
    },
    onError: (_e, _v, rollback) => rollback?.(),
    onSettled: after,
  })

export const useSaveComponents = (id: string) =>
  useMutation({ mutationFn: (body: Schemas['ComponentIn'][]) => data(http.PUT('/api/courses/{course_id}/components', { params: { path: { course_id: id } }, body })), onSuccess: () => refresh('course', 'courses', 'tasks', 'task') })

export const useDeleteCourse = () =>
  useMutation({
    mutationFn: ({ id }: { id: string; title: string }) => data(http.DELETE('/api/courses/{course_id}', { params: { path: { course_id: id } } })),
    onSuccess: (_d, { id, title }) => {
      const all = () => refresh('courses', 'course', 'tasks', 'events', 'today', 'blocks', 'plan-status')
      toast.undo(t().common.deleted(title), () => void data(http.POST('/api/courses/{course_id}/restore', { params: { path: { course_id: id } } })).then(all, toast.error))
      return all()
    },
  })

type Scope = { course_id?: string; project_id?: string; task_id?: string }
export const useMaterials = (scope: Scope, enabled = true) =>
  useQuery({ queryKey: keys.materials(scope as Record<string, string>), enabled, queryFn: () => data(http.GET('/api/materials', { params: { query: scope } })) })

const afterMaterial = () => refresh('materials', 'course', 'wishlist')
export const useAddMaterial = () =>
  useMutation({ mutationFn: (body: Partial<Schemas['MaterialIn']> & { title: string }) => data(http.POST('/api/materials', { body: body as never })), onSuccess: afterMaterial })
export const useUpdateMaterial = () =>
  useMutation({ mutationFn: ({ id, ...body }: Partial<Material> & { id: string }) => data(http.PATCH('/api/materials/{material_id}', { params: { path: { material_id: id } }, body: body as never })), onSuccess: afterMaterial })
export const useDeleteMaterial = () =>
  useMutation({ mutationFn: (id: string) => data(http.DELETE('/api/materials/{material_id}', { params: { path: { material_id: id } } })), onSuccess: afterMaterial })

export const useSaveTerm = () =>
  useMutation({
    mutationFn: ({ id, ...body }: Schemas['TermIn'] & { id?: string }) =>
      id ? data(http.PUT('/api/terms/{term_id}', { params: { path: { term_id: id } }, body })) : data(http.POST('/api/terms', { body })),
    onSuccess: () => refresh('terms', 'courses', 'events', 'forecast', 'today'),
  })
