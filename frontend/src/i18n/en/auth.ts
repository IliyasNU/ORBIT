import type { Dictionary } from '..'

export const auth: Pick<Dictionary, 'auth'> = {
  auth: {
    signIn: 'Sign in', signUp: 'Create account', email: 'Email', password: 'Password', name: 'What should we call you', passwordHint: 'At least 8 characters',
    welcome: 'Welcome back', firstRun: 'Your ORBIT is ready', firstRunText: 'This account will own the workspace. Your data stays on your own server.',
    toSignUp: 'Create an account', toSignIn: 'I already have an account', tagline: 'Studies, projects and life in one plan',
  },
}
