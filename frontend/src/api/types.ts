import type { Schemas } from './client'

export type User = Omit<Schemas['UserOut'], 'preferences'> & { preferences: Preferences }
/** The server always returns the complete document; optional markers only describe partial updates. */
type Complete<T> = T extends readonly unknown[] ? T : T extends object ? { [K in keyof T]-?: Complete<NonNullable<T[K]>> } : T
export type Preferences = Complete<Schemas['Preferences']>
export type Area = Schemas['AreaOut']
export type Term = Schemas['TermOut']
export type Course = Schemas['CourseOut']
export type CourseDetail = Schemas['CourseDetail']
export type Component = Schemas['ComponentOut']
export type Material = Schemas['MaterialOut']
export type Project = Schemas['ProjectOut']
export type ProjectDetail = Schemas['ProjectDetail']
export type Milestone = Schemas['MilestoneOut']
export type Task = Schemas['TaskOut']
export type TaskPatch = Partial<Schemas['TaskPatch']>
export type TaskCreate = Partial<Schemas['TaskCreate']> & { title: string }
export type TaskKind = Task['kind']
export type EventItem = Schemas['EventOut']
export type EventIn = Partial<Schemas['EventIn']> & { title: string; start_at: string; end_at: string }
export type Block = Schemas['BlockOut']
export type Proposal = Schemas['ProposalOut']
export type ProposedBlock = Schemas['ProposedBlock']
export type PlanStatus = Schemas['PlanStatus']
export type Today = Schemas['TodayOut']
export type Focus = Schemas['FocusOut']
export type Habit = Schemas['HabitOut']
export type HabitToday = Schemas['HabitToday']
export type Goal = Schemas['GoalOut']
export type Forecast = Schemas['ForecastOut']
export type Insights = Schemas['InsightsOut']
export type Review = Schemas['ReviewOut']
export type Wishlist = Schemas['WishlistOut']
export type OpenOut = Schemas['OpenOut']
