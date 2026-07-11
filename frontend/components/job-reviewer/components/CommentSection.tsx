import React, { useState, useEffect } from 'react'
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

interface CommentSectionProps {
  segmentId: string
  currentSegment: any
  userRole?: 'reviewer1' | 'translator' | 'reviewer2'
  onCommentAdded?: (comment: string) => void
  isCommentReadonly?: boolean
  onUndoComment?: () => void
  currentComment?: string
}

// Mock comments data
const MOCK_COMMENTS: Comment[] = [
  {
    id: '1',
    author: 'Reviewer 1',
    role: 'reviewer1',
    content: 'The translation looks good overall, but I noticed a minor terminology inconsistency in line 3.',
    timestamp: '2024-01-15 10:30 AM'
  },
  {
    id: '2',
    author: 'Translator',
    role: 'translator',
    content: 'Thank you for the feedback. I have updated the terminology to be more consistent.',
    timestamp: '2024-01-15 11:45 AM',
    isReply: true
  },
  {
    id: '3',
    author: 'Reviewer 1',
    role: 'reviewer1',
    content: 'Perfect! The changes look much better now.',
    timestamp: '2024-01-15 02:15 PM'
  },
  {
    id: '4',
    author: 'Translator',
    role: 'translator',
    content: 'I have reviewed the segment and made the necessary corrections. The terminology is now consistent throughout.',
    timestamp: '2024-01-15 03:20 PM'
  },
  {
    id: '5',
    author: 'Translator',
    role: 'translator',
    content: 'Please note that I have also improved the flow of the translation to make it more natural in the target language.',
    timestamp: '2024-01-15 04:15 PM'
  }
]

