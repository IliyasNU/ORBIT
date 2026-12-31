import type { Dictionary } from '..'

export const auth: Pick<Dictionary, 'auth'> = {
  auth: {
    signIn: 'Sign in', signUp: 'Create account', email: 'Email', password: 'Password', name: 'What should we call you', passwordHint: 'At least 8 characters',
    welcome: 'Welcome back', firstRun: 'Your ORBIT is ready', firstRunText: 'This account will own the workspace. Your data stays on your own server.',
    toSignUp: 'Create an account', toSignIn: 'I already have an account', tagline: 'Studies, projects and life in one plan',
    codeTitle: 'One more step', codeText: 'Enter the code from the authenticator app on your phone', recoveryText: 'Enter one of your recovery codes. Each works once.', code: 'Code from the app', recovery: 'Recovery code', anyCode: 'Code from the app or a recovery code', useRecovery: 'I do not have my phone', useApp: 'Use the code from the app',
  },
}
