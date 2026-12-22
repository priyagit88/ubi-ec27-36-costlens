import { useState } from 'react'
import { ApiError, fetchNotificationPreview } from '../../api'

// Slack's *bold* and \n, enough for the preview; everything else is shown as written.
function Mrkdwn({ text }) {
  return (
    <>
      {text.split('\n').map((line, i) => (
        <span key={i} className="slack__line">
          {i > 0 && <br />}
          {line
            .split(/(\*[^*]+\*)/g)
            .map((part, j) =>
              part.startsWith('*') && part.endsWith('*') && part.length > 2 ? (
                <strong key={j}>{part.slice(1, -1)}</strong>
              ) : (
                <span key={j}>{part.replace(/:[a-z_]+:\s?/g, '')}</span>
              ),
            )}
        </span>
      ))}
    </>
  )
}

function Block({ block }) {
  if (block.type === 'header') return <p className="slack__header">{block.text?.text}</p>
  if (block.type === 'section') {
    return (
      <div>
        {block.text && (
          <p>
            <Mrkdwn text={block.text.text} />
          </p>
        )}
        {block.fields && (
          <div className="slack__fields">
            {block.fields.map((f) => (
              <p key={f.text} className="small">
                <Mrkdwn text={f.text} />
              </p>
            ))}
          </div>
        )}
      </div>
    )
  }
  if (block.type === 'actions') {
    return (
      <div className="slack__actions">
        {block.elements?.map((e) => {
          const label = typeof e.text === 'string' ? e.text : e.text?.text
          return (
            <span key={label} className={`slack__button ${e.style === 'primary' ? 'slack__button--primary' : ''}`}>
              {label}
            </span>
          )
        })}
      </div>
    )
  }
  if (block.type === 'context') {
    return (
      <p className="slack__context">
        {block.elements?.map((e) => (typeof e.text === 'string' ? e.text : e.text?.text)).join(' ')}
      </p>
    )
  }
  return null
}

// FR-S02: how this anomaly would look as a Slack message in the team's channel. Loaded when opened;
// CostLens sends nothing. The Block Kit JSON can be copied, e.g. into Slack's Block Kit Builder.
export function SlackPreview({ anomalyId }) {
  const [preview, setPreview] = useState(null)
  const [error, setError] = useState(null)
  const [copied, setCopied] = useState(false)

  function load(open) {
    if (!open || preview) return
    setError(null)
    fetchNotificationPreview(anomalyId)
      .then(setPreview)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Can't reach the API"))
  }

  async function copy() {
    if (!preview) return
    await navigator.clipboard?.writeText(
      JSON.stringify({ channel: preview.channel, text: preview.text, blocks: preview.blocks }, null, 2),
    )
    setCopied(true)
  }

  return (
    <details className="trace" onToggle={(e) => load(e.currentTarget.open)}>
      <summary>
        <span className="strong">Slack notification preview</span>{' '}
        <span className="muted">what the team's channel would get (not sent)</span>
      </summary>
      {error && (
        <p role="alert" className="alert alert--start">
          {error}
        </p>
      )}
      {!preview && !error && (
        <p role="status" className="muted small">
          Loading the preview…
        </p>
      )}
      {preview && (
        <div className="stack">
          <p className="muted small">
            Channel <span className="mono">{preview.channel}</span>
          </p>
          <div className="slack" aria-label="Slack message preview">
            <span className="slack__avatar" aria-hidden="true">
              CL
            </span>
            <div className="slack__body">
              <p className="slack__who">
                CostLens <span>APP</span>
              </p>
              {preview.blocks.map((block, i) => (
                <Block key={i} block={block} />
              ))}
            </div>
          </div>
          <div className="rec__actions">
            <button type="button" className="btn" onClick={() => void copy()}>
              {copied ? 'Copied' : 'Copy Block Kit JSON'}
            </button>
          </div>
          <details className="slack-json">
            <summary className="small muted">Show JSON</summary>
            <pre className="mono">{JSON.stringify(preview.blocks, null, 2)}</pre>
          </details>
        </div>
      )}
    </details>
  )
}
