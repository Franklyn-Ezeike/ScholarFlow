import 'katex/dist/katex.min.css'
import { memo } from 'react'
import type { Components } from 'react-markdown'
import ReactMarkdown from 'react-markdown'
import rehypeHighlight from 'rehype-highlight'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import { cn } from '@/lib/utils'

/** Renders Markdown with GFM tables, KaTeX math and highlighted code. Raw HTML is NOT enabled (untrusted content). */
export const Markdown = memo(function Markdown({ children, className, components }: { children: string; className?: string; components?: Components }) {
  return (
    <div className={cn('prose-sf', className)}>
      <ReactMarkdown components={components} remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[rehypeKatex, [rehypeHighlight, { detect: false, ignoreMissing: true }]]}>
        {children}
      </ReactMarkdown>
    </div>
  )
})
