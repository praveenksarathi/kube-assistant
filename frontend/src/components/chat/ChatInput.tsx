import { useState, useRef, KeyboardEvent } from 'react'
import { Send, Loader2 } from 'lucide-react'

interface ChatInputProps {
  onSend: (message: string) => void
  disabled: boolean
}

export function ChatInput({ onSend, disabled }: ChatInputProps) {
  const [text, setText] = useState('')
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  const handleSend = () => {
    const trimmed = text.trim()
    if (!trimmed || disabled) return
    onSend(trimmed)
    setText('')
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const handleInput = () => {
    const el = textareaRef.current
    if (el) {
      el.style.height = 'auto'
      el.style.height = `${Math.min(el.scrollHeight, 160)}px`
    }
  }

  return (
    <div className="border-t border-border bg-card p-4">
      <div className="flex items-end gap-3 max-w-4xl mx-auto">
        <div className="flex-1 relative">
          <textarea
            ref={textareaRef}
            value={text}
            onChange={e => setText(e.target.value)}
            onKeyDown={handleKeyDown}
            onInput={handleInput}
            placeholder="Ask about Kubernetes, deployments, troubleshooting…  (Enter to send, Shift+Enter for newline)"
            disabled={disabled}
            rows={1}
            className="w-full resize-none rounded-xl border border-border bg-background px-4 py-3
                       text-sm text-foreground placeholder:text-muted-foreground
                       focus:outline-none focus:ring-1 focus:ring-primary
                       disabled:opacity-50 disabled:cursor-not-allowed
                       min-h-[44px] max-h-[160px] overflow-y-auto"
          />
        </div>
        <button
          onClick={handleSend}
          disabled={disabled || !text.trim()}
          className="flex-shrink-0 w-11 h-11 rounded-xl bg-primary text-primary-foreground
                     flex items-center justify-center hover:bg-primary/90 transition-colors
                     disabled:opacity-50 disabled:cursor-not-allowed"
          title="Send (Enter)"
        >
          {disabled
            ? <Loader2 size={18} className="animate-spin" />
            : <Send size={18} />}
        </button>
      </div>
      <p className="text-xs text-muted-foreground text-center mt-2">
        Shift+Enter for new line · All inference runs locally on your GPU
      </p>
    </div>
  )
}
