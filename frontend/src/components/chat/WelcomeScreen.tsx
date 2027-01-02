import {
  Sparkles,
  FileSearch,
  FileText,
  BrainCircuit,
  Network,
} from 'lucide-react'
import { motion } from 'framer-motion'

interface WelcomeScreenProps {
  onSelectPrompt: (prompt: string) => void
}

const suggestions = [
  {
    title: 'Ask your documents',
    description: 'Get grounded answers with citations',
    icon: FileSearch,
    prompt: 'What information is available in my uploaded documents?',
  },
  {
    title: 'Summarize a document',
    description: 'Discover the key information',
    icon: FileText,
    prompt: 'Summarize one of my uploaded documents.',
  },
  {
    title: 'Explore a concept',
    description: 'Learn something new today',
    icon: BrainCircuit,
    prompt: 'Explain how artificial intelligence works.',
  },
  {
    title: 'Analyze knowledge',
    description: 'Discover connections and insights',
    icon: Network,
    prompt: 'Compare supervised and unsupervised learning.',
  },
]

export default function WelcomeScreen({
  onSelectPrompt,
}: WelcomeScreenProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      className="mx-auto my-auto flex w-full max-w-3xl shrink-0 flex-col items-center px-5 py-5"
    >
      <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-[var(--accent-soft)] text-[var(--accent-text)] shadow-xl shadow-violet-500/10">
        <Sparkles size={28} />
      </div>

      <div className="mb-3 rounded-full border border-[var(--border)] px-3 py-1 text-xs text-[var(--text-secondary)]">
        Intelligent Knowledge Assistant
      </div>

      <h1 className="text-center text-3xl font-bold tracking-tight md:text-4xl">
        What will you explore today?
      </h1>

      <p className="mt-4 max-w-md text-center text-sm leading-relaxed text-[var(--text-secondary)]">
        Your knowledge. Connected by intelligence.
        Ask questions, explore documents and discover meaningful insights.
      </p>

      <div className="mt-6 grid w-full grid-cols-1 gap-3 sm:grid-cols-2">
        {suggestions.map(
          ({ title, description, icon: Icon, prompt }, index) => (
            <motion.button
              key={title}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: index * 0.08 }}
              whileHover={{ y: -3 }}
              onClick={() => onSelectPrompt(prompt)}
              className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4 text-left transition hover:border-violet-500/60"
            >
              <Icon
                size={23}
                className="mb-2 text-[var(--accent-text)]"
              />

              <h3 className="text-sm font-semibold">
                {title}
              </h3>

              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                {description}
              </p>
            </motion.button>
          )
        )}
      </div>
    </motion.div>
  )
}