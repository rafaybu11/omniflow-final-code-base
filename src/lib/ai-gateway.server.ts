import { createAnthropic } from "@ai-sdk/anthropic";
import { createOpenAICompatible } from "@ai-sdk/openai-compatible";
import type { LanguageModel } from "ai";
import { resolveChatConfig, resolveEmbeddingConfig } from "./ai-config.server";

/** Model name used only when the app runs on Lovable (AI_PROVIDER=lovable). Other providers use AI_MODEL. */
export const OMNIFLOW_CLAUDE_MODEL = "anthropic/claude-sonnet-5";

/** Embedding model used only when the app runs on Lovable. Other setups use EMBED_MODEL. */
export const OMNIFLOW_EMBEDDING_MODEL = "google/gemini-embedding-2";

/**
 * The one place that connects the app to an AI service.
 * Which service is used comes from your .env settings (see ai-config.server.ts).
 * Every feature calls `createAiProvider(key)(modelName)`; when AI_MODEL is set it wins over the name passed in.
 */
export function createAiProvider(apiKey?: string): (modelId: string) => LanguageModel {
  const config = resolveChatConfig(process.env, apiKey);
  if (!config.ok) throw new Error(config.reason);
  const pick = (callerModel: string) => config.model ?? callerModel;

  if (config.provider === "lovable") {
    const provider = createAnthropic({
      baseURL: "https://ai.gateway.lovable.dev/v1",
      apiKey: config.apiKey,
      headers: { "X-Lovable-AIG-SDK": "vercel-ai-sdk" },
    });
    return (modelId) => provider(pick(modelId));
  }

  if (config.provider === "anthropic") {
    const provider = createAnthropic({
      apiKey: config.apiKey,
      ...(config.baseURL ? { baseURL: config.baseURL } : {}),
    });
    return (modelId) => provider(pick(modelId));
  }

  const provider = createOpenAICompatible({
    name: config.provider,
    apiKey: config.apiKey,
    baseURL: config.baseURL ?? "",
    ...(config.supportsStructuredOutputs !== undefined
      ? { supportsStructuredOutputs: config.supportsStructuredOutputs }
      : {}),
  });
  return (modelId) => provider(pick(modelId));
}

/** True when a search (embedding) service is set up. When false, search features quietly switch off. */
export function embeddingsConfigured(): boolean {
  return resolveEmbeddingConfig(process.env).kind !== "off";
}

/** Split long text into overlapping, sentence-aware chunks for embedding. */
export function chunkText(text: string, target = 1100, overlap = 180): string[] {
  const clean = text.replace(/\r\n/g, "\n").trim();
  if (clean.length <= target) return clean ? [clean] : [];

  const sentences = clean.split(/(?<=[.!?\n])\s+/);
  const chunks: string[] = [];
  let current = "";

  for (const sentence of sentences) {
    if ((current + " " + sentence).trim().length > target && current) {
      chunks.push(current.trim());
      current = current.slice(Math.max(0, current.length - overlap));
    }
    current = (current ? current + " " : "") + sentence;
  }
  if (current.trim()) chunks.push(current.trim());
  return chunks.filter((c) => c.length > 0);
}

/** Turn texts into search vectors (max 50 per request). Returns empty vectors when search is not set up. */
export async function embedTexts(apiKey: string, inputs: string[]): Promise<number[][]> {
  const config = resolveEmbeddingConfig(process.env, apiKey);
  if (config.kind === "off") return inputs.map(() => []);
  if (config.kind === "invalid") throw new Error(config.reason);

  const out: number[][] = [];
  for (let i = 0; i < inputs.length; i += 50) {
    const batch = inputs.slice(i, i + 50);
    const res =
      config.kind === "lovable"
        ? await fetch("https://ai.gateway.lovable.dev/v1/embeddings", {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Lovable-API-Key": config.apiKey,
              "X-Lovable-AIG-SDK": "fetch",
            },
            body: JSON.stringify({ model: OMNIFLOW_EMBEDDING_MODEL, input: batch }),
          })
        : await fetch(`${config.baseURL}/embeddings`, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              ...(config.apiKey ? { Authorization: `Bearer ${config.apiKey}` } : {}),
            },
            body: JSON.stringify({ model: config.model, input: batch }),
          });

    if (!res.ok) {
      const body = await res.text().catch(() => "");
      if (res.status === 402) throw new Error("The workspace is out of AI credits. Add credits to keep indexing.");
      if (res.status === 429) throw new Error("The AI service is busy right now. Try again in a moment.");
      throw new Error(`Could not build the semantic index (${res.status}). ${body.slice(0, 200)}`);
    }

    const json = (await res.json()) as { data: { index: number; embedding: number[] }[] };
    const sorted = [...json.data].sort((a, b) => a.index - b.index);
    for (const item of sorted) {
      if (config.kind === "openai-compatible" && item.embedding.length !== config.dimensions) {
        throw new Error(
          `The search model returned vectors of size ${item.embedding.length}, but EMBED_DIM (and the database) expect ${config.dimensions}. Use a matching model or change both.`,
        );
      }
      out.push(item.embedding);
    }
  }
  return out;
}

export function cosine(a: number[], b: number[]): number {
  let dot = 0;
  let na = 0;
  let nb = 0;
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    dot += a[i]! * b[i]!;
    na += a[i]! * a[i]!;
    nb += b[i]! * b[i]!;
  }
  if (!na || !nb) return 0;
  return dot / (Math.sqrt(na) * Math.sqrt(nb));
}
