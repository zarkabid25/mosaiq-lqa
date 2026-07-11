"use client"

import { ColumnDef } from '@tanstack/react-table'
import { TranslatorResult } from '@/services/jobService'
import Link from 'next/link'

function resolveEditorBasePath(stage?: string): string {
  const s = String(stage || '').toLowerCase()
  if (s.includes('reviewer 2') || s.includes('reviewer2')) return '/reviewer2'
  if (s.includes('arbitrator') || s.includes('adjudication')) return '/arbitrator'
  if (s.includes('reviewer 1') || s.includes('first') || s.includes('reviewer')) return '/review'
  return '/translator'
}

export function getTranslatorSegmentColumns(jobId: number, stage?: string, canOpenEditor: boolean = true): ColumnDef<TranslatorResult, any>[] {
  const basePath = resolveEditorBasePath(stage)
  return [
    {
      accessorKey: 'segment_order',
      header: 'Segment Id',
      enableColumnFilter: true,
      cell: ({ row }) => {
        const id = row.original.segment_order
        if (!canOpenEditor) {
          return (
            <span className="text-sm text-gray-400 cursor-not-allowed" title="Accept assignment to open editor">
              {id}
            </span>
          )
        }
        return (
          <Link
            href={`${basePath}/${jobId}?segment=${id}`}
            target="_blank"
            rel="noopener noreferrer"
            className="text-sm text-black hover:underline"
            title={`Open segment #${id} in new tab`}
          >
            {id}
          </Link>
        )
      }
    },
    {
      accessorKey: 'source_text',
      header: 'Source',
      enableColumnFilter: true,
      cell: ({ row }) => {
        const text = row.original.source_text || ''
        const words = text.split(' ')
        const preview = words.slice(0, 12).join(' ') + (words.length > 12 ? '…' : '')
        const id = row.original.segment_order
        if (!canOpenEditor) {
          return (
            <span className="text-sm text-gray-400 cursor-not-allowed" title="Accept assignment to open editor">{preview}</span>
          )
        }
        return (
          <Link
            href={`${basePath}/${jobId}?segment=${id}`}
            target="_blank"
            rel="noopener noreferrer"
            className="text-sm text-gray-900 hover:text-blue-700"
            title={text}
          >
            {preview}
          </Link>
        )
      }
    },
    {
      accessorKey: 'action',
      header: 'Action',
      enableColumnFilter: true,
      cell: ({ row }) => {
        const raw = (row.original.action || '').toLowerCase()
        const label = raw === 'accept' ? 'Accepted' : raw === 'reject' ? 'Rejected' : raw === 'edit' ? 'Edited' : 'Pending'
        const classes = raw === 'accept'
          ? 'bg-[rgba(5,150,105,0.12)] text-[#065f46] border-[rgba(5,150,105,0.35)]'
          : raw === 'reject'
            ? 'bg-[rgba(239,68,68,0.12)] text-[#7f1d1d] border-[rgba(239,68,68,0.35)]'
            : raw === 'edit'
              ? 'bg-[rgba(59,130,246,0.12)] text-[#1e3a8a] border-[rgba(59,130,246,0.35)]'
              : 'bg-[rgba(209,213,219,0.25)] text-[#374151] border-[rgba(209,213,219,0.6)]'
        return (
          <span className={`inline-flex items-center px-2 py-1 rounded-full text-xs tracking-wide border ${classes}`} style={{ letterSpacing: '0.2px' }}>
            {label}
          </span>
        )
      }
    },
    {
      accessorKey: 'segment_status',
      header: 'Status',
      enableColumnFilter: true,
      cell: ({ row }) => {
        const status = (row.original.segment_status || '').toLowerCase()
        const classes = status === 'completed'
          ? 'bg-[rgba(5,150,105,0.12)] text-[#065f46] border-[rgba(5,150,105,0.35)]'
          : 'bg-[rgba(247,206,70,0.15)] text-[#8a6b11] border-[rgba(247,206,70,0.45)]'
        return (
          <span className={`inline-flex items-center px-2 py-1 rounded-full text-xs tracking-wide border ${classes}`} style={{ letterSpacing: '0.2px' }}>
            {row.original.segment_status || 'pending'}
          </span>
        )
      }
    }
  ]
}


