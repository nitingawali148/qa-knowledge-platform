"use client";

import { Children, Fragment, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

const BR = /<br\s*\/?>/i;

// LLMs often put <br> inside table cells. Raw HTML stays disabled (no XSS from
// model output); instead, literal "<br>" text is turned into real line breaks.
function withBreaks(children: ReactNode): ReactNode {
  return Children.map(children, (child) => {
    if (typeof child !== "string" || !BR.test(child)) return child;
    const parts = child.split(/<br\s*\/?>/gi);
    return parts.map((part, i) => (
      <Fragment key={i}>
        {part}
        {i < parts.length - 1 && <br />}
      </Fragment>
    ));
  });
}

const components: Components = {
  a: (props) => <a {...props} target="_blank" rel="noreferrer noopener" />,
  td: ({ children, ...props }) => <td {...props}>{withBreaks(children)}</td>,
  th: ({ children, ...props }) => <th {...props}>{withBreaks(children)}</th>,
  li: ({ children, ...props }) => <li {...props}>{withBreaks(children)}</li>,
  p: ({ children, ...props }) => <p {...props}>{withBreaks(children)}</p>,
};

// gpt-oss models cite as 【1†L3-L5】; normalise to the [1] style the prompt asks for.
function normalizeCitations(text: string): string {
  return text.replace(/【(\d+)(?:†[^】]*)?】/g, "[$1]");
}

export default function Markdown({ children }: { children: string }) {
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {normalizeCitations(children)}
      </ReactMarkdown>
    </div>
  );
}
