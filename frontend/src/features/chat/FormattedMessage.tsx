import React from 'react';
import { AIMarkdown } from '../../components/ui/AIMarkdown';

export interface FormattedMessageProps {
  content: string;
  isUser?: boolean;
  className?: string;
}

/**
 * FormattedMessage component for chat bubbles.
 * Backed by the unified AIMarkdown renderer for full GFM, KaTeX math,
 * responsive tables, and code syntax highlighting.
 */
export const FormattedMessage: React.FC<FormattedMessageProps> = ({
  content,
  isUser = false,
  className = '',
}) => {
  return <AIMarkdown content={content} isUser={isUser} className={className} />;
};

export default FormattedMessage;
