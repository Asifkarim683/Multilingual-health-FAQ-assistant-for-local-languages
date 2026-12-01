/**
 * Parse a safe Markdown subset into structured blocks and inline segments.
 * Never evaluates or emits raw HTML so XSS strings like <script> render verbatim as text.
 */

export function parseInlineSegments(text) {
  const segments = [];
  const tokenRegex = /(\*\*[^*]+\*\*|\[(\d+)\])/g;
  let lastIdx = 0;
  let match;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIdx) {
      segments.push({ type: 'text', value: text.slice(lastIdx, match.index) });
    }
    if (match[2]) {
      segments.push({ type: 'citation', id: Number(match[2]) });
    } else if (match[0].startsWith('**') && match[0].endsWith('**')) {
      segments.push({ type: 'bold', value: match[0].slice(2, -2) });
    }
    lastIdx = tokenRegex.lastIndex;
  }

  if (lastIdx < text.length) {
    segments.push({ type: 'text', value: text.slice(lastIdx) });
  }
  return segments;
}

export function parseMarkdownBlocks(markdown) {
  const lines = String(markdown || '').replace(/\r\n/g, '\n').split('\n');
  const blocks = [];
  let listBuffer = null;
  let paraBuffer = [];

  const flushPara = () => {
    if (paraBuffer.length > 0) {
      blocks.push({ type: 'paragraph', text: paraBuffer.join(' ') });
      paraBuffer = [];
    }
  };

  const flushList = () => {
    if (listBuffer && listBuffer.items.length > 0) {
      blocks.push(listBuffer);
      listBuffer = null;
    }
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) {
      flushPara();
      flushList();
      continue;
    }

    const headingMatch = line.match(/^#{1,3}\s+(.+)$/);
    if (headingMatch) {
      flushPara();
      flushList();
      blocks.push({ type: 'heading', text: headingMatch[1].trim() });
      continue;
    }

    const bulletMatch = line.match(/^[-*•]\s+(.+)$/);
    if (bulletMatch) {
      flushPara();
      if (!listBuffer || listBuffer.type !== 'ul') {
        flushList();
        listBuffer = { type: 'ul', items: [] };
      }
      listBuffer.items.push(bulletMatch[1].trim());
      continue;
    }

    const numMatch = line.match(/^\d+[.)]\s+(.+)$/);
    if (numMatch) {
      flushPara();
      if (!listBuffer || listBuffer.type !== 'ol') {
        flushList();
        listBuffer = { type: 'ol', items: [] };
      }
      listBuffer.items.push(numMatch[1].trim());
      continue;
    }

    flushList();
    paraBuffer.push(line);
  }

  flushPara();
  flushList();
  return blocks;
}
