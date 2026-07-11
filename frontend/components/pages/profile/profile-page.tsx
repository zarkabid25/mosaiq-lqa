"use client"

import { useSession } from '@/hooks/useSession'

export default function ProfilePage() {
  const { user, isLoading } = useSession({ requireAuth: true })

  if (isLoading) {
    return null
  }

  return (
    <div className="min-h-screen bg-gray-50 py-8">
      <div className="max-w-3xl mx-auto px-4">
        <div className="bg-white rounded-2xl shadow-lg overflow-hidden">
          {/* Header */}
          <div className="bg-[#00ab7d] px-6 py-8">
            <div className="flex items-center">
              <div className="h-20 w-20 rounded-full bg-white/20 flex items-center justify-center">
                <span className="material-icons-round text-white text-4xl">person</span>
              </div>
              <div className="ml-6">
                <h1 className="text-2xl font-bold text-white">{user?.email}</h1>
                <p className="text-green-100 mt-1 flex items-center">
                  <span className="material-icons-round text-sm mr-1">badge</span>
                  {user?.role}
                </p>
              </div>
            </div>
          </div>

          {/* Profile Information */}
          <div className="p-6">
            <div className="grid md:grid-cols-2 gap-6">
              {/* Personal Information */}
              <div className="space-y-6">
                <h2 className="text-xl font-semibold text-gray-900 flex items-center">
                  <span className="material-icons-round text-[#00ab7d] mr-2">person_outline</span>
                  Personal Information
                </h2>
                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-500 mb-1">Email</label>
                    <p className="text-gray-900">{user?.email}</p>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-500 mb-1">Role</label>
                    <p className="text-gray-900 capitalize">{user?.role}</p>
                  </div>
                </div>
              </div>

              {/* Account Settings */}
              <div className="space-y-6">
                <h2 className="text-xl font-semibold text-gray-900 flex items-center">
                  <span className="material-icons-round text-[#00ab7d] mr-2">settings</span>
                  Account Settings
                </h2>
                <div className="space-y-4">
                  <button
                    className="flex items-center text-gray-700 hover:text-[#00ab7d] transition-colors"
                    onClick={() => {/* Add password change functionality */}}
                  >
                    <span className="material-icons-round mr-2">lock</span>
                    Change Password
                  </button>
                  <button
                    className="flex items-center text-gray-700 hover:text-[#00ab7d] transition-colors"
                    onClick={() => {/* Add notification settings functionality */}}
                  >
                    <span className="material-icons-round mr-2">notifications</span>
                    Notification Settings
                  </button>
                </div>
              </div>

              {/* Activity */}
              <div className="md:col-span-2 space-y-6">
                <h2 className="text-xl font-semibold text-gray-900 flex items-center">
                  <span className="material-icons-round text-[#00ab7d] mr-2">history</span>
                  Recent Activity
                </h2>
                <div className="bg-gray-50 rounded-lg p-4">
                  <p className="text-gray-600 text-center">Activity history will be displayed here</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
