import { useState } from 'react'

// Pages a list that is already in the browser: `pageItems` to render, `pager` to spread into <Pager>.
// When the list shrinks below the current page (a new search or filter), it goes back to the first page.
export function usePaged(items, limit) {
  const [offset, setOffset] = useState(0)
  const total = items.length
  const start = offset < total ? offset : 0
  return { pageItems: items.slice(start, start + limit), pager: { total, limit, offset: start, onOffset: setOffset } }
}
