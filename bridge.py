"""Bridge: Anthropic /v1/messages <-> OpenAI /chat/completions"""
import os
import json
import time
import asyncio
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse, JSONResponse
import litellm

app = FastAPI()

API_KEY = os.environ["OPENCODE_GO_API_KEY"]

MODELS = {
    "minimax-m3":   ("minimax/minimax-m3",       "https://opencode.ai/zen/go"),
    "minimax-m2.7": ("minimax/minimax-m2.7",     "https://opencode.ai/zen/go"),
    "minimax-m2.5": ("minimax/minimax-m2.5",     "https://opencode.ai/zen/go"),
    "deepseek-v4-pro":      ("deepseek/deepseek-v4-pro",      "https://opencode.ai/zen/go/v1"),
    "deepseek-pro":         ("deepseek/deepseek-v4-pro",      "https://opencode.ai/zen/go/v1"),
    "deepseek-v4-flash":    ("deepseek/deepseek-v4-flash",    "https://opencode.ai/zen/go/v1"),
    "deepseek-flash":       ("deepseek/deepseek-v4-flash",    "https://opencode.ai/zen/go/v1"),
    "deepseek-v4-flash-free":("deepseek/deepseek-v4-flash-free","https://opencode.ai/zen/go/v1"),
    "glm-5.2":      ("zai/glm-5.2",              "https://opencode.ai/zen/go/v1"),
    "glm-5.1":      ("zai/glm-5.1",              "https://opencode.ai/zen/go/v1"),
    "glm-5":        ("zai/glm-5",                "https://opencode.ai/zen/go/v1"),
    "kimi-k3":      ("moonshot/kimi-k3",         "https://opencode.ai/zen/go/v1"),
    "kimi-k2.7-code":("moonshot/kimi-k2.7-code", "https://opencode.ai/zen/go/v1"),
    "kimi-k2.6":    ("moonshot/kimi-k2.6",       "https://opencode.ai/zen/go/v1"),
    "kimi-k2.5":    ("moonshot/kimi-k2.5",       "https://opencode.ai/zen/go/v1"),
    "grok-4.5":     ("openai/grok-4.5",          "https://opencode.ai/zen/go/v1"),
    "grok-build-0.1":("openai/grok-build-0.1",   "https://opencode.ai/zen/go/v1"),
    "big-pickle":   ("openai/big-pickle",        "https://opencode.ai/zen/go/v1"),
    "mimo-v2.5-free":("openai/mimo-v2.5-free",   "https://opencode.ai/zen/go/v1"),
    "laguna-s-2.1-free":("openai/laguna-s-2.1-free","https://opencode.ai/zen/go/v1"),
    "ling-3.0-flash-free":("openai/ling-3.0-flash-free","https://opencode.ai/zen/go/v1"),
    "north-mini-code-free":("openai/north-mini-code-free","https://opencode.ai/zen/go/v1"),
    "nemotron-3-ultra-free":("openai/nemotron-3-ultra-free","https://opencode.ai/zen/go/v1"),
}


def anthropic_to_openai_messages(body):
    messages = []
    system = body.get("system", "")
    if isinstance(system, list):
        parts = []
        for block in system:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        system = "\n".join(parts)
    if system:
        messages.append({"role": "system", "content": system})

    tools = body.get("tools")
    tool_choice = body.get("tool_choice")
    thinking = body.get("thinking")

    for msg in body.get("messages", []):
        role = msg.get("role", "user")
        content = msg.get("content", "")

        if isinstance(content, list):
            text_parts = []
            tool_calls = []
            tool_results = []
            for block in content:
                t = block.get("type", "")
                if t == "text":
                    text_parts.append(block.get("text", ""))
                elif t == "tool_use":
                    ti = {"id": block.get("id", ""), "type": "function",
                          "function": {"name": block.get("name", ""),
                                       "arguments": json.dumps(block.get("input", {}))}}
                    tool_calls.append(ti)
                elif t == "tool_result":
                    tool_results.append(block)
                elif t == "thinking":
                    text_parts.append(f"[thinking] {block.get('thinking', '')}")
                elif t == "image":
                    text_parts.append("[image]")

            if role == "assistant" and tool_calls:
                messages.append({"role": role, "content": "\n".join(text_parts) if text_parts else None,
                                 "tool_calls": tool_calls})
            elif role == "user" and tool_results:
                content_parts = text_parts + [json.dumps({"tool_use_id": tr.get("tool_use_id", ""),
                                    "content": tr.get("content", "")}) for tr in tool_results]
                messages.append({"role": "tool" if tool_results else role,
                                 "content": "\n".join(content_parts) if content_parts else "",
                                 "tool_call_id": tool_results[0].get("tool_use_id", "") if tool_results else None})
            else:
                messages.append({"role": role, "content": "\n".join(text_parts) if text_parts else ""})
        else:
            messages.append({"role": role, "content": content})

    return messages, tools, tool_choice, thinking


