'use client'

import { ToastContainer } from 'react-toastify'
import { X } from 'lucide-react'
import 'react-toastify/dist/ReactToastify.css'

/**
 * Pixel-perfect toast styling per Figma Frame 1618869839:
 * - Background #16181C, border-bottom 4px solid #1B9D28
 * - 16x16 green checkmark icon (#26DA38)
 * - Roboto 500, 14px, #FFFFFF text
 * - 16x16 close icon with #ECECEE stroke
 */
const SuccessIcon = () => (
  <div className="flex-shrink-0 w-4 h-4 flex items-center justify-center">
    <svg
      width={16}
      height={16}
      viewBox="0 0 16 16"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path
        d="M7.9987 1.33325C4.3227 1.33325 1.33203 4.32392 1.33203 7.99992C1.33203 11.6759 4.3227 14.6666 7.9987 14.6666C11.6747 14.6666 14.6654 11.6759 14.6654 7.99992C14.6654 4.32392 11.6747 1.33325 7.9987 1.33325ZM6.66603 10.9419L4.1907 8.47192L5.13203 7.52792L6.6647 9.05792L10.194 5.52858L11.1367 6.47125L6.66603 10.9419Z"
        fill="#26DA38"
      />
    </svg>
  </div>
)

export function ToastProvider() {
  return (
    <ToastContainer
      position="top-right"
      autoClose={4000}
      hideProgressBar={false}
      newestOnTop={true}
      closeOnClick
      rtl={false}
      pauseOnFocusLoss
      draggable
      pauseOnHover
      theme="dark"
      style={{ top: 12 }}
      toastClassName="!bg-[#16181C] !rounded-[8px] !border-0 !min-h-[46px] !h-auto !w-[320px] !max-w-[320px] !px-4 !py-[15px] !flex !flex-row !justify-start !items-center !gap-3 !shadow-[0px_8px_24px_rgba(0,0,0,0.2)] [&_.Toastify__toast-body]:!p-0 [&_.Toastify__toast-body]:!m-0 [&_.Toastify__toast-body]:!flex-1 [&_.Toastify__toast-body]:!min-w-0 [&_.Toastify__toast-body]:!flex [&_.Toastify__toast-body]:!flex-row [&_.Toastify__toast-body]:!items-start [&_.Toastify__toast-body]:!justify-start [&_.Toastify__toast-body]:!text-left [&_.Toastify__toast-body]:!gap-3 [&_.Toastify__toast-body]:!font-['Roboto'] [&_.Toastify__toast-body]:!font-medium [&_.Toastify__toast-body]:!text-[14px] [&_.Toastify__toast-body]:!leading-4 [&_.Toastify__toast-body]:!text-white"
      progressClassName="!bg-[#1B9D28] !h-[4px] !rounded-b-[8px]"
      closeButton={({ closeToast }) => (
        <button
          onClick={closeToast}
          className="!p-0 !m-0 !ml-auto !bg-transparent !border-0 !cursor-pointer flex items-center justify-center flex-shrink-0 w-4 h-4"
          aria-label="close"
        >
          <X className="w-4 h-4 text-[#ECECEE]" strokeWidth={1.5} />
        </button>
      )}
      icon={({ type }) => (type === 'success' || type === 'error' ? <SuccessIcon /> : null)}
    />
  )
}
