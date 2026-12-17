#!/usr/bin/env node
/**
 * Checks the AI settings in your .env file. No database or running app needed.
 *
 *   node scripts/check-ai.mjs
 *
 * It sends 2 tiny requests (a hello, and a "fill in this form" test) and, if you set
 * EMBED_BASE_URL, 1 search request. It prints [OK], [WARN] or [FAIL] with what to do next.
 */
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

// ---------- read .env (never overwrites values that are already set) ----------
const envFile = resolve(process.cwd(), ".env");
if (existsSync(envFile)) {
  for (const raw of readFileSync(envFile, "utf8").split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const eq = line.indexOf("=");
    if (eq < 1) continue;
    const key = line.slice(0, eq).trim();
    let value = line.slice(eq + 1).trim();
    if (/^(".*"|'.*')$/.test(value)) value = value.slice(1, -1);
    if (process.env[key] === undefined) process.env[key] = value;
  }
} else {
  console.log("[WARN] No .env file found in this folder. Copy .env.example to .env and fill it in.\n");
}

const env = process.env;
const clean = (v) => (v && v.trim() ? v.trim() : undefined);
const strip = (u) => u.replace(/\/+$/, "");
const ok = (m) => console.log(`[OK]   ${m}`);
const warn = (m) => console.log(`[WARN] ${m}`);
const fail = (m) => console.log(`[FAIL] ${m}`);
let failures = 0;

function hint(status, body) {
  const text = String(body ?? "").slice(0, 300);
  if (status === 401) return "The key/token was rejected (401). Re-create it and paste it again, with no spaces or quotes.";
  if (status === 402) return "Out of credits (402). Add credits, or use another provider.";
  if (status === 403) return "Access denied (403). For Hugging Face, the token needs the permission 'Make calls to Inference Providers'.";
  if (status === 404) return `Not found (404). Usually a wrong AI_MODEL name or AI_BASE_URL. ${text}`;
  if (status === 429) return "Too many requests (429). Wait a minute and try again.";
  return `HTTP ${status}. ${text}`;
}

function networkHint(error) {
  const code = error?.cause?.code ?? error?.cause?.errors?.[0]?.code ?? "";
  const detail = `${code} ${error?.cause?.message ?? ""}`;
  if (/ECONNREFUSED/.test(detail)) return "Could not connect. If you use a local model, is the program running? Check AI_BASE_URL.";
  if (/ENOTFOUND|EAI_AGAIN/.test(detail)) return "Web address not found. Check AI_BASE_URL for typos, and check your internet.";
  if (/bad port/.test(detail)) return "That port number is blocked. Check the port in AI_BASE_URL.";
  if (error?.name === "TimeoutError") return "Took longer than 90 seconds. The service may be starting up; try once more.";
  return `${error?.message ?? error}${detail.trim() ? ` (${detail.trim()})` : ""}`;
}

async function post(url, headers, body) {
  const started = Date.now();
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...headers },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(90_000),
  });
  const text = await res.text();
  let json;
  try { json = JSON.parse(text); } catch { /* not JSON */ }
  return { status: res.status, ok: res.ok, json, text, ms: Date.now() - started };
}

// ---------- work out the provider (same rules as src/lib/ai-config.server.ts) ----------
const provider = (clean(env.AI_PROVIDER) ?? (clean(env.LOVABLE_API_KEY) ? "lovable" : undefined))?.toLowerCase();
const apiKey = clean(env.AI_API_KEY) ?? clean(env.LOVABLE_API_KEY);
const model = clean(env.AI_MODEL);
const baseOverride = clean(env.AI_BASE_URL);

console.log(`Node ${process.version}`);
console.log(`Provider: ${provider ?? "(not set)"}   Model: ${model ?? "(not set)"}\n`);

async function askChat(prompt, maxTokens, responseFormat) {
  if (provider === "anthropic") {
    const base = strip(baseOverride ?? "https://api.anthropic.com");
    const r = await post(`${base}/v1/messages`, { "x-api-key": apiKey, "anthropic-version": "2023-06-01" }, {
      model, max_tokens: maxTokens, messages: [{ role: "user", content: prompt }],
    });
    return { ...r, reply: r.json?.content?.map((c) => c.text ?? "").join("") ?? "" };
  }
  const base = strip(
    provider === "huggingface" ? (baseOverride ?? "https://router.huggingface.co/v1")
      : provider === "local" || provider === "ollama" ? (baseOverride ?? "http://localhost:11434/v1")
      : baseOverride ?? "",
  );
  const headers = apiKey && provider !== "local" && provider !== "ollama" ? { Authorization: `Bearer ${apiKey}` } : {};
  const r = await post(`${base}/chat/completions`, headers, {
    model, max_tokens: maxTokens, messages: [{ role: "user", content: prompt }],
    ...(responseFormat ? { response_format: responseFormat } : {}),
  });
  const message = r.json?.choices?.[0]?.message;
  return { ...r, reply: message?.content ?? "", reasoningOnly: !message?.content && Boolean(message?.reasoning ?? message?.reasoning_content) };
}

