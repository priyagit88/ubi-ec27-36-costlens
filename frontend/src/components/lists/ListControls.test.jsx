import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { pickOption } from '../../test/helpers'
import { FilterSelect, Pager, SearchBox } from './ListControls'

describe('Pager', () => {
  it('shows the range and moves one page at a time', async () => {
    const onOffset = vi.fn()
    render(<Pager total={312} limit={50} offset={50} onOffset={onOffset} />)

    expect(screen.getByText('Showing 51–100 of 312')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Previous' }))
    await userEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect(onOffset.mock.calls).toEqual([[0], [100]])
  })

  it('disables Previous on the first page and Next on the last', () => {
    const { rerender } = render(<Pager total={120} limit={50} offset={0} onOffset={() => {}} />)
    expect(screen.getByRole('button', { name: 'Previous' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Next' })).toBeEnabled()

    rerender(<Pager total={120} limit={50} offset={100} onOffset={() => {}} />)
    expect(screen.getByText('Showing 101–120 of 120')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled()
  })

  it('is hidden when everything fits on one page', () => {
    render(<Pager total={30} limit={50} offset={0} onOffset={() => {}} />)
    expect(screen.queryByRole('navigation', { name: 'Pages' })).not.toBeInTheDocument()
  })
})

describe('SearchBox', () => {
  it('searches once, after the user stops typing, with the trimmed text', async () => {
    const onSearch = vi.fn()
    render(<SearchBox label="Search" placeholder="Service" value="" onSearch={onSearch} />)

    await userEvent.type(screen.getByRole('searchbox', { name: 'Search' }), ' ec2 ')
    expect(onSearch).not.toHaveBeenCalled() // still inside the 300 ms wait

    await waitFor(() => expect(onSearch).toHaveBeenCalledTimes(1))
    expect(onSearch).toHaveBeenCalledWith('ec2')
  })

  it('shows a value changed from outside, e.g. after "Reset filters"', () => {
    const { rerender } = render(<SearchBox label="Search" placeholder="" value="ec2" onSearch={() => {}} />)
    expect(screen.getByRole('searchbox')).toHaveValue('ec2')
    rerender(<SearchBox label="Search" placeholder="" value="" onSearch={() => {}} />)
    expect(screen.getByRole('searchbox')).toHaveValue('')
  })
})

describe('FilterSelect', () => {
  it('lists "All" plus the formatted options and reports the raw value', async () => {
    const onChange = vi.fn()
    render(
      <FilterSelect
        label="Provider"
        value={undefined}
        options={['aws', 'azure']}
        format={(v) => v.toUpperCase()}
        onChange={onChange}
      />,
    )

    expect(screen.getByRole('button', { name: 'Provider: All' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Provider: All' }))
    expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual(['All', 'AWS', 'AZURE'])
    await userEvent.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('listbox')).not.toBeInTheDocument()) // after the close animation

    await pickOption('Provider', 'AZURE')
    expect(onChange).toHaveBeenCalledWith('azure')
    await waitFor(() => expect(screen.queryByRole('listbox')).not.toBeInTheDocument()) // picking closes the menu
  })
})
