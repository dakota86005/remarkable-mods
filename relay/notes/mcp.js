// The MCP face of the notes server (Streamable HTTP, stateless, read-only).
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";
import { z } from "zod";

const RO = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };

const INSTRUCTIONS = `These are Dakota's reMarkable Paper Pro documents: handwritten notebooks (text recognised by reMarkable), PDFs and ebooks (their printed text) and the passages Dakota highlighted or wrote on them.
Find things with search_notes and list_documents, then read_document for the full text. Quote what the documents say and name the document and page you used. Handwriting recognition can be wrong: if a word looks odd, say what it probably is. Nothing here can change the documents.`;

export function buildMcpServer(tools) {
  const server = new McpServer({ name: "paper-notes", version: "0.1.0" }, { instructions: INSTRUCTIONS });
  const text = (s) => ({ content: [{ type: "text", text: s }] });

  server.registerTool(
    "search_notes",
    {
      title: "Search notes",
      description: "Full-text search across handwritten notebooks, PDF/ebook text and highlights. Returns matching pages with snippets, plus documents whose titles match.",
      inputSchema: { query: z.string().describe("Words to look for"), limit: z.number().int().min(1).max(50).optional() },
      annotations: RO,
    },
    async (a) => text(tools.search(a)),
  );
  server.registerTool(
    "list_documents",
    {
      title: "List documents",
      description: "List documents by title words, folder, kind (notebook, pdf, epub) or how recently they were added or changed. Use for questions like 'the AAFP article from this month'.",
      inputSchema: {
        title: z.string().optional(),
        folder: z.string().optional(),
        kind: z.enum(["notebook", "pdf", "epub"]).optional(),
        changed_within_days: z.number().int().min(1).max(3650).optional(),
      },
      annotations: RO,
    },
    async (a) => text(tools.listDocuments(a)),
  );
  server.registerTool(
    "read_document",
    {
      title: "Read document",
      description: "Read one document page by page: printed text, Dakota's highlights and Dakota's handwriting on each page. Long documents come in parts; ask again with from_page.",
      inputSchema: {
        document: z.string().describe("Title or id from search_notes/list_documents"),
        from_page: z.number().int().min(1).optional(),
        to_page: z.number().int().min(1).optional(),
      },
      annotations: RO,
    },
    async (a) => text(tools.readDocument(a)),
  );
  server.registerTool(
    "recent_notes",
    {
      title: "Recent notes",
      description: "Handwritten pages written or changed in the last N days, newest first, with their text.",
      inputSchema: { days: z.number().int().min(1).max(365).optional(), limit: z.number().int().min(1).max(100).optional() },
      annotations: RO,
    },
    async (a) => text(tools.recent(a)),
  );
  server.registerTool(
    "index_status",
    { title: "Index status", description: "How much is indexed and when the tablet and cloud were last read.", inputSchema: {}, annotations: RO },
    async () => text(tools.status()),
  );
  return server;
}

// One request in, one answer out: no sessions to keep.
export async function handleMcp(tools, req, res, body) {
  const server = buildMcpServer(tools);
  const transport = new StreamableHTTPServerTransport({ sessionIdGenerator: undefined, enableJsonResponse: true });
  res.on("close", () => {
    transport.close();
    server.close();
  });
  await server.connect(transport);
  await transport.handleRequest(req, res, body);
}