async function chatChecks() {
  if (!provider) return fail("AI_PROVIDER is not set. Open .env and set AI_PROVIDER, AI_API_KEY and AI_MODEL."), failures++;
  if (provider === "lovable") return warn("Provider is 'lovable'. That only works with Lovable's own key and cannot be tested from here.");
  if (!["huggingface", "local", "ollama", "openai-compatible", "anthropic"].includes(provider))
    return fail(`Unknown AI_PROVIDER "${provider}". Use huggingface, local, openai-compatible or anthropic.`), failures++;
  if (!model) return fail("AI_MODEL is not set."), failures++;
  if (provider === "openai-compatible" && !baseOverride) return fail("AI_BASE_URL is not set (needed for openai-compatible)."), failures++;
  if (["huggingface", "anthropic"].includes(provider) && !apiKey) return fail("AI_API_KEY is not set."), failures++;

  // Test 1: hello
  try {
    const r = await askChat("Reply with exactly one word: pong", 512);
    if (!r.ok) return fail(`Hello test: ${hint(r.status, r.text)}`), failures++;
    if (!r.reply.trim()) {
      warn(`Hello test: connected, but the model returned no text${r.reasoningOnly ? " (it used all tokens thinking)" : ""}. Try another AI_MODEL.`);
    } else {
      ok(`Hello test: the AI answered "${r.reply.trim().slice(0, 40)}" in ${(r.ms / 1000).toFixed(1)}s`);
    }
  } catch (error) {
    return fail(`Hello test: ${networkHint(error)}`), failures++;
  }

  // Test 2: can it fill in a form? (OmniFlow depends on this for promises, decisions, drafts)
  try {
    const prompt =
      'Read the message and return ONLY a JSON object with keys "owner" (string), "promise" (string) and "due_in_days" (number). ' +
      'Message: "Sara will send the Northwind report in 3 days."';
    const responseFormat = ["local", "ollama"].includes(provider)
      ? {
          type: "json_schema",
          json_schema: {
            name: "promise_extraction_test",
            strict: true,
            schema: {
              type: "object",
              properties: {
                owner: { type: "string" },
                promise: { type: "string" },
                due_in_days: { type: "number" },
              },
              required: ["owner", "promise", "due_in_days"],
              additionalProperties: false,
            },
          },
        }
      : undefined;
    const r = await askChat(prompt, 1500, responseFormat);
    if (!r.ok) return fail(`Form test: ${hint(r.status, r.text)}`), failures++;
    const cleaned = r.reply.replace(/```(?:json)?/gi, "");
    const first = cleaned.indexOf("{");
    const last = cleaned.lastIndexOf("}");
    let parsed;
    try { parsed = JSON.parse(cleaned.slice(first, last + 1)); } catch { /* handled below */ }
    if (!parsed) return warn(`Form test: the answer was not valid JSON, which OmniFlow needs. First 120 chars: ${r.reply.slice(0, 120).replace(/\s+/g, " ")}`);
    const good = typeof parsed.owner === "string" && typeof parsed.promise === "string" && typeof parsed.due_in_days === "number";
    const right = good && /sara/i.test(parsed.owner) && parsed.due_in_days === 3;
    if (right) ok(`Form test: perfect (owner "${parsed.owner}", due in ${parsed.due_in_days} days) in ${(r.ms / 1000).toFixed(1)}s`);
    else if (good) warn(`Form test: valid form but a wrong value (${JSON.stringify(parsed)}). It will sometimes mis-read text.`);
    else warn(`Form test: JSON had the wrong fields/types: ${JSON.stringify(parsed)}`);
  } catch (error) {
    fail(`Form test: ${networkHint(error)}`);
    failures++;
  }
}

async function embedChecks() {
  const base = clean(env.EMBED_BASE_URL);
  if (!base) return console.log("[INFO] Search (EMBED_BASE_URL) is not set, so memory search stays switched off. That is fine for now.");
  const embedModel = clean(env.EMBED_MODEL);
  if (!embedModel) return fail("EMBED_MODEL is not set (EMBED_BASE_URL is set)."), failures++;
  const expected = Number(clean(env.EMBED_DIM) ?? 3072);
  try {
    const headers = clean(env.EMBED_API_KEY) ? { Authorization: `Bearer ${clean(env.EMBED_API_KEY)}` } : {};
    const r = await post(`${strip(base)}/embeddings`, headers, { model: embedModel, input: ["hello world"] });
    if (!r.ok) return fail(`Search test: ${hint(r.status, r.text)}`), failures++;
    const size = r.json?.data?.[0]?.embedding?.length;
    if (!size) return fail("Search test: the answer had no vector in data[0].embedding."), failures++;
    if (size !== expected) return fail(`Search test: the model gives vectors of size ${size}, but EMBED_DIM is ${expected}. Set EMBED_DIM=${size} AND make the database column the same size.`), failures++;
    ok(`Search test: vectors of size ${size} in ${(r.ms / 1000).toFixed(1)}s`);
  } catch (error) {
    fail(`Search test: ${networkHint(error)}`);
    failures++;
  }
}

await chatChecks();
await embedChecks();
console.log(failures ? `\n${failures} problem(s) found. Fix the [FAIL] lines above, then run this again.` : "\nNo blocking problems found. ([WARN] lines are worth reading.)");
process.exitCode = failures ? 1 : 0;
