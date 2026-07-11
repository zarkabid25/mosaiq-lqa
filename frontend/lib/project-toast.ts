import { toast } from '@/lib/toast'

/**
 * Pixel-perfect project success toasts matching the design.
 * Uses ToastContainer's custom success icon (green circle with checkmark).
 */
export const projectToast = {
  created: () => toast.success('Project created successfully.'),
  updated: () => toast.success('Project updated successfully.'),
  deleted: () => toast.success('Project deleted successfully.'),
  error: (message: string) => toast.error(message),
}