def anthropic_to_openai_tools(tools):
    if not tools:
        return None
    openai_tools = []
    for tool in tools:
        openai_tools.append({
            "type": "function",
            "function": {
                "name": tool.get("name", ""),
                "description": tool.get("description", ""),
                "parameters": tool.get("input_schema", {"type": "object", "properties": {}}),
            }
        })
    return openai_tools


def openai_to_anthropic_response(response, model_name, req_id=None):
    choice = response.choices[0]
    msg = choice.message
    content = msg.content or ""

    anthropic_content = []
    if content:
        anthropic_content.append({"type": "text", "text": content})

    if msg.tool_calls:
        for tc in msg.tool_calls:
            args = {}
            try:
                args = json.loads(tc.function.arguments) if tc.function.arguments else {}
            except json.JSONDecodeError:
                args = {}
            anthropic_content.append({
                "type": "tool_use",
                "id": tc.id,
                "name": tc.function.name,
                "input": args,
            })

    stop_reason = "end_turn"
    fr = choice.finish_reason
    if fr == "length" or fr == "max_tokens":
        stop_reason = "max_tokens"
    elif fr == "tool_calls":
        stop_reason = "tool_use"
    elif fr == "stop":
        stop_reason = "end_turn"

    return {
        "id": req_id or f"msg_{int(time.time()*1000)}",
        "type": "message",
        "role": "assistant",
        "content": anthropic_content,
        "model": model_name,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {
            "input_tokens": response.usage.prompt_tokens if response.usage else 0,
            "output_tokens": response.usage.completion_tokens if response.usage else 0,
            "cache_creation_input_tokens": getattr(response.usage, "cache_creation_input_tokens", 0) if response.usage else 0,
            "cache_read_input_tokens": getattr(response.usage, "cache_read_input_tokens", 0) if response.usage else 0,
        },
    }


