import { useState, useMemo } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { MessageSquare, Send, User, UserCheck, Gavel } from 'lucide-react'

interface Comment {
  id: string
  author: string
  role: 'reviewer1' | 'translator' | 'reviewer2' | 'arbitrator'
  content: string
  timestamp: string
  isReply?: boolean
}

interface ArbitratorCommentSectionProps {
  segmentId: string
  currentSegment: any
  currentComment?: string
  onCommentChange?: (text: string) => void
  isReadonly?: boolean
  onUndo?: () => void
}

// Mock comments data for Arbitrator view - showing only 1 translator comment and reviewer reply
const MOCK_ARBITRATOR_COMMENTS: Comment[] = [
  {
    id: '1',
    author: 'Translator',
    role: 'translator',
    content: 'I have reviewed the segment and made the necessary corrections. The terminology is now consistent throughout.',
    timestamp: '2024-01-15 03:20 PM'
  },
  {
    id: '2',
    author: 'Reviewer 2',
    role: 'reviewer2',
    content: 'The translation quality has improved significantly. The terminology consistency is much better now.',
    timestamp: '2024-01-15 05:30 PM',
    isReply: true
  }
]

export function ArbitratorCommentSection({ segmentId, currentSegment, currentComment = '', onCommentChange, isReadonly = false, onUndo }: ArbitratorCommentSectionProps) {
  const [newComment, setNewComment] = useState(currentComment)
  const [isReplying, setIsReplying] = useState(false)
  const [isEditing, setIsEditing] = useState(false)
  const [editingCommentId, setEditingCommentId] = useState<string | null>(null)
  const [editingText, setEditingText] = useState('')

  // State for arbitrator comments only
  const [arbitratorComments, setArbitratorComments] = useState<Comment[]>([])

  // Compute API comments dynamically using useMemo
  const apiComments = useMemo(() => {
    const comments: Comment[] = []
    
    // Add translator comment if available
    if (currentSegment?.translator_comments) {
      comments.push({
        id: 'translator-comment',
        author: 'Translator',
        role: 'translator',
        content: currentSegment.translator_comments,
        timestamp: 'From API'
      })
    }
    
    // Add reviewer2 comment if available
    if (currentSegment?.reviewer2_comments) {
      comments.push({
        id: 'reviewer2-comment',
        author: 'Reviewer 2',
        role: 'reviewer2',
        content: currentSegment.reviewer2_comments,
        timestamp: 'From API',
        isReply: true
      })
    }

    return comments
  }, [currentSegment?.translator_comments, currentSegment?.reviewer2_comments])

  // Combine API comments with arbitrator comments
  const allComments = [...apiComments, ...arbitratorComments]
  const latestArbitrator = arbitratorComments.slice(-1)[0]
  const hasArbitratorComment = Boolean(latestArbitrator)

  const handleAddComment = () => {
    if (newComment.trim()) {
      if (hasArbitratorComment) {
        setIsReplying(false)
        setNewComment('')
        return
      }
      const comment: Comment = {
        id: Date.now().toString(),
        author: 'Arbitrator',
        role: 'arbitrator',
        content: newComment,
        timestamp: new Date().toLocaleString('en-US', {
          year: 'numeric',
          month: '2-digit',
          day: '2-digit',
          hour: '2-digit',
          minute: '2-digit',
          hour12: true
        }),
        isReply: true
      }
      
      setArbitratorComments([...arbitratorComments, comment])
      setNewComment('')
      setIsReplying(false)
    }
  }

  // keep local textarea in sync with parent-provided currentComment
  // and propagate changes upwards when user types
  const handleTextareaChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    if (isReadonly) return // Don't allow changes in readonly mode
    const value = e.target.value
    setNewComment(value)
    if (onCommentChange) onCommentChange(value)
  }

  const handleReply = () => {
    setIsReplying(true)
  }

  const handleCancelReply = () => {
    setIsReplying(false)
    setNewComment('')
  }

  const handleStartEdit = (commentId: string) => {
    const target = arbitratorComments.find(c => c.id === commentId && c.role === 'arbitrator')
    if (!target) return
    setEditingCommentId(commentId)
    setEditingText(target.content)
    setIsEditing(true)
  }

  const handleSaveEdit = () => {
    if (!editingCommentId) return
    setArbitratorComments(prev => prev.map(c => {
      if (c.id === editingCommentId) {
        return {
          ...c,
          content: editingText,
          timestamp: new Date().toLocaleString('en-US', {
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit',
            hour12: true
          })
        }
      }
      return c
    }))
    setIsEditing(false)
    setEditingCommentId(null)
    setEditingText('')
  }

  const handleCancelEdit = () => {
    setIsEditing(false)
    setEditingCommentId(null)
    setEditingText('')
  }

  const getRoleIcon = (role: string) => {
    switch (role) {
      case 'translator':
        return <UserCheck className="h-4 w-4 text-green-600" />
      case 'reviewer2':
        return <User className="h-4 w-4 text-purple-600" />
      case 'arbitrator':
        return <Gavel className="h-4 w-4 text-orange-600" />
      default:
        return <User className="h-4 w-4 text-gray-600" />
    }
  }

  const getRoleBadge = (role: string) => {
    switch (role) {
      case 'translator':
        return <Badge variant="outline" className="text-xs bg-green-50 text-green-700 border-green-200">Translator</Badge>
      case 'reviewer2':
        return <Badge variant="outline" className="text-xs bg-purple-50 text-purple-700 border-purple-200">Reviewer 2</Badge>
      case 'arbitrator':
        return <Badge variant="outline" className="text-xs bg-orange-50 text-orange-700 border-orange-200">Arbitrator</Badge>
      default:
        return <Badge variant="outline" className="text-xs">Unknown</Badge>
    }
  }

  return (
    <Card className="w-full">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle className="text-lg flex items-center gap-2">
            <Gavel className="h-5 w-5 text-orange-600" />
            Final Review Comments
          </CardTitle>
          {!isReplying && !hasArbitratorComment && (
            <Button
              variant="outline"
              size="sm"
              onClick={handleReply}
              className="flex items-center gap-2"
            >
              <MessageSquare className="h-3 w-3" />
              Add Final Comment
            </Button>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-4 pb-6">
        {/* Comments List */}
        <div className="space-y-3 max-h-48 overflow-y-auto">
          {allComments.map((comment) => (
            <div
              key={comment.id}
              className={`p-3 rounded-lg border ${
                comment.isReply 
                  ? 'bg-gray-50 border-gray-200 ml-4' 
                  : 'bg-white border-gray-300'
              }`}
            >
              <div className="flex items-start gap-2 mb-2">
                {getRoleIcon(comment.role)}
                <div className="flex-1">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-sm font-medium text-gray-900">
                      {comment.author}
                    </span>
                    {getRoleBadge(comment.role)}
                  </div>
                  <p className="text-xs text-gray-500">
                    {comment.timestamp}
                    {comment.content.includes('(edited)') && (
                      <span className="text-xs text-gray-400 ml-2">(edited)</span>
                    )}
                  </p>
                </div>
                {comment.role === 'arbitrator' && !isEditing && (
                  <Button size="sm" variant="outline" className="h-7 px-3 text-xs border-orange-300 text-orange-700 hover:bg-orange-50 hover:border-orange-400" onClick={() => handleStartEdit(comment.id)}>
                    Edit
                  </Button>
                )}
              </div>
              <p className="text-sm text-gray-700 leading-relaxed">
                {editingCommentId === comment.id && isEditing ? (
                  <>
                    <textarea
                      value={editingText}
                      onChange={(e) => setEditingText(e.target.value)}
                      className="w-full bg-white border border-gray-300 rounded-lg p-3 text-sm leading-relaxed resize-none focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-transparent mb-2"
                      rows={3}
                    />
                    {/* Remove Save/Cancel controls per request */}
                  </>
                ) : (
                  comment.content
                )}
              </p>
            </div>
          ))}
        </div>

        {/* Reply Section */}
        {isReplying && !hasArbitratorComment && (
          <div className="border-t pt-3">
            <div className="space-y-3">
              <textarea
                value={newComment}
                onChange={handleTextareaChange}
                placeholder={isReadonly ? "Comment submitted - click Undo to edit" : "Add your final decision comment..."}
                className={`w-full border rounded-lg p-3 text-sm leading-relaxed resize-none focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-transparent ${
                  isReadonly 
                    ? 'bg-gray-100 border-gray-200 text-gray-600 cursor-not-allowed' 
                    : 'bg-white border-gray-300'
                }`}
                rows={3}
                readOnly={isReadonly}
              />
              {isReadonly && onUndo && (
                <div className="text-xs text-gray-500 italic">
                  This comment was submitted with your action. Click "Undo" to edit it again.
                </div>
              )}
              {/* Remove Send/Cancel controls per request */}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
} 