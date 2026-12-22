import { useId } from 'react'

// A small "?" that shows an explanation on hover or keyboard focus (based on the tooltip by
// EcheverriaJesus on Uiverse.io, MIT). Explanations live here instead of as grey text on the page.
export function InfoTip({ label, children, align = 'center' }) {
  const id = useId()
  return (
    <span className={`infotip infotip--${align}`}>
      <button type="button" className="infotip__button" aria-label={label} aria-describedby={id}>
        <svg viewBox="0 0 320 512" width="9" height="9" aria-hidden="true">
          <path fill="currentColor" d="M80 160c0-35.3 28.7-64 64-64h32c35.3 0 64 28.7 64 64v3.6c0 21.8-11.1 42.1-29.4 53.8l-42.2 27.1c-25.2 16.2-40.4 44.1-40.4 74V320c0 17.7 14.3 32 32 32s32-14.3 32-32v-1.4c0-8.2 4.2-15.8 11-20.2l42.2-27.1c36.6-23.6 58.8-64.1 58.8-107.7V160c0-70.7-57.3-128-128-128H144C73.3 32 16 89.3 16 160c0 17.7 14.3 32 32 32s32-14.3 32-32zm80 320a40 40 0 1 0 0-80 40 40 0 1 0 0 80z" />
        </svg>
      </button>
      <span role="tooltip" id={id} className="infotip__text">{children}</span>
    </span>
  )
}
