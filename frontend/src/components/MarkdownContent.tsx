import ReactMarkdown, { type Components } from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import "highlight.js/styles/github-dark.css";

type MarkdownContentProps = { content: string };

const safeComponents: Components = {
  img: ({ alt }) => (
    <span className="markdown-image-placeholder">
      Image not loaded{alt ? `: ${alt}` : ""}
    </span>
  ),
};

export default function MarkdownContent({ content }: MarkdownContentProps) {
  return (
    <ReactMarkdown components={safeComponents} rehypePlugins={[rehypeHighlight]}>
      {content}
    </ReactMarkdown>
  );
}
