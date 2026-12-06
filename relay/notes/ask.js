// "Ask": a question from the tablet's Ask page, answered by Claude using the
// same read-only tools the MCP connector offers. Returns plain text plus the
// documents and pages Claude read, so the tablet can show where it came from.
import Anthropic from "@anthropic-ai/sdk";
import { betaZodTool } from "@anthropic-ai/sdk/helpers/beta/zod";
import { z } from "zod/v4";

export const MODEL = "claude-opus-5-5";

const SYSTEM = `You answer questions about Dakota's own reMarkable Paper Pro documents: handwritten notebooks (text recognised by reMarkable; it can contain recognition mistakes), PDFs and ebooks (their printed text) and what Dakota highlighted or wrote on them. Dakota is a physician; the tablet holds no patient data.
Use the tools to find and read the documents before answering. Answer only from what they say; if they don't cover something, say so plainly rather than filling in from general knowledge (you may add brief general context if clearly marked as such).
The answer is shown on an e-ink tablet: plain text, no Markdown symbols (no #, *, or tables). Short paragraphs; a simple "- " list is fine. Keep it under about 250 words unless asked for more. After each fact, name its source in square brackets like [Ward notes p. 3].`;

export function makeAsk({ tools, client = new Anthropic(), model = MODEL, log = () => {} }) {
  return async function ask({ question, document }) {
    const q = String(question || "").trim().slice(0, 2000);
    if (!q) return { answer: "Ask me something about your notes.", sources: [] };
    const read = []; // documents and pages opened, in order
    // what was read, by the title the document really has ("# Folder/Title" heads read_document)
    const note = (text, from, to) => {
      const m = /^# (.+)$/m.exec(text);
      if (!m) return;
      const document = m[1].trim();
      const same = read.find((r) => r.document === document && r.from === (from ?? null) && r.to === (to ?? null));
      if (!same) read.push({ document, from: from ?? null, to: to ?? null });
    };

    const runTools = [
      betaZodTool({
        name: "search_notes",
        description: "Full-text search across handwritten notebooks, PDF/ebook text and highlights. Returns pages with snippets and title matches.",
        inputSchema: z.object({ query: z.string(), limit: z.number().int().min(1).max(50).optional() }),
        run: async (a) => tools.search(a),
      }),
      betaZodTool({
        name: "list_documents",
        description: "List documents by title words, folder, kind (notebook, pdf, epub) or how recently they were added or changed.",
        inputSchema: z.object({
          title: z.string().optional(),
          folder: z.string().optional(),
          kind: z.enum(["notebook", "pdf", "epub"]).optional(),
          changed_within_days: z.number().int().min(1).max(3650).optional(),
        }),
        run: async (a) => tools.listDocuments(a),
      }),
      betaZodTool({
        name: "read_document",
        description: "Read one document page by page: printed text, highlights and handwriting. Long documents come in parts; ask again with from_page.",
        inputSchema: z.object({ document: z.string(), from_page: z.number().int().min(1).optional(), to_page: z.number().int().min(1).optional() }),
        run: async (a) => {
          const text = tools.readDocument(a);
          note(text, a.from_page, a.to_page);
          return text;
        },
      }),
      betaZodTool({
        name: "recent_notes",
        description: "Handwritten pages written or changed in the last N days, newest first.",
        inputSchema: z.object({ days: z.number().int().min(1).max(365).optional(), limit: z.number().int().min(1).max(100).optional() }),
        run: async (a) => tools.recent(a),
      }),
    ];

    const prompt = document ? `${q}\n\n(I'm asking about the document "${String(document).slice(0, 300)}".)` : q;
    const runner = client.beta.messages.toolRunner({
      model,
      max_tokens: 16000,
      max_iterations: 12,
      thinking: { type: "adaptive" },
      output_config: { effort: "medium" },
      betas: ["server-side-fallback-2026-07-01"],
      fallbacks: "default",
      system: SYSTEM,
      tools: runTools,
      messages: [{ role: "user", content: prompt }],
    });
    const final = await runner;
    if (final.stop_reason === "refusal") return { answer: "Claude declined to answer that one.", sources: read };
    const answer = final.content
      .filter((b) => b.type === "text")
      .map((b) => b.text)
      .join("\n")
      .trim();
    log(`ask: ${final.usage?.input_tokens ?? "?"} in, ${final.usage?.output_tokens ?? "?"} out, ${read.length} reads`);
    return { answer: answer || "I couldn't put an answer together. Try asking another way.", sources: read };
  };
}
