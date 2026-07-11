import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

interface CommentBoxProps {
  comment: string
  isRejected: boolean
  isEditMode: boolean
  onCommentChange: (value: string) => void
}

export function CommentBox({
  comment,
  isRejected,
  isEditMode,
  onCommentChange
}: CommentBoxProps) {
  const isRequired = isRejected
  const hasComment = comment.trim().length > 0

  return (
    <Card className="flex flex-col">
      <CardHeader className="pb-3 flex-shrink-0">
        <div className="flex items-center gap-2">
          <CardTitle className="text-lg">Comment</CardTitle>
          {isRequired && (
            <Badge variant="destructive" className="text-xs">
              Required
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="flex-1 overflow-hidden">
        <div className={`border rounded-lg p-4 h-full text-sm leading-relaxed overflow-y-auto ${
          hasComment ? 'bg-gray-50 border-gray-200' : 'bg-gray-100 border-gray-200'
        }`}>
          {hasComment ? (
            comment
          ) : (
            <span className="text-gray-500 italic">
              {isRequired ? "No comment provided" : "No comment added"}
            </span>
          )}
        </div>
      </CardContent>
    </Card>
  )
} 