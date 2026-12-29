import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, askAssistant } from '../../api'
import { AssistantContext } from './AssistantContext'

// The local model can need a minute, so the question lives here, above the pages, and not in the
// Assistant page: the user can open other pages while it runs and find the answer when they come back.
// It sits inside the login, so logging out stops and forgets it.
export function AssistantProvider({ children }) {
  const [question, setQuestion] = useState(null)
  const [answer, setAnswer] = useState(null)
  const [error, setError] = useState(null)
  const [asking, setAsking] = useState(false)
  const [topic, setTopic] = useState('')
  const running = useRef(null) // AbortController of the question being answered

  const stop = useCallback(() => running.current?.abort(), [])
  useEffect(() => stop, [stop]) // logging out removes this component

  const ask = useCallback(
    async (text) => {
      setQuestion(text)
      setAnswer(null)
      setError(null)
      setAsking(true)
      const controller = new AbortController()
      running.current = controller
      try {
        setAnswer(await askAssistant(text, topic || undefined, controller.signal))
      } catch (err) {
        if (controller.signal.aborted) return // stopped by the user: back to the empty page
        setError(err instanceof ApiError ? err.message : "Can't reach the API, or it took too long")
      } finally {
        setAsking(false)
      }
    },
    [topic],
  )

  const value = useMemo(
    () => ({ question, answer, error, asking, topic, setTopic, ask, stop }),
    [question, answer, error, asking, topic, ask, stop],
  )
  return <AssistantContext.Provider value={value}>{children}</AssistantContext.Provider>
}
