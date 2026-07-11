import { Trash2 } from 'lucide-react'
import { Tooltip, TooltipArrow, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'

const EditIcon = (props: any) => {
  return (
    <svg
      aria-hidden="true"
      fill="none"
      focusable="false"
      height="1em"
      role="presentation"
      viewBox="0 0 20 20"
      width="1em"
      {...props}
    >
      <path
        d="M11.05 3.00002L4.20835 10.2417C3.95002 10.5167 3.70002 11.0584 3.65002 11.4334L3.34169 14.1334C3.23335 15.1084 3.93335 15.775 4.90002 15.6084L7.58335 15.15C7.95835 15.0834 8.48335 14.8084 8.74168 14.525L15.5834 7.28335C16.7667 6.03335 17.3 4.60835 15.4583 2.86668C13.625 1.14168 12.2334 1.75002 11.05 3.00002Z"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeMiterlimit={10}
        strokeWidth={1.5}
      />
      <path
        d="M9.90833 4.20831C10.2667 6.50831 12.1333 8.26665 14.45 8.49998"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeMiterlimit={10}
        strokeWidth={1.5}
      />
      <path
        d="M2.5 18.3333H17.5"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeMiterlimit={10}
        strokeWidth={1.5}
      />
    </svg>
  );
};

interface ActionButtonsProps {
  onEdit: () => void
  onDelete: () => void
}

export function ActionButtons({ onEdit, onDelete }: ActionButtonsProps) {
  return (
    <TooltipProvider>
      <div className="flex items-center gap-1">
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              onClick={onDelete}
              className="flex items-center justify-center rounded-lg border border-transparent transition-all duration-150 hover:border-[rgba(52,64,84,0.12)] hover:bg-white hover:shadow-[0_1px_3px_rgba(0,0,0,0.08)]"
              style={{
                width: 28,
                height: 28,
                color: '#344054',
                background: 'transparent',
                border: 'none',
                cursor: 'pointer',
              }}
            >
              <Trash2 style={{ width: 15, height: 15 }} />
            </button>
          </TooltipTrigger>
          <TooltipContent
            side="top"
            sideOffset={8}
            className="rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"
          >
            Delete
            <TooltipArrow className="fill-[#262626]" />
          </TooltipContent>
        </Tooltip>
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              onClick={onEdit}
              className="flex items-center justify-center rounded-lg border border-transparent transition-all duration-150 hover:border-[rgba(52,64,84,0.12)] hover:bg-white hover:shadow-[0_1px_3px_rgba(0,0,0,0.08)]"
              style={{
                width: 28,
                height: 28,
                color: '#344054',
                background: 'transparent',
                border: 'none',
                cursor: 'pointer',
              }}
            >
              <EditIcon style={{ width: 15, height: 15 }} />
            </button>
          </TooltipTrigger>
          <TooltipContent
            side="top"
            sideOffset={8}
            className="rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"
          >
            Edit
            <TooltipArrow className="fill-[#262626]" />
          </TooltipContent>
        </Tooltip>
      </div>
    </TooltipProvider>
  )
} 