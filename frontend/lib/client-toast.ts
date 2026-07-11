import { toast } from '@/lib/toast'

/**
 * Client success toasts matching the Figma design.
 * Uses ToastContainer's custom success icon (green circle with checkmark).
 */
export const clientToast = {
  created: () => toast.success('Client created successfully.'),
  updated: () => toast.success('Client updated successfully.'),
  deleted: () => toast.success('Client deleted successfully.'),
  userAdded: () => toast.success('Client user added successfully.'),
  userUpdated: () => toast.success('User updated successfully.'),
  userDeleted: () => toast.success('User deleted successfully.'),
  usersDeleted: () => toast.success('Selected users deleted successfully.'),
  error: (message: string) => toast.error(message),
}
