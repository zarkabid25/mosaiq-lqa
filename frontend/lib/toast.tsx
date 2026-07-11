'use client'

import * as React from 'react'
import {
  toast as notify,
  type Id,
  type ToastContent,
  type ToastOptions,
  type UpdateOptions,
} from 'react-toastify'

type ToastVariant = 'default' | 'destructive'

type ToastCallOptions = Omit<ToastOptions, 'toastId' | 'autoClose' | 'render' | 'type'> & {
  id?: Id
  duration?: number
  description?: React.ReactNode
  variant?: ToastVariant
}

type ToastObjectInput = ToastCallOptions & {
  title?: React.ReactNode
}

function renderContent(content?: ToastContent, description?: React.ReactNode) {
  if (description == null) {
    return content
  }

  return (
    <div className="flex min-w-0 flex-col gap-1">
      {content ? <div>{content as React.ReactNode}</div> : null}
      <div className="text-sm text-white/80">{description}</div>
    </div>
  )
}

function mapOptions(options?: ToastCallOptions): ToastOptions {
  if (!options) {
    return {}
  }

  const { id, duration, description: _description, variant: _variant, ...rest } = options

  return {
    ...rest,
    toastId: id,
    autoClose: duration === 0 ? false : duration,
  }
}

function createToastMethod(type?: 'success' | 'error' | 'info' | 'warning') {
  return (content: ToastContent, options?: ToastCallOptions) => {
    const method = type ? notify[type] : notify
    return method(renderContent(content, options?.description), {
      ...mapOptions(options),
      type,
    })
  }
}

type ToastFn = {
  (input: ToastObjectInput | ToastContent, options?: ToastCallOptions): Id
  success: (content: ToastContent, options?: ToastCallOptions) => Id
  error: (content: ToastContent, options?: ToastCallOptions) => Id
  info: (content: ToastContent, options?: ToastCallOptions) => Id
  warning: (content: ToastContent, options?: ToastCallOptions) => Id
  dismiss: (id?: Id) => void
  update: (id: Id, options: UpdateOptions<unknown>) => void
}

export const toast: ToastFn = Object.assign(
  (input: ToastObjectInput | ToastContent, options?: ToastCallOptions) => {
    if (
      input !== null &&
      typeof input === 'object' &&
      !React.isValidElement(input) &&
      !('$$typeof' in (input as Record<string, unknown>))
    ) {
      const { title, description, variant, ...rest } = input as ToastObjectInput
      const type = variant === 'destructive' ? 'error' : undefined
      return notify(renderContent(title, description), {
        ...mapOptions(rest),
        type,
      })
    }

    return notify(renderContent(input as ToastContent, options?.description), mapOptions(options))
  },
  {
    success: createToastMethod('success'),
    error: createToastMethod('error'),
    info: createToastMethod('info'),
    warning: createToastMethod('warning'),
    dismiss: (id?: Id) => {
      notify.dismiss(id)
    },
    update: (id: Id, options: UpdateOptions<unknown>) => {
      notify.update(id, options)
    },
  }
)

