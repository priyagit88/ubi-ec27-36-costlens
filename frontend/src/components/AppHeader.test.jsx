import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { CHECKOUT_VIEWER, PAYMENTS_LEAD, renderAs } from '../test/helpers'
import { AppHeader } from './AppHeader'

// jsdom applies no CSS, so the desktop link row is always in the DOM; these tests cover the ☰ menu.
describe('AppHeader', () => {
  it('opens the menu, goes to the picked page and closes again', async () => {
    renderAs(<AppHeader />, { route: '/' })
    const button = screen.getByRole('button', { name: 'Open menu' })
    expect(button).toHaveAttribute('aria-expanded', 'false')
    expect(document.getElementById('mobile-menu')).toBeNull()

    await userEvent.click(button)
    const menu = document.getElementById('mobile-menu')
    expect(screen.getByRole('button', { name: 'Close menu' })).toHaveAttribute('aria-expanded', 'true')
    expect(
      within(within(menu).getByRole('navigation'))
        .getAllByRole('link')
        .map((l) => l.textContent),
    ).toEqual(['Dashboard', 'Costs', 'Anomalies', 'Optimisation', 'Budgets', 'Data health', 'Assistant', 'Account'])

    await userEvent.click(within(menu).getByRole('link', { name: 'Anomalies' }))
    expect(screen.getByTestId('url')).toHaveTextContent('/anomalies')
    expect(document.getElementById('mobile-menu')).toBeNull()
  })

  it('shows who is logged in and logs out from the menu', async () => {
    const { auth } = renderAs(<AppHeader />)
    await userEvent.click(screen.getByRole('button', { name: 'Open menu' }))
    const menu = within(document.getElementById('mobile-menu'))

    expect(menu.getByText('Fin Ops')).toBeInTheDocument()
    expect(menu.getByText('FinOps analyst')).toBeInTheDocument()
    await userEvent.click(menu.getByRole('button', { name: 'Log out' }))
    expect(auth.logout).toHaveBeenCalledTimes(1)
  })

  it('opens the account page from the initials', async () => {
    renderAs(<AppHeader />, { user: PAYMENTS_LEAD, route: '/costs' })
    await userEvent.click(screen.getByRole('link', { name: 'Your account, Pay Lead' }))
    expect(screen.getByTestId('url')).toHaveTextContent('/account')
  })

  it('shows Approvals only to the approver role', () => {
    const links = () =>
      within(screen.getByRole('navigation', { name: 'Main' }))
        .getAllByRole('link')
        .map((l) => l.textContent)
    const { unmount } = renderAs(<AppHeader />, { user: PAYMENTS_LEAD })
    expect(links()).toContain('Approvals')
    unmount()
    renderAs(<AppHeader />, { user: CHECKOUT_VIEWER })
    expect(links()).not.toContain('Approvals')
  })

  it('marks the current page', () => {
    renderAs(<AppHeader />, { route: '/costs' })
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(within(nav).getByRole('link', { name: 'Costs' })).toHaveAttribute('aria-current', 'page')
  })

  it('renders nothing when nobody is logged in', () => {
    renderAs(<AppHeader />, { user: null })
    expect(screen.queryByRole('banner')).not.toBeInTheDocument()
  })
})
