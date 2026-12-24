import type { Dictionary } from '..'
import { en as n } from '../plural'

export const wishlist: Pick<Dictionary, 'wishlist'> = {
  wishlist: {
    title: 'Wishlist', add: 'New wish', addHint: 'New wish: lamp 12,990', deleted: (what) => `“${what}” deleted`, more: (x) => `${x} more`,
    empty: 'No wishes yet', emptyText: 'Write down what you would like to buy. A wish rests for a while, and then it is clear whether it is still there.',
    budget: 'Monthly budget', setBudget: 'Set a monthly budget', noBudget: 'not set', spent: (month, sum) => `${month}: ${sum} spent of`, spentShort: (month, sum) => `${month}: ${sum} of`, spentOnly: (month, sum) => `${month}: ${sum} spent.`,
    left: (sum) => `${sum} left`, over: (sum) => `${sum} over the budget`, wouldLeave: (sum) => `${sum} would be left`, wouldMiss: (sum) => `${sum} short`,
    settings: 'Budget and advice', currency: 'Currency', pause: 'Pause before buying', pauseHint: 'New wishes rest, necessities do not wait', days: (x) => (x ? n(x, 'day') : 'no pause'), advice: 'Advice', adviceHint: 'When to buy and which books courses need',
    groups: { buy: 'Good to buy', consider: 'Up to you', wait: 'Let it rest', none: '' }, needs: 'Needed for courses', have: 'Have it', haveToast: 'Marked as already there',
    reasons: {
      for_course: (title) => `for “${title}”`, for_other: (title) => `for “${title}”`, needed_by: (d) => `needed by ${d}`, needed_now: 'useful right now', fits_budget: (left) => `in budget, ${left} left`,
      over_budget: (months) => (months === 1 ? 'fits the budget in a month' : `fits the budget in ${n(months, 'month')}`), no_price: 'no price yet', cooling_off: (d) => `rests until ${d}`, still_wanted: 'rested and still wanted',
    },
    buy: 'Bought', letGo: 'Let go', reconsider: 'Back to the list', howMuch: 'How much was it?', paid: 'Paid', price: 'Price', noPrice: 'price', why: 'What it is for',
    need: 'How much it is needed', levels: ['', 'Nice to have', 'Useful', 'Necessary'], neededBy: (d) => `Needed by ${d}`, noDate: 'No date', forNothing: 'Connect', forHint: 'Course, project or goal', link: 'Link', linkHint: 'Link', openLink: 'Open link',
    bought: 'Bought', dropped: 'Let go', boughtFor: (sum) => `Bought for ${sum}`, boughtToast: 'Bought', droppedToast: 'Wish let go', returned: 'Back in the list',
  },
}
