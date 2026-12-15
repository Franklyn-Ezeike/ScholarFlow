import * as DM from '@radix-ui/react-dropdown-menu'
import * as React from 'react'
import { cn } from '@/lib/utils'

export const DropdownMenu = DM.Root
export const DropdownTrigger = DM.Trigger

export function DropdownContent({ className, ...p }: React.ComponentPropsWithoutRef<typeof DM.Content>) {
  return (
    <DM.Portal>
      <DM.Content sideOffset={6} align="end" className={cn('z-50 min-w-40 rounded-lg border border-border bg-surface p-1 shadow-lg', className)} {...p} />
    </DM.Portal>
  )
}

export function DropdownItem({ className, danger, ...p }: React.ComponentPropsWithoutRef<typeof DM.Item> & { danger?: boolean }) {
  return (
    <DM.Item
      className={cn('flex cursor-pointer select-none items-center gap-2 rounded-md px-2 py-1.5 text-[13px] outline-none data-[highlighted]:bg-muted [&_svg]:size-4', danger && 'text-danger', className)}
      {...p}
    />
  )
}
export const DropdownSeparator = () => <DM.Separator className="my-1 h-px bg-border" />
