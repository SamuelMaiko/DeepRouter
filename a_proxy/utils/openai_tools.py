import json
import re
import uuid
from typing import Any


_TOOL_CALLS_RE = re.compile(r'<tool_calls>\s*(.*?)\s*</tool_calls>', re.DOTALL | re.IGNORECASE)
_JSON_FENCE_RE = re.compile(r'```(?:json)?\s*(.*?)\s*```', re.DOTALL | re.IGNORECASE)


def _extract_text(content: Any) -> str:
    if isinstance(content, list):
        return '\n'.join(
            p.get('text', '') for p in content if isinstance(p, dict) and p.get('type') == 'text'
        )
    return str(content) if content is not None else ''


def _declared_tool_names(tools: list[dict[str, Any]] | None) -> set[str]:
    names: set[str] = set()
    for t in tools or []:
        fn = t.get('function') if isinstance(t, dict) else None
        if isinstance(fn, dict) and fn.get('name'):
            names.add(str(fn['name']))
    return names


def _format_tools_block(tools: list[dict[str, Any]], tool_choice: Any) -> str:
    lines = [
        'AVAILABLE TOOLS (OpenAI function calling):',
        'You have access to the following tools. Whenever you need data, calculations, or actions, call one or more tools instead of guessing.',
        '',
    ]
    for t in tools:
        fn = t.get('function') or {}
        name = fn.get('name', '')
        desc = (fn.get('description') or '').strip()
        params = json.dumps(fn.get('parameters') or {'type': 'object', 'properties': {}}, separators=(',', ':'))
        lines.append(f'- {name}: {desc}')
        lines.append(f'  parameters: {params}')

    lines.extend([
        '',
        'TOOL CALLING FORMAT (STRICT):',
        '1. To call one or more tools, output ONLY a <tool_calls>...</tool_calls> XML block containing a valid JSON array of {"name": "<tool_name>", "arguments": {<args>}} objects, always closing with }]</tool_calls>.',
        '   Example: <tool_calls>[{"name": "query_data", "arguments": {"entity": "accounts"}}]</tool_calls>',
        '2. Do NOT wrap <tool_calls> in markdown or add prose before/after it when calling tools.',
        '3. If no tool is needed, reply directly to the user in plain text without <tool_calls>.',
    ])

    if tool_choice == 'required':
        lines.append('4. REQUIRED: You MUST call at least one tool in this turn.')
    elif isinstance(tool_choice, dict):
        fn_name = (tool_choice.get('function') or {}).get('name')
        if fn_name:
            lines.append(f'4. REQUIRED: You MUST call the tool "{fn_name}" in this turn.')

    return '\n'.join(lines)


def build_prompt(
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: Any = None,
    stateful: bool = False,
) -> str:
    """Convert OpenAI messages + tools into a prompt string for DeepSeek web chat."""
    if not messages:
        return ' '

    if stateful and not tools:
        return _extract_text(messages[-1].get('content', '')) or ' '

    parts: list[str] = []
    if tools and tool_choice != 'none':
        parts.append(_format_tools_block(tools, tool_choice))

    parts.append('CONVERSATION:')
    for msg in messages:
        role = (msg.get('role') or 'user').lower()
        text = _extract_text(msg.get('content'))

        if role in ('system', 'developer'):
            if text:
                parts.append(f'[SYSTEM]\n{text}')
        elif role == 'user':
            if text:
                parts.append(f'[USER]\n{text}')
        elif role == 'assistant':
            tool_calls = msg.get('tool_calls') or []
            if tool_calls:
                simplified = []
                for tc in tool_calls:
                    fn = tc.get('function') or {}
                    raw_args = fn.get('arguments', '{}')
                    try:
                        parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                    except Exception:
                        parsed_args = raw_args
                    simplified.append({
                        'id': tc.get('id', ''),
                        'name': fn.get('name', ''),
                        'arguments': parsed_args,
                    })
                parts.append(f'[ASSISTANT]\n<tool_calls>{json.dumps(simplified)}</tool_calls>')
            elif text:
                parts.append(f'[ASSISTANT]\n{text}')
        elif role == 'tool':
            call_id = msg.get('tool_call_id', '')
            name = msg.get('name', '')
            header = f'[TOOL_RESULT name={name} id={call_id}]'.strip()
            parts.append(f'{header}\n{text}')

    parts.append('Respond as [ASSISTANT] to the latest message above.')
    return '\n\n'.join(parts)


