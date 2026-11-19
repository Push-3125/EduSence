import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { AIMarkdown } from './src/components/ui/AIMarkdown';
import { normalizeAIMarkdown, protectCurrencySymbols } from './src/lib/normalizeAIMarkdown';

const codeSnippet = '```typescript\nconst add = (a: number, b: number) => a + b;\n```';
console.log('1. Normalized codeSnippet:');
console.log(JSON.stringify(normalizeAIMarkdown(codeSnippet)));

const html = renderToStaticMarkup(React.createElement(AIMarkdown, { content: codeSnippet }));
console.log('2. Rendered Code HTML:');
console.log(html);

const currencyText = 'Gói Pro có giá $100 hoặc $200 mỗi năm.';
console.log('3. protectCurrencySymbols:');
console.log(JSON.stringify(protectCurrencySymbols(currencyText)));
