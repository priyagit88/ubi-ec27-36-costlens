import { useEffect, useState } from 'react'
import { getPolicyTopics } from '../api'
import { useAssistant } from '../components/assistant/AssistantContext'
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
  const { question, answer, error, asking, topic, setTopic, ask, stop } = useAssistant()
  const [topics, setTopics] = useState([])

  // The topic list is a convenience: if it can't be loaded the page still works with "All policies".
  useEffect(() => {
    getPolicyTopics()
      .then((list) => setTopics(Array.isArray(list) ? list : []))
      .catch(() => setTopics([]))
  }, [])

  return (
    <div className="app">
      <main className="container page">
        <div className="ask">
          <h1>Ask the FinOps policies</h1>
          <VanishInput label="Question" placeholders={EXAMPLES} disabled={asking} onSubmit={(text) => void ask(text)} />
          {/* Right under the box, so it's the first thing seen when coming back from another page. */}
          {asking && (
            <section className="ask__running" aria-label="Your question">
              <p className="muted small">Your question</p>
              <p className="strong">{question}</p>
              <div className="ask__progress">
                <DotsLoader label="Reading the policies…" />
                <button type="button" className="btn" onClick={stop}>
                  Stop
                </button>
              </div>
            </section>
          )}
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

        {error && (
          <p role="alert" className="alert alert--start ask__answer">
            {error}
          </p>
        )}

        {answer && (
          <section className="panel ask__answer" aria-label="Answer">
            <GlowingEffect />
            <div className="panel__head">
              <h2>{question}</h2>
            </div>
            {answer.answered ? (
              <TextGenerate key={answer.answer} text={answer.answer} />
            ) : (
              <p className="muted">{answer.answer}</p>
            )}
            {answer.citations.length > 0 && (
              <>
                <h3 className="ask__sources">Sources</h3>
                <ol className="ask__list">
                  {answer.citations.map((c) => (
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
