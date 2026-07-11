import { Button } from '@/components/ui/button'
import { PanelLeftClose, PanelLeftOpen } from 'lucide-react'

interface DrawerToggleProps {
  showContextDrawer: boolean
  showTbMatchesDrawer: boolean
  onToggleContext: () => void
  onToggleTbMatches: () => void
}

export function DrawerToggle({
  showContextDrawer,
  showTbMatchesDrawer,
  onToggleContext,
  onToggleTbMatches
}: DrawerToggleProps) {
  return (
    <div className="flex items-center justify-between flex-shrink-0">
      <Button
        variant="outline"
        size="sm"
        onClick={onToggleContext}
        className="flex items-center gap-2 bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100 hover:border-slate-300 hover:text-slate-800"
      >
        {showContextDrawer ? <PanelLeftClose className="h-4 w-4" /> : <PanelLeftOpen className="h-4 w-4" />}
        Full Context
      </Button>
      <Button
        variant="outline"
        size="sm"
        onClick={onToggleTbMatches}
        className="flex items-center gap-2 bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100 hover:border-slate-300 hover:text-slate-800"
      >
        {showTbMatchesDrawer ? <PanelLeftClose className="h-4 w-4" /> : <PanelLeftOpen className="h-4 w-4" />}
        TB Matches
      </Button>
    </div>
  )
} 