import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'

interface SimpleCommentBoxProps {
  comment: string
  onCommentChange: (value: string) => void
}

export function SimpleCommentBox({ comment, onCommentChange }: SimpleCommentBoxProps) {
  return (
    <Card className="w-2/3 mx-auto">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium">Comment</CardTitle>
      </CardHeader>
      <CardContent className="pt-0">
        <textarea
          value={comment}
          onChange={(e) => onCommentChange(e.target.value)}
          className="w-full bg-white border border-gray-300 rounded-lg p-3 h-20 text-sm leading-relaxed resize-none focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent"
          placeholder="Add your comment here..."
        />
      </CardContent>
    </Card>
  )
} 