@app.post("/v1/messages")
async def messages_endpoint(request: Request):
    body = await request.json()
    model_name = body.get("model", "glm-5")
    stream = body.get("stream", False)

    if model_name in MODELS:
        litellm_model, api_base = MODELS[model_name]
    else:
        litellm_model = model_name
        api_base = None

    messages, tools, tool_choice, thinking = anthropic_to_openai_messages(body)

    kwargs = {
        "model": litellm_model,
        "messages": messages,
        "max_tokens": body.get("max_tokens", 4096),
        "temperature": body.get("temperature", 0.0),
        "api_key": API_KEY,
        "drop_params": True,
    }
    if api_base:
        kwargs["api_base"] = api_base
    if tools:
        kwargs["tools"] = anthropic_to_openai_tools(tools)
    if tool_choice:
        tc = tool_choice
        if isinstance(tc, dict):
            tc_type = tc.get("type", "auto")
            if tc_type == "auto":
                kwargs["tool_choice"] = "auto"
            elif tc_type == "any":
                kwargs["tool_choice"] = "required"
            elif tc_type == "tool" and tc.get("name"):
                kwargs["tool_choice"] = {"type": "function", "function": {"name": tc["name"]}}
            else:
                kwargs["tool_choice"] = "auto"
        else:
            kwargs["tool_choice"] = tc
    top_p = body.get("top_p")
    if top_p is not None:
        kwargs["top_p"] = top_p
    top_k = body.get("top_k")
    if top_k is not None:
        kwargs["top_k"] = top_k

    if stream:
        async def stream_gen():
            req_id = f"msg_{int(time.time()*1000)}"
            try:
                response = litellm.completion(stream=True, **kwargs)
                started = False
                finished = False
                active_blocks = {}  # index -> "text" | "tool_use"
                tool_names = {}     # index -> name
                tool_ids = {}       # index -> id
                seen_text_blocks = set()

                for chunk in response:
                    delta = chunk.choices[0].delta if chunk.choices else None
                    if delta is None:
                        continue

                    if not started:
                        yield f"event: message_start\ndata: {json.dumps({'type': 'message_start', 'message': {'id': req_id, 'type': 'message', 'role': 'assistant', 'content': [], 'model': model_name, 'stop_reason': None, 'stop_sequence': None, 'usage': {'input_tokens': getattr(chunk, 'usage', None) and chunk.usage.prompt_tokens or 0, 'output_tokens': 0}}})}\n\n"
                        started = True

                    if delta.content:
                        idx = 0
                        if idx not in seen_text_blocks:
                            seen_text_blocks.add(idx)
                            active_blocks[idx] = "text"
                            yield f"event: content_block_start\ndata: {json.dumps({'type': 'content_block_start', 'index': idx, 'content_block': {'type': 'text', 'text': ''}})}\n\n"
                        yield f"event: content_block_delta\ndata: {json.dumps({'type': 'content_block_delta', 'index': idx, 'delta': {'type': 'text_delta', 'text': delta.content}})}\n\n"

                    if delta.tool_calls:
                        for tc in delta.tool_calls:
                            tc_idx = tc.index + (1 if 0 in seen_text_blocks else 0)
                            tid = tc.id or ""
                            tname = tc.function.name if tc.function and tc.function.name else ""

                            if tc_idx not in active_blocks:
                                active_blocks[tc_idx] = "tool_use"
                                tool_ids[tc_idx] = tid
                                tool_names[tc_idx] = tname
                                yield f"event: content_block_start\ndata: {json.dumps({'type': 'content_block_start', 'index': tc_idx, 'content_block': {'type': 'tool_use', 'id': tid, 'name': tname, 'input': {}}})}\n\n"

                            if tc.function and tc.function.arguments:
                                yield f"event: content_block_delta\ndata: {json.dumps({'type': 'content_block_delta', 'index': tc_idx, 'delta': {'type': 'input_json_delta', 'partial_json': tc.function.arguments}})}\n\n"

                    if chunk.choices[0].finish_reason and not finished:
                        finished = True
                        fr = chunk.choices[0].finish_reason
                        stop_reason = "end_turn"
                        if fr in ("length", "max_tokens"):
                            stop_reason = "max_tokens"
                        elif fr == "tool_calls":
                            stop_reason = "tool_use"

                        for idx in sorted(active_blocks.keys()):
                            yield f"event: content_block_stop\ndata: {json.dumps({'type': 'content_block_stop', 'index': idx})}\n\n"
                        active_blocks.clear()

                        yield f"event: message_delta\ndata: {json.dumps({'type': 'message_delta', 'delta': {'stop_reason': stop_reason, 'stop_sequence': None}, 'usage': {'output_tokens': 0}})}\n\n"
                        yield f"event: message_stop\ndata: {json.dumps({'type': 'message_stop'})}\n\n"

                if started and active_blocks:
                    for idx in sorted(active_blocks.keys()):
                        yield f"event: content_block_stop\ndata: {json.dumps({'type': 'content_block_stop', 'index': idx})}\n\n"
                    yield f"event: message_delta\ndata: {json.dumps({'type': 'message_delta', 'delta': {'stop_reason': 'end_turn', 'stop_sequence': None}, 'usage': {'output_tokens': 0}})}\n\n"
                    yield f"event: message_stop\ndata: {json.dumps({'type': 'message_stop'})}\n\n"

            except Exception as e:
                err = {"type": "error", "error": {"type": "api_error", "message": str(e)}}
                yield f"event: error\ndata: {json.dumps(err)}\n\n"

        return StreamingResponse(stream_gen(), media_type="text/event-stream",
                                 headers={"x-robots-tag": "noindex"})
    else:
        response = litellm.completion(**kwargs)
        result = openai_to_anthropic_response(response, model_name, f"msg_{int(time.time()*1000)}")
        return JSONResponse(result)


@app.get("/api/hello")
async def hello():
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=38765)
