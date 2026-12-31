import type { Dictionary } from '..'
import { en as n } from '../plural'

export const settings: Pick<Dictionary, 'settings'> = {
  settings: {
    title: 'Settings', sections: { sync: 'Sync', profile: 'Profile', planning: 'Rhythm & plan', notifications: 'Notifications', workspace: 'Areas & sections', calendars: 'Calendars', assistant: 'Assistant', data: 'Data' },
    profile: {
      name: 'Name', email: 'Email', language: 'Language', theme: 'Theme', timezone: 'Time zone', weekStart: 'Week starts on', monday: 'Monday', sunday: 'Sunday', password: 'Password', changePassword: 'Change password', current: 'Current password', next: 'New password', passwordChanged: 'Password changed, other devices were signed out',
      sessions: 'Signed in on', thisDevice: 'this device', endSession: 'End', lastUsed: (d) => `last used ${d}`,
    },
    twoFactor: {
      title: 'Two-step sign-in', hint: 'Asks for a code from your phone besides the password', left: (x) => (x ? `On. ${n(x, 'recovery code')} left` : 'On. No recovery codes left: turn it off and on again to get new ones'), turnOn: 'Turn on', turnOff: 'Turn off', isOff: 'The password alone is enough now', wrongPassword: 'Wrong password',
      about: 'When you sign in, ORBIT will ask for a code from an authenticator app: Google Authenticator, Microsoft Authenticator, 1Password or another one. First confirm that it is you.',
      scan: 'Add ORBIT to the app', scanText: 'Scan the picture with the authenticator app and enter the code it shows.', manual: 'Or type the key by hand',
      codes: 'Recovery codes', codesText: 'Two-step sign-in is on. If your phone gets lost, one of these codes lets you in. Save them now: they will not be shown again.', codesSaved: 'I have saved them', download: 'Download as a file',
      turnOffTitle: 'Turn off two-step sign-in', turnOffText: 'The password alone will be enough to sign in.',
    },
    rhythm: {
      day: 'Day', wake: 'Wake up', sleep: 'Sleep', windows: 'When it is good to work', windowsHint: 'Drag along a line to add time. Planning never leaves these limits.', copy: 'Use Monday for all weekdays', free: 'day off', total: (a, b) => `Up to ${b} of focused work a week, within ${a} of windows`,
      focus: 'Focused work per day', focusHint: 'ORBIT never plans more, even if there is time', block: 'Comfortable stretch', blockHint: 'Large tasks are split into parts of this length', peak: 'Best time to think', peaks: { morning: 'Morning', afternoon: 'Afternoon', evening: 'Evening', any: 'Any time' }, removeWindow: 'Remove this stretch',
      autopilot: 'When the plan drifts from life', autopilots: { off: 'Do nothing', suggest: 'Suggest a fix', auto: 'Fix it quietly' }, autopilotHints: { off: 'The plan only changes by hand', suggest: 'A quiet hint on Today, you decide', auto: 'Small fixes are applied at once and can be undone' },
      more: 'Fine tuning', buffer: 'Break between blocks', horizon: 'Plan ahead for', days: (x) => n(x, 'day'), margin: 'Finish before the due date by', stretch: 'Allow fuller days before a deadline', stretchHint: 'By a quarter at most', estimates: 'How long things usually take', estimatesHint: 'For tasks without a duration',
    },
    notify: {
      enabled: 'Send notifications', enabledHint: 'Only what matters, never more per day than you set', push: 'On this device', pushHint: 'Arrive even when ORBIT is closed', pushBlocked: 'The browser blocks notifications. Allow them in the site settings', desktop: 'Reminders appear on the desktop while ORBIT is open. A minimised window counts too.', pushUnsupported: 'This browser does not support notifications. On iPhone, add ORBIT to the Home Screen first', test: 'Test', testSent: 'Sent', testFailed: 'Could not be delivered',
      digest: 'Morning summary', digestHint: 'What today holds, when there is something to say', events: 'Before classes and events', lead: (m) => `${m} before`, blocks: 'Before planned blocks', deadlines: 'About upcoming due dates', deadlinesHint: 'Once per task, if it is not done yet', before: (x) => `${n(x, 'day')} before`, review: 'Weekly review', reviewHint: 'On the last evening of the week', quiet: 'Quiet hours', cap: 'At most per day',
    },
    workspace: { areas: 'Areas of life', areasHint: 'Give tasks a colour and show balance', addArea: 'Add an area', newArea: 'New area', modules: 'Sections', modulesHint: 'Hide what you do not need, the data stays', module: { study: 'Courses', projects: 'Projects', roadmaps: 'Roadmaps', rhythm: 'Goals & habits', insights: 'Insights', wishlist: 'Wishlist' }, welcomeBack: 'Help me return after a break', welcomeBackHint: 'After five days away', recommendations: 'Recommendations in insights' },
    calendars: {
      sources: 'External calendars', sourcesHint: 'Google, Outlook, Apple, Moodle, Canvas: paste the iCal address. Events are read-only and the plan works around them.', url: 'Calendar address (iCal)', name: 'Name', add: 'Connect', sync: 'Refresh', synced: (d) => `updated ${d}`, busy: 'Takes time', remove: 'Disconnect', none: 'Nothing connected yet',
      feed: 'ORBIT in your calendar', feedHint: 'A private link that lets your phone or Google Calendar show classes, plan and due dates. Anyone with the address can see the schedule, so do not share it.', create: 'Create a link', rotate: 'Change the link', revoke: 'Disable the link', copyLink: 'Copy',
    },
    ai: {
      enabled: 'Turn on the assistant', enabledHint: 'Works without a model too: it understands simple commands', provider: 'Model', providers: { server: 'As set on the server', anthropic: 'Anthropic', openai: 'OpenAI-compatible', none: 'No model' }, providerHints: { server: 'Set by the administrator', anthropic: 'Needs an API key', openai: 'OpenAI, OpenRouter, Ollama, LM Studio and others', none: 'Built-in commands only, nothing leaves the server' },
      model: 'Model name', modelHint: 'Empty: the default', baseUrl: 'API address', key: 'API key', keySaved: 'A key is saved', keyHint: 'Stored encrypted and never shown', removeKey: 'Remove key', connection: 'Connection to the model', test: 'Test', ok: 'Connected', noTools: 'This model can only talk, it cannot change the workspace', approvals: 'Changes', approval: { confirm: 'Always ask', auto_safe: 'Add right away' }, approvalHints: { confirm: 'Every change waits for your consent', auto_safe: 'New things are added at once, the rest asks first. Everything can be undone' },
      imports: 'Help with import', importsHint: 'The model refines what the rules found. The document text is sent to the provider',
    },
    sync: {
      state: 'Sync', live: 'On', paused: 'Waiting for a connection', liveHint: 'Changes show at once on every device where ORBIT is open', pausedHint: 'Everything is brought up to date as soon as the connection is back',
      address: 'Address of ORBIT', addressHint: 'Open it in a browser on a phone, a tablet or another computer and sign in to the same account. In the ORBIT program: Settings → Sync → Connect.', addressHere: 'This address works on this computer only. To use ORBIT on other devices, it needs a server.',
      install: 'Install as an app', installHint: 'A window and an icon of its own, without an app store', installApple: 'In Safari tap Share, then Add to Home Screen', installAction: 'Install',
      local: 'On this computer only', localHint: 'Connect the program to your ORBIT server, and the same workspace opens in a browser on your phone, tablet and any computer', connect: 'Connect', connectText: 'You need the address of your ORBIT server. On other devices it opens in the browser.',
      data: 'Data of this computer', bring: 'Bring along', leave: 'Leave here', bringNew: 'Everything that is here will appear in the new account', bringHint: 'It is added to what the account already holds', leaveHint: 'It stays in the program and returns when you disconnect from the server',
      disconnect: 'Disconnect from the server', disconnectHint: 'The program works on its own again, without a server', disconnectAction: 'Disconnect', disconnectText: 'The account on the server stays, with everything in it.', after: 'Continue on this computer with', take: 'All data of the server', old: 'The earlier data', takeHint: 'Replaces what was kept here before. A copy of the earlier data stays in the folder of the program', oldHint: 'What was here before you connected',
    },
    data: {
      export: 'Download everything', exportHint: 'An archive with all data, files and pages in Markdown', exportAction: 'Download archive', csv: 'Tasks as CSV', restore: 'Restore from an archive', restoreHint: 'An ORBIT archive from this or another server', merge: 'Add to what is here', replace: 'Replace everything', restored: 'Archive restored', chooseArchive: 'Choose archive', storage: (a) => `Files take up ${a}`,
      trash: 'Trash', trashHint: 'Deleted items are kept for 30 days', trashEmpty: 'The trash is empty', emptyTrash: 'Empty trash', emptyTrashText: 'Everything in the trash will be deleted for good.', until: (d) => `until ${d}`,
      sample: 'Example', sampleHint: 'A ready workspace to look around', addSample: 'Add the example', removeSample: 'Remove the example', clear: 'Clear the workspace', clearText: 'All courses, tasks, pages, files and plans will be deleted. The account stays. The data can only be brought back from an archive.', deleteAccount: 'Delete account', deleteText: 'The account and all its data will be deleted for good.', confirmPassword: 'Password to confirm',
    },
  },
}
