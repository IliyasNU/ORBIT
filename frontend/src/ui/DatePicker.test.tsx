import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { keys } from '@/api/keys'
import { DatePicker } from './DatePicker'
import { TooltipProvider } from './Tooltip'

const client = new QueryClient({ defaultOptions: { queries: { staleTime: Number.POSITIVE_INFINITY } } })
client.setQueryData(keys.me, { preferences: { locale: 'ru', week_start: 1 } })

beforeAll(() => { globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never })

function Row({ value = '2027-02-05', onChange }: { value?: string | null; onChange: (day: string | null, time: string | null) => void }) {
  const [gone, setGone] = useState(false)
  return (
    <QueryClientProvider client={client}>
      <TooltipProvider>
        {!gone && <DatePicker value={value} time={null} withTime onChange={onChange}><button type="button">date</button></DatePicker>}
        <button type="button" onClick={() => setGone(true)}>leave</button>
      </TooltipProvider>
    </QueryClientProvider>
  )
}
const press = (el: Element, key: string) => fireEvent.keyDown(el, { key })
const pickFriday = () => fireEvent.click(screen.getByRole('button', { name: /12 февраля/ }))

test('a day and a time are handed over together, once, when the picker closes', () => {
  const onChange = vi.fn()
  render(<Row onChange={onChange} />)
  fireEvent.click(screen.getByText('date'))
  pickFriday()
  expect(onChange).not.toHaveBeenCalled()
  const time = screen.getByLabelText('Время')
  fireEvent.change(time, { target: { value: '18:30' } })
  fireEvent.blur(time)
  press(time, 'Escape')
  expect(onChange.mock.calls).toEqual([['2027-02-12', '18:30']])
})

test('Enter after the time ends the choice', () => {
  const onChange = vi.fn()
  render(<Row onChange={onChange} />)
  fireEvent.click(screen.getByText('date'))
  pickFriday()
  const time = screen.getByLabelText('Время')
  fireEvent.change(time, { target: { value: '9' } })
  press(time, 'Enter')
  expect(onChange.mock.calls).toEqual([['2027-02-12', '09:00']])
  expect(screen.queryByLabelText('Время')).toBeNull()
})

test('nothing is lost when the row goes away with an open picker', () => {
  const onChange = vi.fn()
  render(<Row onChange={onChange} />)
  fireEvent.click(screen.getByText('date'))
  pickFriday()
  fireEvent.click(screen.getByText('leave'))
  expect(onChange.mock.calls).toEqual([['2027-02-12', null]])
})

test('looking without choosing changes nothing', () => {
  const onChange = vi.fn()
  render(<Row onChange={onChange} />)
  fireEvent.click(screen.getByText('date'))
  press(screen.getByLabelText('Время'), 'Escape')
  expect(onChange).not.toHaveBeenCalled()
})
