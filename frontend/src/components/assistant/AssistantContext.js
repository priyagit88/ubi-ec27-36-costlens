import { createContext, useContext } from 'react'

// The current question to the policy assistant and its answer (provided by AssistantProvider).

export const AssistantContext = createContext(null)

export function useAssistant() {
  const assistant = useContext(AssistantContext)
  if (!assistant) throw new Error('useAssistant must be used inside <AssistantProvider>')
  return assistant
}
