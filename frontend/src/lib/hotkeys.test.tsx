import { fireEvent, render } from '@testing-library/react'
import { useHotkeys } from './hotkeys'

function Screen({ onArrow }: { onArrow: () => void }) {
  useHotkeys({ arrowdown: onArrow })
  return <><button type="button" onKeyDown={(e) => e.key === 'ArrowDown' && e.preventDefault()}>row</button><p>text</p></>
}

test('a key that the focused element has handled is not a shortcut as well', () => {
  const onArrow = vi.fn()
  const { getByText } = render(<Screen onArrow={onArrow} />)
  fireEvent.keyDown(getByText('row'), { key: 'ArrowDown', code: 'ArrowDown' })
  expect(onArrow).not.toHaveBeenCalled()
  fireEvent.keyDown(getByText('text'), { key: 'ArrowDown', code: 'ArrowDown' })
  expect(onArrow).toHaveBeenCalledTimes(1)
})
