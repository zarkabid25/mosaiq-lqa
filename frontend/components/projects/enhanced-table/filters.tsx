import { Column } from '@tanstack/react-table'
import { Input } from '@/components/ui/input'
import { Button } from '@/components/ui/button'
import { X, Search } from 'lucide-react'
import DatePicker from 'react-datepicker'
import "react-datepicker/dist/react-datepicker.css"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'

interface FilterProps<T> {
  column: Column<T, unknown>
  table: any
}

export function TextFilter<T>({ column }: FilterProps<T>) {
  const columnName = column.columnDef.header as string
  const columnFilterValue = column.getFilterValue() as string

  return (
    <div className="relative">
      <Input
        type="text"
        value={columnFilterValue ?? ''}
        onChange={(e) => column.setFilterValue(e.target.value)}
        className="h-7 text-xs bg-gray-50 border-gray-200 focus:bg-white w-full pr-7"
      />
      {columnFilterValue && (
        <Button
          variant="ghost"
          onClick={() => column.setFilterValue(undefined)}
          className="absolute right-1 top-1/2 -translate-y-1/2 h-5 w-5 p-0 hover:bg-gray-100"
        >
          <X className="h-3 w-3" />
        </Button>
      )}
    </div>
  )
}

export function NumberFilter<T>({ column }: FilterProps<T>) {
  const columnFilterValue = column.getFilterValue() as string

  return (
    <div className="relative">
      <Input
        type="number"
        value={columnFilterValue ?? ''}
        onChange={(e) => column.setFilterValue(e.target.value)}
        className="h-7 text-xs bg-gray-50 border-gray-200 focus:bg-white w-full pr-7"
      />
      {columnFilterValue && (
        <Button
          variant="ghost"
          onClick={() => column.setFilterValue(undefined)}
          className="absolute right-1 top-1/2 -translate-y-1/2 h-5 w-5 p-0 hover:bg-gray-100"
        >
          <X className="h-3 w-3" />
        </Button>
      )}
    </div>
  )
}

export function DateRangeFilter<T>({ column }: FilterProps<T>) {
  const columnFilterValue = column.getFilterValue() as [Date | null, Date | null] | undefined

  return (
    <div className="flex items-center gap-1">
      <DatePicker
        selectsRange
        startDate={columnFilterValue?.[0] || null}
        endDate={columnFilterValue?.[1] || null}
        onChange={(update) => {
          if (update[0] && update[1]) {
            column.setFilterValue(update)
          } else if (!update[0] && !update[1]) {
            column.setFilterValue(undefined)
          } else {
            column.setFilterValue(update)
          }
        }}
        className="h-7 w-full rounded-md border border-input bg-gray-50 px-2 py-1 text-xs ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 placeholder:font-normal"
        placeholderText=""
        isClearable
        showYearDropdown
        showMonthDropdown
        dateFormat="MMM d, yyyy"
      />
      {columnFilterValue && (columnFilterValue[0] || columnFilterValue[1]) && (
        <Button
          variant="ghost"
          onClick={() => column.setFilterValue(undefined)}
          className="h-7 w-7 p-0 hover:bg-gray-100"
        >
          <X className="h-3 w-3" />
        </Button>
      )}
    </div>
  )
}

export function StatusFilter<T>({ column }: FilterProps<T>) {
  const columnFilterValue = column.getFilterValue() as string

  return (
    <div className="flex items-center gap-1">
      <Select
        value={columnFilterValue || "all"}
        onValueChange={(value) => column.setFilterValue(value === "all" ? undefined : value)}
      >
        <SelectTrigger className="h-7 text-xs bg-gray-50 border-gray-200 focus:bg-white font-normal">
          <SelectValue placeholder="" />
        </SelectTrigger>
        <SelectContent className="font-normal">
          <SelectItem value="all" className="font-normal data-[highlighted]:font-normal">All Statuses</SelectItem>
          <SelectItem value="pending" className="font-normal data-[highlighted]:font-normal">Pending</SelectItem>
          <SelectItem value="completed" className="font-normal data-[highlighted]:font-normal">Completed</SelectItem>
        </SelectContent>
      </Select>
      {columnFilterValue && (
        <Button
          variant="ghost"
          onClick={() => column.setFilterValue(undefined)}
          className="h-7 w-7 p-0 hover:bg-gray-100"
        >
          <X className="h-3 w-3" />
        </Button>
      )}
    </div>
  )
}

