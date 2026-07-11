"use client"

import type React from "react"

import { useState, useEffect } from "react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Checkbox } from "@/components/ui/checkbox"
import { Badge } from "@/components/ui/badge"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { X, AlertCircle, Loader2 } from "lucide-react"

import { User } from "@/types/user.types"
import { createUserGlobal, updateUser } from '@/services/userService'
import { getLanguages } from "@/services/langService"
import { getErrorMessage } from "@/lib/errorUtils"
import { toast } from '@/lib/toast'

interface FormData {
  name: string
  email: string
  password: string
  role: "project_manager" | "linguist"
  languages?: string[]
  speciality?: string
  industry?: string
  language_specializations?: number[]
  locale?: string
}

interface UserFormProps {
  isOpen: boolean
  onClose: () => void
  onSubmit: (user: User) => void
  user?: User | null
}

const availableLanguages = [
  { code: "en", name: "English" },
  { code: "fr", name: "French" },
  { code: "de", name: "German" },
  { code: "es", name: "Spanish" },
  { code: "it", name: "Italian" },
  { code: "pt", name: "Portuguese" },
  { code: "ja", name: "Japanese" },
  { code: "ko", name: "Korean" },
  { code: "zh", name: "Chinese" },
  { code: "ru", name: "Russian" },
  { code: "ar", name: "Arabic" },
  { code: "hi", name: "Hindi" },
  { code: "nl", name: "Dutch" },
  { code: "sv", name: "Swedish" },
  { code: "da", name: "Danish" },
  { code: "no", name: "Norwegian" },
]

const specialities = [
  "Technical",
  "Legal",
  "Medical",
  "Marketing",
  "Financial",
  "Academic",
  "Literary",
  "Automotive",
  "Gaming",
  "E-commerce",
]

const industries = [
  "Technology",
  "Healthcare",
  "Finance",
  "Manufacturing",
  "Education",
  "Retail",
  "Real Estate",
  "Automotive",
  "Media & Entertainment",
  "Telecommunications",
  "Energy",
  "Agriculture",
  "Construction",
  "Transportation",
  "Government",
  "Non-profit",
  "Consulting",
  "Legal Services",
  "Insurance",
  "Travel & Tourism",
]

function mapRoleToForm(role?: string) {
  switch (role) {
    case "manager":
      return "project_manager"
    case "translator":
    case "reviewer":
    case "linguist":
      return "linguist"
    case "client":
    case "admin":
    default:
      return "project_manager"
  }
}

function getInitialFormData(user?: User | null): FormData {
  return {
    name: user?.display_name || `${user?.first_name || ""} ${user?.last_name || ""}`.trim() || "",
    email: user?.email || "",
    password: "",
    role: mapRoleToForm(user?.role) as "project_manager" | "linguist",
    languages: [],
    speciality: "",
    industry: "",
    language_specializations: [],
    locale: "",
  }
}

function extractFirstValidationMessage(details: unknown): string | null {
  if (!details || typeof details !== "object") {
    return null
  }

  for (const value of Object.values(details as Record<string, unknown>)) {
    if (Array.isArray(value) && typeof value[0] === "string") {
      return value[0]
    }

    if (typeof value === "string") {
      return value
    }
  }

  return null
}

