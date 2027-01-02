
import { Sparkles } from 'lucide-react'
import { motion } from 'framer-motion'

interface TypingIndicatorProps {
  status?: string
}

export default function TypingIndicator({
  status = 'Processing your request...',
}: TypingIndicatorProps) {
  return (
    <div
      className="flex items-start gap-3"
      role="status"
      aria-live="polite"
    >
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent-text)]">
        <Sparkles size={19} />
      </div>

      <div className="min-w-0 pt-1">
        <p className="mb-3 text-xs font-semibold">
          Nexus AI
        </p>

        <div className="flex items-center gap-1.5">
          {[0, 1, 2].map(index => (
            <motion.span
              key={index}
              animate={{
                opacity: [0.3, 1, 0.3],
                y: [0, -4, 0],
              }}
              transition={{
                duration: 1,
                repeat: Infinity,
                delay: index * 0.15,
              }}
              className="h-2 w-2 shrink-0 rounded-full bg-violet-500"
            />
          ))}

          <span className="ml-2 text-xs leading-relaxed text-[var(--text-secondary)]">
            {status}
          </span>
        </div>
      </div>
    </div>
  )
}