export function ActionFilter<T>({ column }: FilterProps<T>) {
  const columnFilterValue = column.getFilterValue() as string

  return (
    <div className="flex items-center gap-1">
      <Select
        value={columnFilterValue || "all"}
        onValueChange={(value) => column.setFilterValue(value === "all" ? undefined : value)}
      >
        <SelectTrigger className="h-7 text-xs bg-gray-50 border-gray-200 focus:bg-white font-normal">
          <SelectValue placeholder="" />
        </SelectTrigger>
        <SelectContent className="font-normal">
          <SelectItem value="all" className="font-normal data-[highlighted]:font-normal">All Actions</SelectItem>
          <SelectItem value="accept" className="font-normal data-[highlighted]:font-normal">accept</SelectItem>
          <SelectItem value="reject" className="font-normal data-[highlighted]:font-normal">reject</SelectItem>
          <SelectItem value="edit" className="font-normal data-[highlighted]:font-normal">edit</SelectItem>
          <SelectItem value="pending" className="font-normal data-[highlighted]:font-normal">pending</SelectItem>
        </SelectContent>
      </Select>
      {columnFilterValue && (
        <Button
          variant="ghost"
          onClick={() => column.setFilterValue(undefined)}
          className="h-7 w-7 p-0 hover:bg-gray-100"
        >
          <X className="h-3 w-3" />
        </Button>
      )}
    </div>
  )
}

export function SegmentStatusFilter<T>({ column }: FilterProps<T>) {
  const columnFilterValue = column.getFilterValue() as string

  return (
    <div className="flex items-center gap-1">
      <Select
        value={columnFilterValue || "all"}
        onValueChange={(value) => column.setFilterValue(value === "all" ? undefined : value)}
      >
        <SelectTrigger className="h-7 text-xs bg-gray-50 border-gray-200 focus:bg-white font-normal">
          <SelectValue placeholder="" />
        </SelectTrigger>
        <SelectContent className="font-normal">
          <SelectItem value="all" className="font-normal data-[highlighted]:font-normal">All Statuses</SelectItem>
          <SelectItem value="pending" className="font-normal data-[highlighted]:font-normal">pending</SelectItem>
          <SelectItem value="completed" className="font-normal data-[highlighted]:font-normal">completed</SelectItem>
        </SelectContent>
      </Select>
      {columnFilterValue && (
        <Button
          variant="ghost"
          onClick={() => column.setFilterValue(undefined)}
          className="h-7 w-7 p-0 hover:bg-gray-100"
        >
          <X className="h-3 w-3" />
        </Button>
      )}
    </div>
  )
}

export function LanguageFilter<T>({ column }: FilterProps<T>) {
  const columnFilterValue = column.getFilterValue() as string

  return (
    <div className="relative">
      <Input
        type="text"
        value={columnFilterValue ?? ''}
        onChange={(e) => column.setFilterValue(e.target.value)}
        className="h-7 text-xs bg-gray-50 border-gray-200 focus:bg-white w-full pr-7"
      />
      {columnFilterValue && (
        <Button
          variant="ghost"
          onClick={() => column.setFilterValue(undefined)}
          className="absolute right-1 top-1/2 -translate-y-1/2 h-5 w-5 p-0 hover:bg-gray-100"
        >
          <X className="h-3 w-3" />
        </Button>
      )}
    </div>
  )
}