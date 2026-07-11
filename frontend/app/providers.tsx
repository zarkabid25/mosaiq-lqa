'use client'

import { Provider } from 'react-redux'
import { store, persistor } from '@/store'
import { PersistGate } from 'redux-persist/integration/react'
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ToastProvider } from '@/components/ui/toast-provider'

export function StoreProviders({ children }: { children: React.ReactNode }) {
  return (
    <Provider store={store}>
      <PersistGate loading={
        <div className="flex items-center justify-center h-screen">
          <div className="flex items-center gap-2">
            <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-[#00ab7d]"></div>
            <span className="text-gray-600">Initializing application...</span>
          </div>
        </div>
      } persistor={persistor}>
        {children}
      </PersistGate>
    </Provider>
  )
}






export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: false,
      staleTime: 1000 * 60 * 5, // 5 minutes
    },
  },
});

export function QueryProvider({ children }: { children: React.ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider />
      {children}
    </QueryClientProvider>
  )
}


export default StoreProviders;
