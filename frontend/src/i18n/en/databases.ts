import type { Dictionary } from '..'
import { en as n } from '../plural'

export const databases: Pick<Dictionary, 'databases'> = {
  databases: {
    newEntry: 'New entry', entries: (x) => n(x, 'entry', 'entries'), rowsDeleted: (x) => `${n(x, 'entry', 'entries')} moved to trash`,
    views: { table: 'Table', board: 'Board', list: 'List', calendar: 'Calendar' },
    types: { text: 'Text', number: 'Number', select: 'Select', multi_select: 'Multi-select', date: 'Date', checkbox: 'Checkbox', url: 'Link' },
    name: 'Name', created_at: 'Created', updated_at: 'Edited',
    addView: 'New view', viewName: 'View name', viewDeleted: (name) => `View “${name}” deleted`, changeLayout: 'Change layout', copyOf: (name) => `${name} (copy)`,
    moveLeft: 'Move left', moveRight: 'Move right', moveUp: 'Move up', moveDown: 'Move down',
    search: 'Search entries', filter: 'Filter', findProperty: 'Property', addFilter: 'Add filter', removeFilter: 'Remove filter', clearFilters: 'Clear filters',
    noMatch: 'Nothing matches the filters', notFound: 'Nothing found', clearSearch: 'Clear search', value: 'Value',
    display: 'View options', group: 'Group by', noGroup: 'No grouping', dateBy: 'By date', columnsBy: 'Columns', sort: 'Sort', manual: 'Manual', addSort: 'Add level', removeSort: 'Remove sorting', asc: 'Ascending', desc: 'Descending',
    properties: 'Properties', showAll: 'Show all', hideAll: 'Hide all', show: 'Show', hide: 'Hide', newProperty: 'New property', propertyName: 'Property name', type: 'Type', reorder: 'Reorder',
    deleteProperty: 'Delete property', propertyDeleted: (name) => `Property “${name}” deleted`, retyped: (name, type) => `“${name}” is now ${type.toLowerCase()}`, filterBy: 'Filter by this', groupBy: 'Group by this', insertLeft: 'Insert left', insertRight: 'Insert right', resize: 'Column width',
    options: 'Options', addOption: 'New option', createOption: (x) => `Create “${x}”`, findOption: 'Find or create', optionName: 'Option name', optionDeleted: (name) => `Option “${name}” deleted`, deleteOption: 'Delete option', noOptions: 'Type a name to create an option', editOption: 'Edit option',
    empty: 'Empty', openEntry: 'Open', openPage: 'Open as page', openLink: 'Go to link', copyLink: 'Copy link', insertAbove: 'Insert above', insertBelow: 'Insert below', moveTo: 'Move to',
    selected: (x) => `${x.toLocaleString('en-GB')} selected`, selectRow: 'Select entry', selectAll: 'Select all', selectMode: 'Select entries', clearSelection: 'Clear selection', setValue: 'Set property', rowMenu: 'Drag or open menu',
    sorted: 'The order is set by sorting', pasted: (x) => `Pasted ${n(x, 'cell')}`, cleared: (x) => `Cleared ${n(x, 'cell')}`,
    importCsv: 'Import CSV', exportCsv: 'Export CSV', imported: (x) => `Added ${n(x, 'entry', 'entries')}`, importedProps: (names) => `New properties: ${names}`, unread: (x) => `Could not read ${n(x, 'cell')}`,
    noValue: 'Not set', checked: 'Checked', unchecked: 'Unchecked',
    boardNeeds: 'A board needs columns', boardNeedsText: 'Columns are the options of a property, such as a status', addStatus: 'Add “Status”', status: 'Status', statuses: ['To do', 'In progress', 'Done'],
    calendarNeeds: 'A calendar needs a date', calendarNeedsText: 'Entries appear on the days given in this property', addDate: 'Add a date', undated: 'No date', undatedHint: 'Drag an entry onto a day', more: (x) => `${x} more`, nothingOnDay: 'Nothing on this day', addOnDay: 'Add on this day',
    emptyTitle: 'No entries yet', emptyText: 'Add the first one or bring a table from a CSV file', prev: 'Previous entry', next: 'Next entry', today: 'Today',
    ops: {
      text: { contains: 'contains', not_contains: 'does not contain', is: 'is', is_not: 'is not', empty: 'is empty', not_empty: 'is not empty', gt: '', gte: '', lt: '', lte: '' },
      number: { is: '=', is_not: '≠', gt: '>', gte: '≥', lt: '<', lte: '≤', empty: 'is empty', not_empty: 'is not empty', contains: '', not_contains: '' },
      select: { is: 'is any of', is_not: 'is none of', contains: 'has any of', not_contains: 'has none of', empty: 'is not set', not_empty: 'is set', gt: '', gte: '', lt: '', lte: '' },
      date: { is: 'on', is_not: '', lt: 'before', lte: 'on or before', gt: 'after', gte: 'on or after', empty: 'has no date', not_empty: 'has a date', contains: '', not_contains: '' },
    },
  },
}
