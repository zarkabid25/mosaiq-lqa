# Term Base Components

This directory contains modular components for the Term Base step in job creation, breaking down the previously monolithic `term-base-step.tsx` into focused, reusable components.

## Component Structure

### Core Components

- **`TermBaseConfig`** - Handles the enable/disable toggle and project validation
- **`ExistingTermBases`** - Manages selection from available glossaries
- **`FileUpload`** - Handles file selection, upload, and display
- **`ColumnMapping`** - Manages source and target column selection
- **`SaveTemplateDialog`** - Dialog for saving glossary templates

### Utility Files

- **`utils.ts`** - Contains file reading functions (`readHeaders`)
- **`index.ts`** - Exports all components for easy importing

## Benefits of This Structure

1. **Maintainability** - Each component has a single responsibility
2. **Reusability** - Components can be used in other parts of the application
3. **Testability** - Smaller components are easier to test
4. **Readability** - Main component is now much cleaner and easier to understand
5. **Debugging** - Issues can be isolated to specific components

## Usage

```tsx
import {
  TermBaseConfig,
  ExistingTermBases,
  FileUpload,
  ColumnMapping,
  SaveTemplateDialog,
  readHeaders
} from "./term-base"
```

## File Size Reduction

- **Before**: `term-base-step.tsx` was 736 lines
- **After**: Main file is now ~200 lines, with focused components of 50-100 lines each

## Props Interface

Each component has a well-defined props interface, making it clear what data and callbacks are required for proper functionality.
