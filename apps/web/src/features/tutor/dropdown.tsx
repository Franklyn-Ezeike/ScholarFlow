import * as DM from '@radix-ui/react-dropdown-menu'

/** Dropdown panel that hosts arbitrary content (not just menu items). */
export function Dropdown_({ trigger, children }: { trigger: React.ReactNode; children: React.ReactNode }) {
  return (
    <DM.Root>
      <DM.Trigger asChild>{trigger}</DM.Trigger>
      <DM.Portal>
        <DM.Content align="end" sideOffset={6} className="z-50 max-h-80 w-72 overflow-y-auto rounded-lg border border-border bg-surface p-1 shadow-lg">{children}</DM.Content>
      </DM.Portal>
    </DM.Root>
  )
}
