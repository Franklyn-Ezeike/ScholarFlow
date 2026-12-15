import * as T from '@radix-ui/react-tooltip'
import type * as React from 'react'

export const TooltipProvider = T.Provider
export function Tip({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <T.Root delayDuration={250}>
      <T.Trigger asChild>{children}</T.Trigger>
      <T.Portal>
        <T.Content sideOffset={6} className="z-50 rounded-md bg-foreground px-2 py-1 text-xs text-background shadow-md">{label}</T.Content>
      </T.Portal>
    </T.Root>
  )
}
