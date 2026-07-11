# Job Reviewer Components

This directory contains the refactored job reviewer components, organized for better performance and maintainability.

## 📁 Directory Structure

```
components/job-reviewer/
├── components/           # Reusable UI components
│   ├── Header.tsx       # Main header with navigation
│   ├── DrawerToggle.tsx # Toggle buttons for drawers
│   ├── FullContextDrawer.tsx # Left side drawer for context
│   ├── TbMatchesDrawer.tsx   # Right side drawer for TB matches
│   ├── SegmentContent.tsx    # Source and target display
│   ├── EditSection.tsx       # Edited target and comment/rationale
│   ├── CommentBox.tsx        # Comment box for translator workflow
│   ├── ErrorsSection.tsx     # Error management
│   ├── ActionButtons.tsx     # Main action buttons
│   └── Dialogs.tsx          # Modal dialogs
├── lqa-reviewer.tsx     # Main LQA Reviewer component (with API integration)
├── TranslatorReviewer.tsx # Main Translator Reviewer component
├── types.ts             # TypeScript interfaces
├── constants.ts         # Constants and mock data
├── utils.ts             # Utility functions
├── index.ts             # Export barrel
└── README.md            # This file
```

## 🧩 Component Breakdown

### Main Components
- **LQAReviewer**: Complete LQA review interface with full editing capabilities
- **TranslatorReviewer**: Simplified translator review interface with comment-based workflow

### Reusable Components
- **Header**: Navigation header with segment info and controls
- **DrawerToggle**: Toggle buttons for side drawers
- **FullContextDrawer**: Left drawer with context table and filtering
- **TbMatchesDrawer**: Right drawer with TB matches table
- **SegmentContent**: Source and target text display
- **EditSection**: Editable target and comment/rationale sections
- **CommentBox**: Comment input with mandatory/optional states
- **ErrorsSection**: Error management with add/remove functionality
- **ActionButtons**: Main action buttons (Accept, Reject, etc.)
- **Dialogs**: Modal dialogs for context and TB matches

## 🎯 Key Improvements

### Performance
- **Component Separation**: Each logical UI block is now a separate component
- **Reduced Re-renders**: Components only re-render when their specific props change
- **Memoization Ready**: Components are structured for easy React.memo optimization
- **Lazy Loading**: Components can be easily lazy-loaded if needed

### Maintainability
- **Single Responsibility**: Each component has one clear purpose
- **Reusable**: Components can be reused across different reviewer types
- **Type Safety**: Full TypeScript support with proper interfaces
- **Consistent API**: All components follow the same prop patterns

### Code Organization
- **Shared Types**: Common interfaces in `types.ts`
- **Constants**: Mock data and configuration in `constants.ts`
- **Utilities**: Helper functions in `utils.ts`
- **Barrel Exports**: Clean imports via `index.ts`

## 🔧 Usage

### Basic Usage
```tsx
import { LQAReviewer, TranslatorReviewer } from '@/components/job-reviewer'

// LQA Reviewer (full editing capabilities)
<LQAReviewer jobId="123" jobName="Sample Job" fileName="test.xlsx" />

// Translator Reviewer (simplified workflow)
<TranslatorReviewer jobId="123" jobName="Sample Job" fileName="test.xlsx" />
```

### Individual Components
```tsx
import { Header, ActionButtons, CommentBox } from '@/components/job-reviewer'

// Use individual components as needed
<CommentBox 
  comment="Sample comment"
  isRejected={false}
  isEditMode={true}
  onCommentChange={(value) => console.log(value)}
/>
```

## 🚀 Translator Workflow

The TranslatorReviewer component implements a simplified workflow:

### Key Features:
1. **Simplified Actions**: Only Accept and Reject buttons (no Edit or Translator View)
2. **Comment System**: 
   - **Required** when rejecting a segment
   - **Optional** when accepting a segment
3. **Conditional Error Display**: Error box only shows when segment is rejected
4. **No Track Changes**: Simplified editing without track changes functionality

### Workflow:
1. **Accept**: Optional comment, moves to next segment
2. **Reject**: Required comment + error selection, then submit
3. **Validation**: Prevents submission without comment when rejected

## 🚀 Benefits

1. **Better Performance**: Smaller components mean fewer unnecessary re-renders
2. **Easier Testing**: Each component can be tested in isolation
3. **Improved Debugging**: Issues are easier to isolate to specific components
4. **Enhanced Reusability**: Components can be used in different contexts
5. **Cleaner Code**: Each file has a single, clear responsibility
6. **Better TypeScript Support**: Proper typing throughout the component tree
7. **Workflow Optimization**: Simplified translator workflow reduces complexity

## 🔄 Migration

The refactored components maintain the same API as the original monolithic components, so existing usage should work without changes. The main difference is that the code is now organized into smaller, more manageable pieces with optimized workflows for different user types. 