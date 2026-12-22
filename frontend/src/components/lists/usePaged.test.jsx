import { act, renderHook } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { usePaged } from './usePaged'

const items = Array.from({ length: 23 }, (_, i) => i + 1)

describe('usePaged', () => {
  it('returns one page of the list and the props for <Pager>', () => {
    const { result } = renderHook(() => usePaged(items, 10))
    expect(result.current.pageItems).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    expect(result.current.pager).toMatchObject({ total: 23, limit: 10, offset: 0 })

    act(() => result.current.pager.onOffset(20))
    expect(result.current.pageItems).toEqual([21, 22, 23])
  })

  it('goes back to the first page when the list shrinks below the current page', () => {
    const { result, rerender } = renderHook(({ list }) => usePaged(list, 10), { initialProps: { list: items } })
    act(() => result.current.pager.onOffset(20))
    rerender({ list: items.slice(0, 5) })
    expect(result.current.pageItems).toEqual([1, 2, 3, 4, 5])
    expect(result.current.pager.offset).toBe(0)
  })
})
