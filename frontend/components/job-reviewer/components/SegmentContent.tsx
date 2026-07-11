import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Segment } from '../types'
import { TranslatorResult } from '@/services/jobService'

interface SegmentContentProps {
  currentSegment: Segment | TranslatorResult
}

export function SegmentContent({ currentSegment }: SegmentContentProps) {
  // Handle both Segment type (for Reviewer 1/2) and TranslatorResult type (for Translator)
  const sourceText = 'source' in currentSegment 
    ? currentSegment.source 
    : currentSegment.first_review_source_text || ""
  
  const targetText = 'target' in currentSegment 
    ? currentSegment.target 
    : currentSegment.first_review_target_text || ""


  return (
    <div className="grid grid-cols-2 gap-3">
      <Card className="flex flex-col">
        <CardHeader className="pb-3 flex-shrink-0">
          <CardTitle className="text-lg">Source</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="bg-gray-50 border border-gray-200 rounded-lg p-4 text-sm leading-relaxed">
            {sourceText}
          </div>
        </CardContent>
      </Card>

      <Card className="flex flex-col">
        <CardHeader className="pb-3 flex-shrink-0">
          <CardTitle className="text-lg">Target</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="bg-gray-50 border border-gray-200 rounded-lg p-4 text-sm leading-relaxed">
            {targetText}
          </div>
        </CardContent>
      </Card>
    </div>
  )
} 