export function UserForm({ isOpen, onClose, onSubmit, user }: UserFormProps) {
  const [formData, setFormData] = useState<FormData>(getInitialFormData(user))

  // API state management
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [emailError, setEmailError] = useState<string | null>(null)
  const [availableLanguageSpecializations, setAvailableLanguageSpecializations] = useState<Array<{id: number, name: string, code: string}>>([])
  const [isLoadingLanguages, setIsLoadingLanguages] = useState(false)

  // Update form data when user prop changes (for editing)
  useEffect(() => {
    setFormData(getInitialFormData(user))
  }, [user])

  const initialFormData = getInitialFormData(user)
  const hasChanges =
    !user ||
    formData.name.trim() !== initialFormData.name.trim() ||
    formData.role !== initialFormData.role

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSubmitError(null)
    setIsSubmitting(true)

    try {
      if (formData.name && formData.email && formData.role) {
        const userPayload = {
          name: formData.name,
          email: formData.email,
          role: formData.role
        }
        
        if (user) {
          // Update existing user
          await updateUser(user.id, userPayload)
          toast.success("User updated successfully!")
        } else {
          // Create new user
          await createUserGlobal(userPayload)
          toast.success("User created successfully!")
        }
        
        setEmailError(null) // Clear email error on success
        handleClose()
        // Call onSubmit to update parent component
        onSubmit(user || {} as User)
      }
    } catch (error) {
      let userFriendlyMessage = "An unexpected error occurred. Please try again."
      
      // Parse API error response structure
      if (error && typeof error === 'object') {
        const errorObj = error as any
        const payload = errorObj?.payload
        const payloadDetails = payload?.details
        const payloadValidationMessage = extractFirstValidationMessage(payloadDetails)
        
        // Handle validation format: { error: 'Validation failed', details: { email: [...] } }
        if (payloadValidationMessage) {
          userFriendlyMessage = payloadValidationMessage

          if (Array.isArray(payloadDetails?.email) && typeof payloadDetails.email[0] === "string") {
            setEmailError(payloadDetails.email[0])
          }
        }
        // Handle the explicit validation format without the apiRequest wrapper
        else if ((errorObj?.details || errorObj?.response?.data?.details) && !payload) {
          const details = errorObj.details || errorObj.response?.data?.details
          const validationMessage = extractFirstValidationMessage(details)

          if (validationMessage) {
            userFriendlyMessage = validationMessage
          }

          if (details?.email && Array.isArray(details.email)) {
            setEmailError(details.email[0])
          }
        }
        // Handle nested error formats
        else if (payload?.error) {
          const errorDetails = payload.error.details
          const errorMessage = payload.message
          
          // Handle missing fields validation
          if (errorDetails?.missing_fields && Array.isArray(errorDetails.missing_fields)) {
            const missingFields = errorDetails.missing_fields.join(', ')
            userFriendlyMessage = `❌ Missing Required Fields\n\nPlease fill in the following required fields: ${missingFields}`
          }
          // Handle field-specific validation errors
          else if (errorDetails?.email && Array.isArray(errorDetails.email)) {
            const emailError = errorDetails.email[0]
            if (emailError.toLowerCase().includes('already exists')) {
              userFriendlyMessage = "❌ Email Already Registered\n\nThis email address is already in use. Please try with a different email address."
              setEmailError("This email address is already registered. Please use a different email.")
            } else {
              userFriendlyMessage = `❌ Email Error\n\n${emailError}`
              setEmailError(emailError)
            }
          } else if (errorDetails?.password && Array.isArray(errorDetails.password)) {
            userFriendlyMessage = `❌ Password Error\n\n${errorDetails.password[0]}`
          } else if (errorDetails?.name && Array.isArray(errorDetails.name)) {
            userFriendlyMessage = `❌ Name Error\n\n${errorDetails.name[0]}`
          } else if (errorDetails?.role && Array.isArray(errorDetails.role)) {
            userFriendlyMessage = `❌ Role Error\n\n${errorDetails.role[0]}`
          }
          // Handle general validation errors
          else if (errorMessage) {
            userFriendlyMessage = `❌ ${user ? 'Update' : 'Registration'} Failed\n\n${errorMessage}`
          }
        }
        // Fallback for old error format or different structure
        else if (payload?.data) {
          const errorData = payload.data
          
          if (errorData.email && Array.isArray(errorData.email)) {
            const emailError = errorData.email[0]
            if (emailError.includes('already exists')) {
              userFriendlyMessage = "❌ Email Already Registered\n\nThis email address is already in use. Please try with a different email address."
              setEmailError("This email address is already registered. Please use a different email.")
            } else {
              userFriendlyMessage = `❌ Email Error\n\n${emailError}`
              setEmailError(emailError)
            }
          }
        }
        // Handle general error message
        else if (errorObj.message) {
          userFriendlyMessage = `❌ ${user ? 'Update' : 'Registration'} Failed\n\n${errorObj.message}`
        }
        // Fallback to basic error message parsing
        else {
          const basicError = getErrorMessage(error)
          userFriendlyMessage = `❌ Error\n\n${basicError}`
        }
      }
      
      setSubmitError(userFriendlyMessage)
      // Also show as toast for consistency with other flows
      toast.error(userFriendlyMessage)
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleClose = () => {
    setFormData({
      name: "",
      email: "",
      password: "",
      role: "project_manager",
      languages: [],
      speciality: "",
      industry: "",
      language_specializations: [],
      locale: "",
    })
    setSubmitError(null) // Clear error when closing
    setEmailError(null) // Clear email error when closing
    onClose()
  }

  const getRoleLabel = (role: string) => {
    switch (role) {
      case "project_manager":
        return "Project Manager"
      case "linguist":
        return "Linguist"
      default:
        return role
    }
  }

  return (
    <Dialog open={isOpen} onOpenChange={(open) => {
      // Only close when explicitly set to false (not from outside click)
      if (!open) {
        handleClose()
      }
    }}>
      <DialogContent 
        className="sm:max-w-lg max-h-[90vh] flex flex-col"
        onInteractOutside={(e) => {
          e.preventDefault()
        }}
        onEscapeKeyDown={(e) => {
          e.preventDefault()
        }}
      >
        <DialogHeader className="flex-shrink-0">
          <DialogTitle>{user ? "Edit User" : "Add New User"}</DialogTitle>
        </DialogHeader>
        <div className="flex-1 overflow-y-auto pr-2">
          <form id="user-form" onSubmit={handleSubmit} className="space-y-4 p-2">
            {submitError && (
              <Alert variant="destructive">
                <AlertCircle className="h-4 w-4" />
                <AlertDescription className="whitespace-pre-line">
                  {submitError}
                </AlertDescription>
              </Alert>
            )}
          
          <div>  
            <Label htmlFor="name" className="text-sm font-medium">
              Full Name *
            </Label>
            <Input
              id="name"
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              placeholder="Enter full name"
              className="mt-1 h-9 rounded-md border-[#35b083]/30 focus:border-[#35b083] focus:outline-none focus:ring-2 focus:ring-[#35b083]"
              required
            />
          </div>

          <div>
            <Label htmlFor="email" className="text-sm font-medium">
              Email *
            </Label>
            <Input
              id="email"
              type="email"
              value={formData.email}
              onChange={(e) => {
                setFormData({ ...formData, email: e.target.value })
                setEmailError(null) // Clear email error when user types
              }}
              placeholder="Enter email address"
              className={`mt-1 h-9 rounded-md ${emailError ? 'border-red-500 focus:border-red-500 focus:ring-red-500' : 'border-[#35b083]/30 focus:border-[#35b083]'} focus:outline-none focus:ring-2 ${emailError ? '' : 'focus:ring-[#35b083]'}`}
              required
              disabled={!!user} // Disable when editing
              readOnly={!!user} // Make readonly when editing
            />
            {emailError && (
              <p className="text-xs text-red-600 mt-1 flex items-center gap-1">
                <AlertCircle className="w-3 h-3" />
                {emailError}
              </p>
            )}
            {user && !emailError && (
              <p className="text-xs text-gray-500 mt-1">
                Email cannot be changed for existing users
              </p>
            )}
          </div>

          <div>
            <Label className="text-sm font-medium">Role *</Label>
            <Select
              value={formData.role}
              onValueChange={(value: "project_manager" | "linguist") =>
                setFormData({ ...formData, role: value })
              }
            >
              <SelectTrigger className="mt-1 h-9 rounded-md border-[#35b083]/30 focus:border-[#35b083] focus:outline-none focus:ring-2 focus:ring-[#35b083]">
                <SelectValue placeholder="Select role" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="project_manager">Project Manager</SelectItem>
                <SelectItem value="linguist">Linguist</SelectItem>
              </SelectContent>
            </Select>
          </div>
          </form>
        </div>
        
        <div className="flex justify-end gap-2 pt-4 border-t flex-shrink-0">
          <Button type="button" variant="outline" onClick={handleClose} className="h-8 rounded-md bg-transparent">
            Cancel
          </Button>
          <Button
            type="submit"
            form="user-form"
            className="bg-[#35b083] hover:bg-[#2d9970] h-8 rounded-md"
            disabled={
              isSubmitting ||
              !formData.name.trim() ||
              !formData.email ||
              !formData.role ||
              (user ? !hasChanges : false)
            }
          >
            {isSubmitting ? (
              <>
                <Loader2 className="w-3 h-3 mr-1 animate-spin" />
                {user ? "Updating..." : "Adding..."}
              </>
            ) : (
              user ? "Update User" : "Add User"
            )}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
