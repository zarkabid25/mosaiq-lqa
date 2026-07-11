import React from "react"
import type { PricingPdfProps } from "@/components/clients/pricing-pdf-document"

export async function generatePricingPdf(props: PricingPdfProps): Promise<Blob> {
  const { pdf } = await import("@react-pdf/renderer")
  const { PricingPdfDocument } = await import(
    "@/components/clients/pricing-pdf-document"
  )
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const element = React.createElement(PricingPdfDocument, props) as any
  const blob = await pdf(element).toBlob()
  return blob
}
