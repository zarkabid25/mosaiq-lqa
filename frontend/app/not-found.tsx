"use client"

import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Home, ArrowLeft, RefreshCw } from "lucide-react"
import Link from "next/link"
import { useRouter } from "next/navigation"

export default function NotFound() {
  const router = useRouter()

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center px-4">
      <div className="max-w-md w-full">
        <Card className="border-0 shadow-lg">
          <CardContent className="p-8 text-center">
            {/* 404 Icon */}
            <div className="mb-6">
              <div className="w-20 h-20 mx-auto bg-[#35b083]/10 rounded-full flex items-center justify-center">
                <span className="text-4xl font-bold text-[#35b083]">404</span>
              </div>
            </div>

            {/* Error Message */}
            <div className="mb-6">
              <h1 className="text-2xl font-semibold text-gray-900 mb-2">
                Page Not Found
              </h1>
              <p className="text-gray-600 text-sm leading-relaxed">
                The page you're looking for doesn't exist or has been moved. 
                Please check the URL or return to the homepage.
              </p>
            </div>

            {/* Action Buttons */}
            <div className="space-y-3">
              <Button 
                onClick={() => router.back()}
                variant="outline" 
                className="w-full h-10 text-sm"
              >
                <ArrowLeft className="w-4 h-4 mr-2" />
                Go Back
              </Button>
              
              <Button 
                asChild
                className="w-full h-10 text-sm bg-[#35b083] hover:bg-[#2d9970]"
              >
                <Link href="/">
                  <Home className="w-4 h-4 mr-2" />
                  Go to Homepage
                </Link>
              </Button>
            </div>

            {/* Additional Help */}
            <div className="mt-6 pt-4 border-t border-gray-100">
              <p className="text-xs text-gray-500">
                If you believe this is an error, please contact support.
              </p>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
