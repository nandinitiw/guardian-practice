import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

export default function Markdown({ children, onInsert }: { children: string; onInsert?: (code: string) => void }) {
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          pre({ children: kids, ...rest }) {
            const child: any = Array.isArray(kids) ? kids[0] : kids;
            const code = String(child?.props?.children ?? "").replace(/\n$/, "");
            return (
              <div className="relative">
                <pre {...rest}>{kids}</pre>
                {onInsert && code && (
                  <button className="btn-ghost absolute right-1 top-1 border border-line bg-panel" onClick={() => onInsert(code)}>
                    Insert into editor
                  </button>
                )}
              </div>
            );
          },
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