export function CommentSection({ segmentId, currentSegment, userRole = 'reviewer2', onCommentAdded, isCommentReadonly = false, onUndoComment, currentComment = '' }: CommentSectionProps) {
  const [comments, setComments] = useState<Comment[]>([])
  const [newComment, setNewComment] = useState('')
  const [isReplying, setIsReplying] = useState(false)
  const [isEditing, setIsEditing] = useState(false)
  const [editingCommentId, setEditingCommentId] = useState<string | null>(null)
  const [editingText, setEditingText] = useState('')

  // Sync newComment with parent component's comment when it changes
  useEffect(() => {
    setNewComment(currentComment)
  }, [currentComment, segmentId])

  // Load comments from API data (guard against infinite re-renders)
  useEffect(() => {
    const apiComments: Comment[] = []
    
    // For Reviewer2 view: do NOT show any Reviewer 2 content unless an actual reviewer2 comment exists.
    // So we skip adding reviewer2 rationale entirely when userRole === 'reviewer2'.
    if (userRole !== 'reviewer2') {
      if (currentSegment?.rationale) {
        apiComments.push({
          id: 'reviewer2_rationale',
          author: 'Reviewer 2',
          role: 'reviewer2',
          content: currentSegment.rationale,
          timestamp: currentSegment.reviewed_at ? new Date(currentSegment.reviewed_at).toLocaleString() : 'N/A'
        })
      }
    }
    
    // Add translator comments if they exist
    if (currentSegment?.translator_comment) {
      apiComments.push({
        id: 'translator_comment',
        author: 'Translator',
        role: 'translator',
        content: currentSegment.translator_comment,
        timestamp: currentSegment.reviewed_at ? new Date(currentSegment.reviewed_at).toLocaleString() : 'N/A'
      })
    }
    
    // Add reviewer 2 comment (single, user's own). Only show if present.
    if (currentSegment?.comment) {
      apiComments.push({
        id: 'reviewer2_comment',
        author: currentSegment.reviewer2_name || 'Reviewer 2',
        role: 'reviewer2',
        content: currentSegment.comment,
        timestamp: currentSegment.reviewed_at ? new Date(currentSegment.reviewed_at).toLocaleString() : 'N/A'
      })
    }

    // Add arbitrator comment if available on the segment
    // Prefer explicit arbitrator_comment; fallback to comment when arbitrator_name exists
    const arbitratorComment: string | null =
      currentSegment?.arbitrator_comment ?? (currentSegment?.arbitrator_name && currentSegment?.comment ? currentSegment.comment : null)
    if (arbitratorComment) {
      apiComments.push({
        id: 'arbitrator_comment',
        author: currentSegment.arbitrator_name || 'Arbitrator',
        role: 'arbitrator',
        content: arbitratorComment,
        timestamp: currentSegment.arbitrated_at
          ? new Date(currentSegment.arbitrated_at).toLocaleString()
          : (currentSegment.updated_at ? new Date(currentSegment.updated_at).toLocaleString() : 'N/A')
      })
    }
    
    // Use only API-derived comments; do not fallback to mock data
    const nextStr = JSON.stringify(apiComments)
    const prevStr = JSON.stringify(comments)
    if (nextStr !== prevStr) {
      setComments(apiComments)
    }
  }, [
    segmentId,
    userRole,
    currentSegment?.translator_comment,
    currentSegment?.comment,
    currentSegment?.reviewed_at,
    currentSegment?.rationale,
    currentSegment?.reviewer2_name,
    currentSegment?.arbitrator_comment,
    currentSegment?.arbitrated_at,
    currentSegment?.arbitrator_name,
    comments
  ])

  // Build the list to render
  let reviewer2Comments: Comment[] = []
  if (userRole === 'reviewer2') {
    const latestReviewer2 = comments.filter(c => c.role === 'reviewer2').slice(-1)[0]
    // If reviewer2 has NOT added any comment yet, show only translator comments; else show translator + latest reviewer2
    if (latestReviewer2) {
      reviewer2Comments = [
        ...comments.filter(c => c.role === 'translator' && !c.isReply).slice(-1),
        latestReviewer2,
      ]
    } else {
      reviewer2Comments = comments.filter(c => c.role === 'translator' && !c.isReply).slice(-1)
    }
  } else {
    reviewer2Comments = comments
  }

  const hasReviewer2Comment = comments.some(c => c.role === 'reviewer2')

  const handleAddComment = () => {
    if (newComment.trim()) {
      if (hasReviewer2Comment) {
        // Enforce single comment
        setIsReplying(false)
        setNewComment('')
        return
      }
      const comment: Comment = {
        id: Date.now().toString(),
        author: 'Reviewer 2',
        role: 'reviewer2',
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
      
      setComments([...comments, comment])
      setNewComment('')
      setIsReplying(false)
      
      // Call the callback to notify parent component
      if (onCommentAdded) {
        onCommentAdded(newComment)
      }
    }
  }

  const handleReply = () => {
    setIsReplying(true)
  }

  const handleCancelReply = () => {
    setIsReplying(false)
    setNewComment('')
  }

  const handleStartEdit = (commentId: string) => {
    const target = comments.find(c => c.id === commentId && c.role === 'reviewer2')
    if (!target) return
    setEditingCommentId(commentId)
    setEditingText(target.content)
    setIsEditing(true)
  }

  const handleSaveEdit = () => {
    if (!editingCommentId) return
    setComments(prev => prev.map(c => {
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
      case 'reviewer1':
        return <User className="h-4 w-4 text-blue-600" />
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
      case 'reviewer1':
        return <Badge variant="outline" className="text-xs bg-blue-50 text-blue-700 border-blue-200">Reviewer 1</Badge>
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
            <MessageSquare className="h-5 w-5 text-gray-600" />
            {userRole === 'reviewer2' ? 'Translator Comment & Replies' : 'Comments'}
          </CardTitle>
          {!isReplying && !hasReviewer2Comment && (
            <Button
              variant="outline"
              size="sm"
              onClick={handleReply}
              className="flex items-center gap-2"
            >
              <MessageSquare className="h-3 w-3" />
              Comment
            </Button>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Comments List */}
        <div className="space-y-3 max-h-48 overflow-y-auto">
          {reviewer2Comments.map((comment) => (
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
                {comment.role === 'reviewer2' && !isEditing && userRole !== 'reviewer2' && (
                  <Button size="sm" variant="outline" className="h-7 px-3 text-xs border-purple-300 text-purple-700 hover:bg-purple-50 hover:border-purple-400" onClick={() => handleStartEdit(comment.id)}>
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
                      className="w-full bg-white border border-gray-300 rounded-lg p-3 text-sm leading-relaxed resize-none focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent mb-2"
                      rows={3}
                    />
                    {userRole !== 'reviewer2' && (
                      <div className="flex items-center gap-2">
                        <Button size="sm" onClick={handleSaveEdit}>Save</Button>
                        <Button size="sm" variant="outline" onClick={handleCancelEdit}>Cancel</Button>
                      </div>
                    )}
                  </>
                ) : (
                  comment.content
                )}
              </p>
            </div>
          ))}
        </div>

        {/* Reply Section */}
        {isReplying && !hasReviewer2Comment && (
          <div className="border-t pt-3">
            <div className="space-y-3">
              <textarea
                value={newComment}
                onChange={(e) => {
                  if (!isCommentReadonly) {
                    setNewComment(e.target.value)
                    // Call onCommentAdded callback to update parent component
                    if (onCommentAdded) {
                      onCommentAdded(e.target.value)
                    }
                  }
                }}
                placeholder={isCommentReadonly ? "Comment submitted - click Undo to edit" : "Add your comment..."}
                className={`w-full border rounded-lg p-3 text-sm leading-relaxed resize-none focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent ${
                  isCommentReadonly 
                    ? 'bg-gray-100 border-gray-200 text-gray-600 cursor-not-allowed' 
                    : 'bg-white border-gray-300'
                }`}
                rows={3}
                readOnly={isCommentReadonly}
              />
              {isCommentReadonly && onUndoComment && (
                <div className="text-xs text-gray-500 italic">
                  This comment was submitted with your action. Click "Undo" to edit it again.
                </div>
              )}
              <div className="flex items-center gap-2">
                {userRole !== 'reviewer2' && (
                  <>
                    <Button
                      onClick={handleAddComment}
                      disabled={!newComment.trim() || isCommentReadonly}
                      className="flex items-center gap-2"
                      size="sm"
                    >
                      <Send className="h-3 w-3" />
                    </Button>
                    <Button
                      variant="outline"
                      onClick={handleCancelReply}
                      size="sm"
                    >
                      Cancel
                    </Button>
                  </>
                )}
                {isCommentReadonly && onUndoComment && (
                  <Button
                    variant="outline"
                    onClick={onUndoComment}
                    size="sm"
                    className="text-orange-600 border-orange-300 hover:bg-orange-50"
                  >
                    Undo
                  </Button>
                )}
              </div>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
} 