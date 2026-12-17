/**
 * Decides which AI service OmniFlow talks to, based on environment settings.
 *
 * This file has no imports on purpose: it only reads settings and returns a plain
 * answer, so it is easy to test and cannot break the build.
 *
 * Chat / writing / reading AI:
 *   AI_PROVIDER = huggingface | openai-compatible | local | anthropic | lovable
 *   AI_API_KEY  = the key or token for that provider (any text works for "local")
 *   AI_MODEL    = the model name to use (required, except for "lovable")
 *   AI_BASE_URL = web address of the service (only for openai-compatible / optional elsewhere)
 *
 * Search (embeddings) AI, optional:
 *   EMBED_BASE_URL, EMBED_MODEL, EMBED_DIM (default 3072), EMBED_API_KEY (optional)
 */

export type Env = Record<string, string | undefined>;

export type ChatProvider = "lovable" | "huggingface" | "openai-compatible" | "anthropic";

export type ChatConfig =
  | { ok: true; provider: ChatProvider; apiKey: string; baseURL?: string; model?: string; supportsStructuredOutputs?: boolean }
  | { ok: false; reason: string };

export type EmbeddingConfig =
  | { kind: "off" }
  | { kind: "invalid"; reason: string }
  | { kind: "lovable"; apiKey: string }
  | { kind: "openai-compatible"; baseURL: string; model: string; dimensions: number; apiKey?: string };

export const HUGGINGFACE_BASE_URL = "https://router.huggingface.co/v1";
export const LOCAL_BASE_URL = "http://localhost:11434/v1";
export const DEFAULT_EMBED_DIMENSIONS = 3072;

function clean(value: string | undefined): string | undefined {
  const trimmed = value?.trim();
  return trimmed ? trimmed : undefined;
}

function stripSlash(url: string): string {
  return url.replace(/\/+$/, "");
}

/** The key for the chat AI. AI_API_KEY wins; LOVABLE_API_KEY is the old name. */
export function readAiKey(env: Env): string | undefined {
  return clean(env["AI_API_KEY"]) ?? clean(env["LOVABLE_API_KEY"]);
}

export function resolveChatConfig(env: Env, passedKey?: string): ChatConfig {
  const requested = clean(env["AI_PROVIDER"])?.toLowerCase();
  const apiKey = clean(passedKey) ?? readAiKey(env);
  const provider = requested ?? (clean(env["LOVABLE_API_KEY"]) ? "lovable" : undefined);

  if (!provider) {
    return {
      ok: false,
      reason: "AI is not set up. Add AI_PROVIDER, AI_API_KEY and AI_MODEL to your .env file (see .env.example).",
    };
  }

  const model = clean(env["AI_MODEL"]);
  const baseURL = clean(env["AI_BASE_URL"]);

  if (provider === "lovable") {
    if (!apiKey) return { ok: false, reason: "AI_PROVIDER=lovable needs LOVABLE_API_KEY (or AI_API_KEY)." };
    return { ok: true, provider: "lovable", apiKey, ...(model ? { model } : {}) };
  }

  if (provider === "huggingface") {
    if (!apiKey) return { ok: false, reason: "AI_PROVIDER=huggingface needs AI_API_KEY (your Hugging Face token)." };
    if (!model) return { ok: false, reason: "AI_MODEL is missing. Example: openai/gpt-oss-120b:fastest" };
    return { ok: true, provider: "huggingface", apiKey, baseURL: stripSlash(baseURL ?? HUGGINGFACE_BASE_URL), model };
  }

  if (provider === "local" || provider === "ollama") {
    if (!model) return { ok: false, reason: "AI_MODEL is missing. Use the name of a model you have installed locally." };
    return {
      ok: true,
      provider: "openai-compatible",
      apiKey: apiKey ?? "local",
      baseURL: stripSlash(baseURL ?? LOCAL_BASE_URL),
      model,
      supportsStructuredOutputs: true,
    };
  }

  if (provider === "openai-compatible") {
    if (!baseURL) return { ok: false, reason: "AI_PROVIDER=openai-compatible needs AI_BASE_URL (for example https://api.example.com/v1)." };
    if (!model) return { ok: false, reason: "AI_MODEL is missing." };
    return { ok: true, provider: "openai-compatible", apiKey: apiKey ?? "none", baseURL: stripSlash(baseURL), model };
  }

  if (provider === "anthropic") {
    if (!apiKey) return { ok: false, reason: "AI_PROVIDER=anthropic needs AI_API_KEY (your Anthropic key)." };
    if (!model) return { ok: false, reason: "AI_MODEL is missing. Use the model name from your Anthropic account." };
    return { ok: true, provider: "anthropic", apiKey, model, ...(baseURL ? { baseURL: stripSlash(baseURL) } : {}) };
  }

  return {
    ok: false,
    reason: `Unknown AI_PROVIDER "${provider}". Use huggingface, openai-compatible, local, anthropic or lovable.`,
  };
}

export function resolveEmbeddingConfig(env: Env, passedKey?: string): EmbeddingConfig {
  const baseURL = clean(env["EMBED_BASE_URL"]);

  if (baseURL) {
    const model = clean(env["EMBED_MODEL"]);
    if (!model) return { kind: "invalid", reason: "EMBED_MODEL is missing (EMBED_BASE_URL is set)." };
    const rawDim = clean(env["EMBED_DIM"]);
    const dimensions = rawDim ? Number(rawDim) : DEFAULT_EMBED_DIMENSIONS;
    if (!Number.isInteger(dimensions) || dimensions < 1 || dimensions > 8192) {
      return { kind: "invalid", reason: `EMBED_DIM must be a whole number between 1 and 8192 (got "${rawDim}").` };
    }
    const apiKey = clean(env["EMBED_API_KEY"]);
    return { kind: "openai-compatible", baseURL: stripSlash(baseURL), model, dimensions, ...(apiKey ? { apiKey } : {}) };
  }

  // Old behaviour: while running on Lovable, search used Lovable's own embedding service.
  // Only the settings decide this, never a key that a feature happens to pass in.
  const requested = clean(env["AI_PROVIDER"])?.toLowerCase();
  const lovableKey = clean(passedKey) ?? readAiKey(env);
  const onLovable = requested === "lovable" ? Boolean(lovableKey) : requested === undefined && Boolean(clean(env["LOVABLE_API_KEY"]));
  if (onLovable && lovableKey) {
    return { kind: "lovable", apiKey: lovableKey };
  }

  return { kind: "off" };
}
