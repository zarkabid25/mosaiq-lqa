import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { X } from 'lucide-react'

interface CommentInputProps {
  comment: string
  isRejected: boolean
  onCommentChange: (value: string) => void
  onSaveComment: () => void
  onCancelComment: () => void
}

export function CommentInput({
  comment,
  isRejected,
  onCommentChange,
  onSaveComment,
  onCancelComment
}: CommentInputProps) {
  const isRequired = isRejected
  const hasComment = comment.trim().length > 0

  return (
    <Card className="flex flex-col">
      <CardHeader className="pb-3 flex-shrink-0">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <CardTitle className="text-lg">Add Comment</CardTitle>
            {isRequired && (
              <Badge variant="destructive" className="text-xs">
                Required
              </Badge>
            )}
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={onCancelComment}
            className="h-6 w-6 p-0"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>
      </CardHeader>
      <CardContent className="flex-1 overflow-hidden">
        <div className="space-y-3">
          <textarea
            value={comment}
            onChange={(e) => onCommentChange(e.target.value)}
            className={`w-full bg-white border rounded-lg p-4 text-sm leading-relaxed resize-none focus:outline-none focus:ring-2 focus:border-transparent ${
              isRequired && !hasComment 
                ? 'border-red-300 focus:ring-red-500' 
                : 'border-gray-300 focus:ring-green-500'
            }`}
            placeholder={
              isRequired 
                ? "Comment is required when rejecting a segment..." 
                : "Add a comment..."
            }
            rows={4}
          />
          <div className="flex justify-end gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={onCancelComment}
            >
              Cancel
            </Button>
            <Button
              size="sm"
              onClick={onSaveComment}
              disabled={isRequired && !hasComment}
              className="disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Save Comment
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>
  )
} 