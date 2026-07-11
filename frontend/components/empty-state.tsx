import React from "react";
import { FolderOpen } from "lucide-react";

type EmptyStateProps = {
  title?: string;
  description?: string;
  icon?: React.ElementType;
  className?: string;
};

export const EmptyState: React.FC<EmptyStateProps> = ({
  title = "No items",
  description = "",
  icon: Icon = FolderOpen,
  className = "",
}) => {
  return (
    <div className={`text-center py-12 ${className}`}>
      <Icon className="w-16 h-16 text-gray-400 mx-auto mb-4" />
      <h3 className="text-lg font-semibold text-gray-900 mb-2">{title}</h3>
      {description ? <p className="text-gray-600">{description}</p> : null}
    </div>
  );
};

export default EmptyState;
