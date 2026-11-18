import * as monaco from "monaco-editor";
import editorWorker from "monaco-editor/esm/vs/editor/editor.worker?worker";
import { loader } from "@monaco-editor/react";

(self as any).MonacoEnvironment = { getWorker: () => new editorWorker() };
loader.config({ monaco });

monaco.editor.defineTheme("guardian-navy", {
  base: "vs-dark",
  inherit: true,
  rules: [
    { token: "comment", foreground: "7F8BB0", fontStyle: "italic" },
    { token: "keyword", foreground: "EE9BAC" },
    { token: "string", foreground: "F7C6CF" },
    { token: "number", foreground: "F2B84B" },
    { token: "type", foreground: "8FD3C1" },
  ],
  colors: {
    "editor.background": "#0F1B3D",
    "editor.foreground": "#F2F4FA",
    "editorLineNumber.foreground": "#4A5A8A",
    "editorLineNumber.activeForeground": "#EE9BAC",
    "editor.selectionBackground": "#1F3366",
    "editor.lineHighlightBackground": "#16264F",
    "editorCursor.foreground": "#EE9BAC",
    "editorIndentGuide.background1": "#1F3366",
    "diffEditor.insertedTextBackground": "#3DBE8B33",
    "diffEditor.removedTextBackground": "#E5566D33",
  },
});
monaco.editor.defineTheme("guardian-blush", {
  base: "vs",
  inherit: true,
  rules: [
    { token: "keyword", foreground: "B4345A" },
    { token: "string", foreground: "1F3366" },
    { token: "comment", foreground: "6B7699", fontStyle: "italic" },
  ],
  colors: { "editor.background": "#FFFFFF", "editor.lineHighlightBackground": "#FDECEF" },
});

export { monaco };
