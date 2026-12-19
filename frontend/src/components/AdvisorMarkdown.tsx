"use client";

import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

// Tailwind-styled element map matching the app's dark theme.
// Security: `img` is blocked (no tracking pixels / data exfil) and `a` forces
// noopener noreferrer. Raw HTML and javascript: URLs are already neutralized
// by react-markdown defaults (no rehype-raw, default urlTransform) — do not
// add rehype-raw or override urlTransform here.
const components: Components = {
  h1: ({ children }) => <h2 className="text-lg font-bold mt-3 text-gray-100">{children}</h2>,
  h2: ({ children }) => <h3 className="text-base font-semibold mt-3 text-gray-100">{children}</h3>,
  h3: ({ children }) => <h4 className="text-sm font-semibold mt-2 text-gray-100">{children}</h4>,
  p: ({ children }) => <p className="my-1 leading-relaxed">{children}</p>,
  ul: ({ children }) => <ul className="list-disc pl-5 my-1 space-y-1">{children}</ul>,
  ol: ({ children }) => <ol className="list-decimal pl-5 my-1 space-y-1">{children}</ol>,
  li: ({ children }) => <li className="leading-relaxed">{children}</li>,
  strong: ({ children }) => <strong className="font-semibold text-gray-100">{children}</strong>,
  // Muted italic keeps the mandated `_..._` disclaimer visually distinct from body text.
  em: ({ children }) => <em className="italic text-gray-400">{children}</em>,
  del: ({ children }) => <del className="text-gray-500">{children}</del>,
  a: ({ children, href }) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="text-blue-400 underline hover:text-blue-300"
    >
      {children}
    </a>
  ),
  code: ({ children }) => (
    <code className="bg-gray-800 text-amber-300 rounded px-1 py-0.5 text-[0.85em] font-mono">
      {children}
    </code>
  ),
  // Block code: `pre` is the container; reset the inline `code` styling inside it.
  pre: ({ children }) => (
    <pre className="bg-gray-800 border border-gray-700 rounded-lg p-3 my-2 overflow-x-auto text-xs font-mono [&_code]:bg-transparent [&_code]:p-0 [&_code]:rounded-none [&_code]:text-gray-200">
      {children}
    </pre>
  ),
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-gray-600 pl-3 my-2 text-gray-400 italic">
      {children}
    </blockquote>
  ),
  hr: () => <hr className="border-gray-700 my-3" />,
  table: ({ children }) => (
    <div className="overflow-x-auto my-2">
      <table className="min-w-full text-xs border-collapse border border-gray-700">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-gray-800">{children}</thead>,
  th: ({ children }) => (
    <th className="border border-gray-700 px-2 py-1 text-left font-semibold text-gray-100">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="border border-gray-700 px-2 py-1 text-gray-300">{children}</td>
  ),
  // Security: never load image URLs — render an inert placeholder instead.
  img: ({ alt }) => (
    <span className="text-gray-500 text-xs italic">[image blocked{alt ? `: ${alt}` : ""}]</span>
  ),
};

export default function AdvisorMarkdown({ content }: { content: string }) {
  return (
    <Markdown remarkPlugins={[remarkGfm]} components={components}>
      {content}
    </Markdown>
  );
}
