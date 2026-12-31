import { en as n } from '../plural'
import type { Dictionary } from '..'

export const common: Pick<Dictionary, 'common' | 'dates' | 'hues' | 'kinds' | 'priorities' | 'statuses' | 'nav' | 'errors'> = {
  common: {
    save: 'Save', cancel: 'Cancel', close: 'Close', delete: 'Delete', undo: 'Undo', restore: 'Restore', edit: 'Edit', add: 'Add',
    create: 'Create', done: 'Done', back: 'Back', next: 'Next', skip: 'Skip', more: 'More', open: 'Open', copy: 'Copy', copied: 'Copied',
    duplicate: 'Duplicate', rename: 'Rename', color: 'Colour', icon: 'Icon', search: 'Search', all: 'All', none: 'None', retry: 'Try again', loading: 'Loading',
    prevMonth: 'Previous month', nextMonth: 'Next month', untitled: 'Untitled', saved: 'Saved', saving: 'Saving', showMore: 'Show more', showLess: 'Show less',
    title: 'Title', description: 'Description', optional: 'optional', yes: 'Yes', no: 'No', on: 'On', off: 'Off', today: 'Today', select: 'Select',
    deleted: (what) => `“${what}” moved to trash`,
    minutes: (x) => n(x, 'minute'), tasks: (x) => n(x, 'task'), days: (x) => n(x, 'day'), weeks: (x) => n(x, 'week'),
    of: (a, b) => `${a} of ${b}`,
  },
  dates: {
    today: 'Today', tomorrow: 'Tomorrow', weekend: 'Weekend', nextWeek: 'Next Monday', typeHint: 'fri, 15 Feb, in 3 days', time: 'Time', noTime: 'No time',
    clear: 'Clear date', noDate: 'No due date', date: 'Date', inDays: (x) => `in ${n(x, 'day')}`, ago: (x) => `${n(x, 'day')} ago`,
  },
  hues: {
    blue: 'Blue', teal: 'Teal', violet: 'Violet', orange: 'Orange', green: 'Green', pink: 'Pink', amber: 'Amber', red: 'Red', cyan: 'Cyan', slate: 'Grey',
  },
  kinds: {
    task: 'Task', assignment: 'Assignment', lab: 'Lab', reading: 'Reading', quiz: 'Quiz', exam: 'Exam', project: 'Project work', presentation: 'Presentation',
    step: 'Step', habit: 'Habit', class: 'Class', event: 'Event', work: 'Work', meeting: 'Meeting', personal: 'Personal', workout: 'Workout',
  },
  priorities: ['No priority', 'Low', 'Medium', 'High'],
  statuses: { todo: 'To do', doing: 'In progress', done: 'Done', dropped: 'Dropped' },
  nav: {
    offline: 'Offline', offlineSaved: (when) => `Offline. Data from ${when}`, 
    today: 'Today', plan: 'Plan', tasks: 'Tasks', courses: 'Courses', projects: 'Projects', roadmaps: 'Roadmaps', goals: 'Goals & habits', insights: 'Insights', wishlist: 'Wishlist',
    pages: 'Pages', settings: 'Settings', assistant: 'Assistant', import: 'Import', notifications: 'Notifications', trash: 'Trash', favorites: 'Favourites',
    search: 'Search and commands', add: 'Add', newPage: 'New page', newCourse: 'New course', newProject: 'New project', newRoadmap: 'New roadmap', collapse: 'Hide sidebar',
    expand: 'Show sidebar', menu: 'Menu', signOut: 'Sign out', theme: 'Theme', light: 'Light', dark: 'Dark', system: 'Match system', help: 'Keyboard shortcuts', skip: 'Skip to content',
    keys: { everywhere: 'Everywhere', go: 'Go to', plan: 'In the plan', list: 'In a task list', shift: 'Earlier, later', today: 'Back to today', views: 'Day, week, month, term', event: 'New event', build: 'Build or repair the plan', walk: 'Between tasks', open: 'Open', done: 'Mark as done', select: 'Select several', find: 'Find in the list', remove: 'Delete' },
    account: 'Account',
  },
  errors: {
    address_not_secure: 'The address has to begin with https://', server_unreachable: 'Nobody answers at this address. Check it and the connection', not_orbit: 'This address is not ORBIT', server_too_old: 'The server has an old version of ORBIT. Update it first', unsupported_version: 'The versions of the program and the server do not fit together. Update the older one',
    series_only: 'This can only be changed for the whole series.',
    offline: 'The server cannot be reached', 
    action_closed: 'This suggestion has already been decided', ai_billing: 'The AI provider account is out of credit', ai_model_not_found: 'The provider does not offer this model', assistant_busy: 'The assistant is still answering', assistant_off: 'The assistant is turned off in the settings', base_version_required: 'This page is out of date, please reload it', conflict: 'This has changed somewhere else. Please reload', error: 'That did not work. Please try again', forbidden: 'No access', import_applied: 'This document has already been added', import_not_applicable: 'This document has already been added or removed', import_not_applied: 'This import has already been undone', invalid_content: 'The page content could not be saved', invalid_push_keys: 'The browser sent unsuitable keys', invalid_view: 'The view cannot be set up like this', not_a_database: 'This is a page, not a database', not_a_row: 'This is not a database row', not_in_trash: 'This is no longer in the trash', nothing_to_import: 'Add a file or some text', nothing_to_parse: 'The document contains no text', parse_failed: 'The document could not be read', push_not_subscribed: 'Notifications are not turned on for this device', reminder_in_past: 'That time has already passed', reminder_needs_deadline: 'Give the task a due date first', reminder_needs_subject: 'What should the reminder be about?', reminder_needs_time: 'When should the reminder come?', rows_are_not_templates: 'A database row cannot be a template', sample_exists: 'The example is already there', samples_missing: 'The server has no example files', too_many_files: 'Up to 20 files can be added at once', unknown_property: 'This property no longer exists',
    unknown: 'Something went wrong. Please try again', server: 'The server could not respond. Nothing is lost, please try again', network: 'No connection to the server. The change was not saved',
    not_found: 'Not found: it may have been deleted', validation: 'Please check the fields', bad_credentials: 'Wrong email or password', code_needed: 'A code from the authenticator app is needed', bad_code: 'That code did not work. Take a new one and try again', two_factor_on: 'Two-step sign-in is already on', email_taken: 'This email is already in use',
    signup_closed: 'Registration is closed on this server', too_many_attempts: 'Too many attempts. Please wait a few minutes', unauthenticated: 'Please sign in again',
    dependency_cycle: 'That would create a circular dependency', columns_incomplete: 'At least one starting and one finishing column is needed', duplicate_column: 'This column already exists',
    proposal_closed: 'This proposal is out of date. Build a new one', invalid_range: 'The end must be after the start', readonly_event: 'Events from an external calendar are edited where they were created',
    page_conflict: 'This page was changed in another window', unreadable_file: 'The file could not be read', scanned_pdf: 'This PDF contains only images. Paste the text instead',
    unsupported_file: 'This format is not supported yet', file_too_large: 'The file is too large', request_too_large: 'Too much data at once', too_many_calendars: 'You can subscribe to at most 20 calendars', invalid_calendar_url: 'That does not look like a calendar address', calendar_unreachable: 'The calendar does not respond at this address',
    calendar_too_large: 'The calendar is too large', not_a_calendar: 'There is no calendar at this address', cross_origin: 'The request was blocked for security reasons',
    ai_auth: 'The provider rejected the key', ai_rate_limited: 'The provider asks to wait', ai_unavailable: 'The provider is unavailable right now', ai_refused: 'The model declined to answer',
    ai_key_missing: 'The API key is missing', ai_model_missing: 'The model is missing', ai_address_not_allowed: 'This address cannot be used', invalid_push_endpoint: 'The browser sent an unsuitable address', push_unreachable: 'The notification service is unavailable', file_missing: 'The file is not in the storage', bad_upload: 'The file did not upload, please try again', 
    ai_too_long: 'The answer became too long', ai_bad_response: 'The provider sent an unexpected answer', invalid_preferences: 'This value does not work', focus_needs_task: 'Pick a task to focus on',
    bad_archive: 'This is not an ORBIT archive, or it is damaged', invalid_archive: 'This is not an ORBIT archive, or it is damaged. Nothing was changed', page_cycle: 'A page cannot be placed inside itself', invalid_parent: 'It cannot be moved here', page_too_large: 'The page is too large, please split it',
    too_many_rows: 'Too many rows for one table', too_many_columns: 'Too many columns', too_many_pages: 'Too many pages', not_a_csv: 'This is not a CSV table', empty_csv: 'The file has no rows', file_empty: 'The file is empty', file_in_use: 'The file is used on pages', invalid_value: 'This value does not fit the property',
  },
}
