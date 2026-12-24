import type { Dictionary } from '..'
import { en as n } from '../plural'

export const assistant: Pick<Dictionary, 'assistant'> = {
  assistant: {
    title: 'Assistant', placeholder: 'Ask, or tell me what to do', send: 'Send', stop: 'Stop', newChat: 'New conversation', history: 'Conversations', noHistory: 'No conversations yet', deleteChat: 'Delete conversation',
    hello: 'How can I help?', builtin: 'No model: simple commands work', connect: 'Connect a model', problem: 'A model is chosen but not set up',
    accept: 'Accept', reject: 'No, thanks', acceptAll: (x) => `Accept all ${x}`, applied: 'Done', rejected: 'Declined', undone: 'Undone', failed: 'Did not work', pending: (x) => `${n(x, 'suggestion')} waiting`, stopped: 'The answer was stopped', thinking: 'Thinking',
    ideas: {
      general: ['What is on today?', 'When am I free tomorrow?', 'What is due next?', 'Build a plan'], task: ['Break this task into steps', 'Move it to Friday', 'When do I have time for this?'], course: ['What do I need for a grade of 90?', 'Next due dates in this course', 'Make an exam preparation plan'],
      project: ['What should I do next?', 'Will I make the due date?', 'Add a task: write tests, 2h'], page: ['Summarise this page', 'Turn this into a task list'], plan: ['Find 2 hours this week', 'Free up Friday evening', 'Why does the plan look like this?'],
    },
  },
}
