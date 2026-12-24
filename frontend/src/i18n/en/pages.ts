import type { Dictionary } from '..'
import { en as n } from '../plural'

export const pages: Pick<Dictionary, 'pages'> = {
  pages: {
    text: 'Page text',
    title: 'Pages',
    untitledPlaceholder: 'Untitled',

    newInside: 'New page inside', newDatabaseInside: 'New table inside', newDatabase: 'New table',
    favorite: 'Add to favourites', unfavorite: 'Remove from favourites', copyLink: 'Copy link', expand: 'Expand', removeIcon: 'Remove icon',
    dragHint: 'Use the page menu to move it.', move: 'Move', moveTo: 'Move to', topLevel: 'Top level', findPage: 'Page title', nothingFound: 'Nothing found',
    movedTo: (to) => `Moved · ${to}`,
    becameRow: (page, table) => `“${page}” is now a row of “${table}”`,

    recent: 'Recent', templates: 'Templates', trash: 'Trash', views: 'Section', filter: 'Find by title',
    emptyTitle: 'A place for notes', emptyText: 'Lecture notes, plans, project notes. Pages nest inside each other, and tasks and courses can live right in the text.',
    showMorePages: (x) => `Show ${x} more`,
    ownTemplates: 'Yours', builtInTemplates: 'Ready-made', useTemplate: 'Create page', editTemplate: 'Edit template', removeTemplate: 'Delete template',
    templatesHint: 'Any page can become a template: page menu, “Save as template”.',
    trashEmpty: 'Trash is empty', trashHint: 'Deleted pages can be restored with everything that was in them.', emptyTrash: 'Empty trash',
    deletedAt: (when) => `Deleted ${when}`, withInner: (x) => `and ${n(x, 'page')} inside`, wasIn: (where) => `from “${where}”`,
    deleteForever: 'Delete forever', deleteForeverTitle: (what) => `Delete “${what}” forever?`, emptyTrashTitle: 'Delete everything in the trash forever?',
    deleteForeverText: 'The page, its history and everything inside cannot be brought back.',

    gone: 'This page no longer exists', goneText: 'It may have been deleted forever, or the link is incomplete.', inTrash: 'This page is in the trash', inTrashText: (x) => `“${x}” can go back to where it was.`, allPages: 'All pages',
    link: 'Course or project', unlink: 'Remove link', openLinked: (what) => `Open “${what}”`, changeIcon: 'Change icon',
    fullWidth: 'Full width', history: 'History', saveAsTemplate: 'Save as template', savedAsTemplate: 'Template saved', openTemplates: 'Open templates',
    export: 'Download Markdown', exportTable: 'Download table', print: 'Print',
    isTemplate: 'This is a template: changes appear in new pages, not in the ones already created.',
    backlinks: 'Linked from', startFrom: 'Start from a template', blank: 'or just write',

    saving: 'Saving', saved: 'Saved', offline: 'No connection. The text is kept on this device', notSaved: 'Could not save', retry: 'Try again',
    conflict: 'This page changed in another window', conflictText: 'There is text here that is missing there.', takeTheirs: 'Load the new version', keepMine: 'Keep mine',
    tookTheirs: 'New version loaded', keptMine: 'Your version is kept',

    words: (x) => n(x, 'word'), noVersions: 'One version so far', noVersionsText: 'Earlier versions appear here after edits. You can read and restore them.',
    restoreVersion: 'Restore this version', restored: (when) => `Restored: ${when}`, emptyVersion: 'The page was empty', structure: 'Table columns and views',

    insert: 'Insert', placeholder: 'Write, or press “/” for commands', placeholderHeading: 'Heading', placeholderList: 'Item', placeholderToggle: 'Toggle', placeholderQuote: 'Quote', placeholderCallout: 'Something important',
    toggleEmpty: 'Empty inside. Click to write', toggle: 'Expand or collapse',
    addBelow: 'Insert a block', dragBlock: 'Click for the menu, drag to move', blocks: (x) => n(x, 'block'),
    turnInto: 'Turn into', makeTask: 'Make a task', makeTasks: 'Make tasks', madeTasks: (x) => `${n(x, 'line')} turned into tasks`, moveUp: 'Move up', moveDown: 'Move down', textColor: 'Text colour', background: 'Background', usual: 'Default', noBackground: 'No background',
    bold: 'Bold', italic: 'Italic', underline: 'Underline', strike: 'Strikethrough', codeStyle: 'Code', addLink: 'Link', removeLink: 'Remove link', editLink: 'Edit link', linkField: 'Address or page title',
    linkTo: (what) => `Link to ${what}`, caption: 'Caption', replace: 'Replace', fileName: 'File name', alignLeft: 'Align left', alignCenter: 'Centre', alignRight: 'Align right', openFile: 'Open file',
    outdent: 'Outdent', indent: 'Indent', redo: 'Redo', hideKeyboard: 'Hide keyboard', formatting: 'Formatting',
    chooseFile: 'Choose a file', addImage: 'Choose an image', linkGone: 'deleted', showAll: (x) => `Show all ${x}`,
    createNamed: (title) => `Create page “${title}”`,
    groups: { live: 'From ORBIT', text: 'Text', insert: 'Insert' },
    kinds: {
      paragraph: 'Text', h1: 'Heading', h2: 'Subheading', h3: 'Small heading', check: 'Checklist', bullet: 'Bulleted list', number: 'Numbered list',
      toggle: 'Toggle list', quote: 'Quote', callout: 'Callout', code: 'Code',
    },
    blocksOf: { formula: 'Formula', subpage: 'Page inside', database: 'Table with views', tasks: 'Live task list', pageLink: 'Link to a page', image: 'Image', file: 'File', table: 'Simple table', divider: 'Divider', date: 'Today’s date' },
    callout: { change: 'Callout style', info: 'Note', tip: 'Tip', warning: 'Important' },
    tasksOf: { today: 'Tasks for today', all: 'All tasks', choose: 'Choose a course or project', withDone: 'Including done', onlyOpen: 'Open only' },
  },
}
