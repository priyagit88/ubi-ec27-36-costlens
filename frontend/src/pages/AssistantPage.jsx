import { useEffect, useState } from 'react'
import { ApiError, askAssistant, getPolicyTopics } from '../api'
import { FilterSelect } from '../components/lists/ListControls'
import { GlowingEffect } from '../components/ui/GlowingEffect'
import { DotsLoader } from '../components/ui/Loaders'
import { TextGenerate } from '../components/ui/TextGenerate'
import { VanishInput } from '../components/ui/VanishInput'

const EXAMPLES = [
  'Which tags must every cloud resource have?',
  'Who has to approve stopping a resource?',
  'How quickly must a critical anomaly be acknowledged?',
  'When is a team over budget?',
  'Can we resize a production server on a Friday?',
]

// Questions about the FinOps policies: the answer comes with the policy sections it was taken from,
// or the assistant says the answer was not found in them. "Policy" limits the search to one document.
export function AssistantPage() {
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

  return (
    <div className="app">
      <main className="container page">
        <div className="ask">
          <h1>Ask the FinOps policies</h1>
          <VanishInput label="Question" placeholders={EXAMPLES} disabled={asking} onSubmit={(text) => void ask(text)} />
          <div className="ask__bar">
            <FilterSelect
              label="Policy"
              value={topic}
              options={topics.map((t) => t.id)}
              allLabel="All policies"
              format={(id) => topics.find((t) => t.id === id)?.title ?? id}
              onChange={setTopic}
            />
          </div>
          <ul className="demo__list">
            {EXAMPLES.slice(0, 3).map((example) => (
              <li key={example}>
                <button type="button" disabled={asking} onClick={() => void ask(example)}>
                  {example}
                </button>
              </li>
            ))}
          </ul>
        </div>

        {asking && (
          <div className="ask__answer">
            <DotsLoader label="Reading the policies…" />
          </div>
        )}
        {error && (
          <p role="alert" className="alert alert--start ask__answer">
            {error}
          </p>
        )}

        {result && (
          <section className="panel ask__answer" aria-label="Answer">
            <GlowingEffect />
            <div className="panel__head">
              <h2>{result.question}</h2>
            </div>
            {result.answer.answered ? (
              <TextGenerate key={result.answer.answer} text={result.answer.answer} />
            ) : (
              <p className="muted">{result.answer.answer}</p>
            )}
            {result.answer.citations.length > 0 && (
              <>
                <h3 className="ask__sources">Sources</h3>
                <ol className="ask__list">
                  {result.answer.citations.map((c) => (
                    <li key={`${c.doc_id}-${c.section}`}>
                      <p>
                        {c.title}: {c.section}
                      </p>
                      <p>{c.text}</p>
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
