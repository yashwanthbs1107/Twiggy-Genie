import type { Step } from '../../services/chatStatus'
import { plural } from '../../services/format'

/** The steps behind a reply: open while Genie works, folded away afterwards. */
export default function ToolTrace({ steps, working }: { steps: Step[]; working: boolean }) {
  return (
    <details className="tool-trace" open={working}>
      <summary>{working ? 'What Genie is doing' : `Genie took ${plural(steps.length, 'step')}`}</summary>
      <ol>
        {steps.map((step, i) => (
          <li key={i} className={step.failed ? 'failed' : ''}>
            {step.label}
            {step.result && <span>: {step.result}</span>}
            <code>{step.name}</code>
          </li>
        ))}
      </ol>
    </details>
  )
}
