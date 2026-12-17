import { describe, expect, it } from "bun:test";
import { readAiKey, resolveChatConfig, resolveEmbeddingConfig } from "./ai-config.server";

describe("resolveChatConfig", () => {
  it("explains what is missing when nothing is set", () => {
    const result = resolveChatConfig({});
    expect(result.ok).toBe(false);
    if (!result.ok) expect(/AI_PROVIDER/.test(result.reason)).toBe(true);
  });

  it("keeps old Lovable setups working", () => {
    const result = resolveChatConfig({ LOVABLE_API_KEY: "old" });
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.provider).toBe("lovable");
      expect(result.apiKey).toBe("old");
      expect(result.model).toBeUndefined();
    }
  });

  it("prefers AI_API_KEY over the old Lovable name", () => {
    expect(readAiKey({ AI_API_KEY: "new", LOVABLE_API_KEY: "old" })).toBe("new");
    expect(readAiKey({ LOVABLE_API_KEY: "old" })).toBe("old");
    expect(readAiKey({ AI_API_KEY: "   " })).toBeUndefined();
  });

  it("builds a Hugging Face config with the router address", () => {
    const result = resolveChatConfig({ AI_PROVIDER: "huggingface", AI_API_KEY: "hf", AI_MODEL: "some/model" });
    expect(result).toEqual({
      ok: true,
      provider: "huggingface",
      apiKey: "hf",
      baseURL: "https://router.huggingface.co/v1",
      model: "some/model",
    });
  });

  it("requires a key and a model for Hugging Face", () => {
    expect(resolveChatConfig({ AI_PROVIDER: "huggingface", AI_MODEL: "m" }).ok).toBe(false);
    expect(resolveChatConfig({ AI_PROVIDER: "huggingface", AI_API_KEY: "k" }).ok).toBe(false);
  });

  it("lets a local model run without a real key", () => {
    const result = resolveChatConfig({ AI_PROVIDER: "local", AI_MODEL: "qwen" });
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.provider).toBe("openai-compatible");
      expect(result.apiKey).toBe("local");
      expect(result.baseURL).toBe("http://localhost:11434/v1");
      expect(result.supportsStructuredOutputs).toBe(true);
    }
  });

  it("needs a web address for openai-compatible services and trims trailing slashes", () => {
    expect(resolveChatConfig({ AI_PROVIDER: "openai-compatible", AI_MODEL: "m" }).ok).toBe(false);
    const result = resolveChatConfig({ AI_PROVIDER: "openai-compatible", AI_BASE_URL: "http://x/v1//", AI_MODEL: "m" });
    expect(result.ok && result.baseURL).toBe("http://x/v1");
  });

  it("requires a key and model for Anthropic and has no gateway address", () => {
    expect(resolveChatConfig({ AI_PROVIDER: "anthropic", AI_MODEL: "m" }).ok).toBe(false);
    const result = resolveChatConfig({ AI_PROVIDER: "anthropic", AI_API_KEY: "k", AI_MODEL: "m" });
    expect(result.ok && result.baseURL).toBeUndefined();
  });

  it("rejects unknown providers", () => {
    const result = resolveChatConfig({ AI_PROVIDER: "banana" });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(/Unknown AI_PROVIDER/.test(result.reason)).toBe(true);
  });

  it("uses a key handed in by a feature", () => {
    const result = resolveChatConfig({ AI_PROVIDER: "huggingface", AI_MODEL: "m" }, "from-feature");
    expect(result.ok && result.apiKey).toBe("from-feature");
  });
});

describe("resolveEmbeddingConfig", () => {
  it("is off unless search is set up", () => {
    expect(resolveEmbeddingConfig({}).kind).toBe("off");
    expect(resolveEmbeddingConfig({ AI_PROVIDER: "huggingface", LOVABLE_API_KEY: "k" }).kind).toBe("off");
  });

  it("never switches Lovable on just because a key was passed in", () => {
    expect(resolveEmbeddingConfig({}, "a-key-from-a-feature").kind).toBe("off");
  });

  it("keeps Lovable search for old Lovable setups", () => {
    expect(resolveEmbeddingConfig({ LOVABLE_API_KEY: "k" }).kind).toBe("lovable");
    expect(resolveEmbeddingConfig({ AI_PROVIDER: "lovable", AI_API_KEY: "k" }).kind).toBe("lovable");
  });

  it("needs a model and a sensible size for your own search service", () => {
    expect(resolveEmbeddingConfig({ EMBED_BASE_URL: "http://x" }).kind).toBe("invalid");
    const ok = resolveEmbeddingConfig({ EMBED_BASE_URL: "http://x/", EMBED_MODEL: "m" });
    expect(ok.kind === "openai-compatible" && ok.dimensions).toBe(3072);
    expect(ok.kind === "openai-compatible" && ok.baseURL).toBe("http://x");
    for (const bad of ["abc", "0", "1.5", "99999"]) {
      expect(resolveEmbeddingConfig({ EMBED_BASE_URL: "http://x", EMBED_MODEL: "m", EMBED_DIM: bad }).kind).toBe("invalid");
    }
  });
});