def _repair_json_brackets(raw_json: str) -> str:
    """Close missing trailing brackets/braces for common LLM JSON typos (e.g. [{...}} -> [{...}])."""
    s = raw_json.strip()
    stack: list[str] = []
    in_str = False
    escape = False
    for ch in s:
        if escape:
            escape = False
            continue
        if ch == '\\' and in_str:
            escape = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch == '{':
            stack.append('}')
        elif ch == '[':
            stack.append(']')
        elif ch in ('}', ']'):
            if stack and stack[-1] == ch:
                stack.pop()
            elif stack and ch == '}' and stack[-1] == ']':
                # Common DeepSeek typo: closed array with '}' instead of ']' (e.g. ...}})
                s = s[:-1] if s.endswith('}') else s
                break
    # Recompute exact unclosed stack cleanly
    stack2: list[str] = []
    in_str = False
    escape = False
    for ch in s:
        if escape:
            escape = False
            continue
        if ch == '\\' and in_str:
            escape = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch == '{':
            stack2.append('}')
        elif ch == '[':
            stack2.append(']')
        elif ch in ('}', ']') and stack2 and stack2[-1] == ch:
            stack2.pop()
    if stack2:
        s = s + ''.join(reversed(stack2))
    return s


def _coerce_tool_calls(raw_json: str, valid_names: set[str]) -> list[dict[str, Any]] | None:
    try:
        data = json.loads(raw_json)
    except Exception:
        try:
            data = json.loads(_repair_json_brackets(raw_json))
        except Exception:
            return None

    if isinstance(data, dict):
        if 'tool_calls' in data and isinstance(data['tool_calls'], list):
            items = data['tool_calls']
        elif 'name' in data:
            items = [data]
        else:
            return None
    elif isinstance(data, list):
        items = data
    else:
        return None

    out: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = item.get('name') or (item.get('function') or {}).get('name')
        if not name or str(name) not in valid_names:
            continue
        args = item.get('arguments')
        if args is None:
            args = (item.get('function') or {}).get('arguments', {})
        if not isinstance(args, str):
            args_str = json.dumps(args or {})
        else:
            args_str = args
        out.append({
            'id': f'call_{uuid.uuid4().hex[:24]}',
            'type': 'function',
            'function': {
                'name': str(name),
                'arguments': args_str,
            },
        })
    return out or None


_DSML_INVOKE_RE = re.compile(
    r'<[｜|]+DSML[｜|]+\s*invoke\s+name="([^"]+)"[^>]*>([\s\S]*?)</[｜|]+DSML[｜|]+\s*invoke>',
    re.IGNORECASE,
)
_DSML_PARAM_RE = re.compile(
    r'<[｜|]+DSML[｜|]+\s*parameter\s+name="([^"]+)"(?:\s+string="(true|false)")?[^>]*>([\s\S]*?)</[｜|]+DSML[｜|]+\s*parameter>',
    re.IGNORECASE,
)


def _parse_dsml_tool_calls(answer: str, valid_names: set[str]) -> list[dict[str, Any]] | None:
    """Parse DeepSeek's native <｜DSML｜ calls> fallback format into OpenAI tool_calls."""
    if 'DSML' not in answer:
        return None
    out: list[dict[str, Any]] = []
    for inv_match in _DSML_INVOKE_RE.finditer(answer):
        name = inv_match.group(1).strip()
        if name not in valid_names:
            continue
        body = inv_match.group(2)
        args: dict[str, Any] = {}
        for p_match in _DSML_PARAM_RE.finditer(body):
            p_name = p_match.group(1).strip()
            is_str = (p_match.group(2) or '').lower() == 'true'
            raw_val = p_match.group(3).strip()
            if is_str:
                args[p_name] = raw_val
            else:
                try:
                    args[p_name] = json.loads(raw_val)
                except Exception:
                    args[p_name] = raw_val
        out.append({
            'id': f'call_{uuid.uuid4().hex[:24]}',
            'type': 'function',
            'function': {
                'name': name,
                'arguments': json.dumps(args),
            },
        })
    return out or None


def parse_tool_calls(
    answer: str, tools: list[dict[str, Any]] | None
) -> tuple[str | None, list[dict[str, Any]] | None, str]:
    """Extract OpenAI-format tool_calls from DeepSeek's text response if tools were provided."""
    valid_names = _declared_tool_names(tools)
    if not valid_names or not answer:
        return answer, None, 'stop'

    m = _TOOL_CALLS_RE.search(answer)
    if m:
        calls = _coerce_tool_calls(m.group(1), valid_names)
        if calls:
            return None, calls, 'tool_calls'

    dsml_calls = _parse_dsml_tool_calls(answer, valid_names)
    if dsml_calls:
        return None, dsml_calls, 'tool_calls'

    stripped = answer.strip()
    if stripped.startswith('```'):
        fm = _JSON_FENCE_RE.search(stripped)
        if fm:
            calls = _coerce_tool_calls(fm.group(1), valid_names)
            if calls:
                return None, calls, 'tool_calls'
    elif stripped.startswith(('[', '{')):
        calls = _coerce_tool_calls(stripped, valid_names)
        if calls:
            return None, calls, 'tool_calls'

    return answer, None, 'stop'
