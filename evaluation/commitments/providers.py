import json
import os
import time
import urllib.request


def post_json(url, payload, headers=None, timeout=90):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", **(headers or {})}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.status, json.loads(response.read().decode())


def qwen(prompt, text):
    base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "qwen3:4b-instruct")
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt + "\n\nMESSAGE:\n" + text}],
        "stream": False,
        "format": "json",
        "options": {"temperature": 0},
    }
    status, body = post_json(base + "/api/chat", payload)
    content = body.get("message", {}).get("content", "")
    usage = body.get("prompt_eval_count"), body.get("eval_count")
    return content, {"model": model, "provider": "qwen", "prompt_tokens": usage[0], "completion_tokens": usage[1]}


def claude(prompt, text):
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        return None, {"skipped": "ANTHROPIC_API_KEY is not configured"}
    model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")
    payload = {"model": model, "max_tokens": 1600, "temperature": 0, "messages": [{"role": "user", "content": prompt + "\n\nMESSAGE:\n" + text}]}
    status, body = post_json("https://api.anthropic.com/v1/messages", payload, {"x-api-key": key, "anthropic-version": "2023-06-01"})
    content = "".join(part.get("text", "") for part in body.get("content", []) if part.get("type") == "text")
    usage = body.get("usage", {})
    return content, {"model": model, "provider": "claude", "prompt_tokens": usage.get("input_tokens"), "completion_tokens": usage.get("output_tokens")}


def gemini(prompt, text):
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return None, {"skipped": "GEMINI_API_KEY is not configured"}
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    bearer = key.startswith(("ya29.", "1//"))
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    if not bearer:
        url += f"?key={key}"
    payload = {"contents": [{"role": "user", "parts": [{"text": prompt + "\n\nMESSAGE:\n" + text}]}], "generationConfig": {"temperature": 0}}
    headers = {"Authorization": f"Bearer {key}"} if bearer else {}
    delay = float(os.getenv("EVALUATION_REQUEST_DELAY_SECONDS", "0") or "0")
    if delay > 0:
        time.sleep(delay)
    status, body = post_json(url, payload, headers)
    content = "".join(part.get("text", "") for part in body.get("candidates", [{}])[0].get("content", {}).get("parts", []) )
    usage = body.get("usageMetadata", {})
    return content, {"model": model, "provider": "gemini", "prompt_tokens": usage.get("promptTokenCount"), "completion_tokens": usage.get("candidatesTokenCount")}


def compatible(prompt, text):
    base = os.getenv("OPENAI_COMPATIBLE_BASE_URL")
    model = os.getenv("OPENAI_COMPATIBLE_MODEL")
    if not base or not model:
        return None, {"skipped": "OPENAI_COMPATIBLE_BASE_URL or OPENAI_COMPATIBLE_MODEL is not configured"}
    key = os.getenv("OPENAI_COMPATIBLE_API_KEY")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    payload = {"model": model, "temperature": 0, "messages": [{"role": "user", "content": prompt + "\n\nMESSAGE:\n" + text}], "response_format": {"type": "json_object"}}
    status, body = post_json(base.rstrip("/") + "/chat/completions", payload, headers)
    content = body.get("choices", [{}])[0].get("message", {}).get("content", "")
    usage = body.get("usage", {})
    return content, {"model": model, "provider": "openai-compatible", "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens")}
