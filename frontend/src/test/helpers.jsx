/* eslint-disable react/only-export-components -- test-only helpers; the dev server never hot-reloads this file */
// Shared test helpers: render a component as a logged-in user, and fake the API.
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { vi } from 'vitest'
import { AuthContext } from '../auth/AuthContext'

export const FINOPS = {
  id: 2,
  email: 'finops@costlens.example',
  full_name: 'Fin Ops',
  role: 'finops',
  team_id: null,
  team_name: null,
}
export const CHECKOUT_VIEWER = {
  id: 4,
  email: 'viewer.checkout@costlens.example',
  full_name: 'Check Viewer',
  role: 'viewer',
  team_id: 'checkout',
  team_name: 'Checkout',
}
export const PAYMENTS_LEAD = {
  id: 3,
  email: 'lead.payments@costlens.example',
  full_name: 'Pay Lead',
  role: 'team_lead',
  team_id: 'payments',
  team_name: 'Payments',
}

// Shows the current URL so a test can check where the app navigated to (path + query string).
function CurrentUrl() {
  const location = useLocation()
  return (
    <span data-testid="url" hidden>
      {location.pathname + location.search}
    </span>
  )
}

// Render `ui` at `route` with a fake login (no API call), inside a router like the real app.
export function renderAs(ui, { user = FINOPS, route = '/', auth = {} } = {}) {
  const value = { user, checking: false, login: vi.fn(), logout: vi.fn(), ...auth }
  const result = render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route
            path="*"
            element={
              <>
                {ui}
                <CurrentUrl />
              </>
            }
          />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
  return { ...result, auth: value }
}

// Replace fetch(): `handler` gets the request URL and returns the JSON body (or { status, body } for an
// error answer, or throws to simulate a network failure). Returns the mock, to inspect the calls.
export function fakeApi(handler) {
  const mock = vi.fn(async (input, init) => {
    const url = new URL(String(input))
    const result = handler(url, init)
    const answer =
      result && typeof result === 'object' && 'status' in result && 'body' in result
        ? result
        : { status: 200, body: result }
    return new Response(JSON.stringify(answer.body), {
      status: answer.status ?? 200,
      headers: { 'Content-Type': 'application/json' },
    })
  })
  vi.stubGlobal('fetch', mock)
  return mock
}

// The filter pills (ui/Dropdown): the button is named "<label>: <current choice>".
export const filterButton = (label) => screen.getByRole('button', { name: new RegExp(`^${label}: `) })
export const queryFilterButton = (label) => screen.queryByRole('button', { name: new RegExp(`^${label}: `) })

// Opens a filter pill and picks an option by its visible text, as a user would.
export async function pickOption(label, optionName) {
  await userEvent.click(filterButton(label))
  const list = screen.getByRole('listbox', { name: label })
  await userEvent.click(await within(list).findByRole('option', { name: optionName }))
}
