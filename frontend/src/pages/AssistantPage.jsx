import { useEffect, useState } from 'react'
import { ApiError, askAssistant, getPolicyTopics } from '../api'
import { AppHeader } from '../components/AppHeader'
import { FilterSelect } from '../components/lists/ListControls'
import { Loading } from '../components/PageStates'

const EXAMPLES = [
  'Which tags must every cloud resource have?',
  'Who has to approve stopping a resource?',
  'How quickly must a critical anomaly be acknowledged?',
]

// Questions about the FinOps policies: the answer comes with the policy sections it was taken from,
// or the assistant says the answer was not found in them. "Policy" limits the search to one document.
export function AssistantPage() {
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [asking, setAsking] = useState(false)
  const [topics, setTopics] = useState([])
  const [topic, setTopic] = useState('')

  // The topic list is a convenience: if it can't be loaded the page still works with "All policies".
  useEffect(() => {
    getPolicyTopics()
      .then((list) => setTopics(Array.isArray(list) ? list : []))
      .catch(() => setTopics([]))
  }, [])

  async function ask(text) {
    setQuestion(text)
    setAsking(true)
    setError(null)
    setResult(null)
    try {
      setResult({ question: text, answer: await askAssistant(text, topic || undefined) })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Can't reach the API, or it took too long")
    } finally {
      setAsking(false)
    }
  }

  function handleSubmit(event) {
    event.preventDefault()
    void ask(question.trim())
  }

  return (
    <div className="app">
      <AppHeader />
      <main className="container page">
        <div className="page-head">
          <h1>Policy assistant</h1>
          <p className="muted small">Answers only from the company's FinOps policies.</p>
        </div>

        <form onSubmit={handleSubmit} className="toolbar">
          <label className="field field--search">
            Question
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              className="input"
              required
              minLength={3}
              maxLength={300}
            />
          </label>
          <FilterSelect
            label="Policy"
            value={topic}
            options={topics.map((t) => t.id)}
            allLabel="All policies"
            format={(id) => topics.find((t) => t.id === id)?.title ?? id}
            onChange={setTopic}
          />
          <button type="submit" disabled={asking} className="btn btn--primary">
            Ask
          </button>
        </form>

        <p className="muted small">
          Try:{' '}
          {EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              disabled={asking}
              onClick={() => void ask(example)}
              className="link ask__example"
            >
              {example}
            </button>
          ))}
        </p>

        {asking && <Loading label="Reading the policies… this can take a while." />}
        {error && (
          <p role="alert" className="alert alert--start">
            {error}
          </p>
        )}

        {result && (
          <section className="panel" aria-label="Answer">
            <div className="panel__head">
              <h2>{result.question}</h2>
            </div>
            <p className={result.answer.answered ? undefined : 'muted'}>{result.answer.answer}</p>
            {result.answer.citations.length > 0 && (
              <>
                <h3 className="strong small ask__sources">Sources</h3>
                <ol className="ask__list">
                  {result.answer.citations.map((c) => (
                    <li key={`${c.doc_id}-${c.section}`}>
                      <p className="strong small">
                        {c.title}: {c.section}
                      </p>
                      <p className="muted small">{c.text}</p>
                    </li>
                  ))}
                </ol>
              </>
            )}
          </section>
        )}
      </main>
    </div>
  )
}
