# DeepSeek Free API

> A Python proxy for DeepSeek with Cloudflare bypass and OpenAI-compatible interface — no paid API key required.

![Python](https://img.shields.io/badge/Python-3.x-blue?style=flat-square)
![OpenAI Compatible](https://img.shields.io/badge/OpenAI-Compatible-green?style=flat-square)
![Cloudflare Bypass](https://img.shields.io/badge/Cloudflare-Bypass-purple?style=flat-square)
![Free API](https://img.shields.io/badge/API-Free-orange?style=flat-square)

---

## Features

- Full DeepSeek API implementation
- Cloudflare protection bypass
- Proof of Work (PoW) challenge solving
- OpenAI-compatible proxy server
- Interactive CLI chat client
- Cookie management system
- Streaming and non-streaming responses
- Threaded conversation support

---

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/izaart95-jpg/DeepRouter.git
cd DeepRouter
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
# or, to ensure latest versions:
pip install --upgrade -r requirements.txt
```

### 3. Obtain your DeepSeek token

1. Navigate to [chat.deepseek.com](https://chat.deepseek.com) and sign in
2. Open browser DevTools (F12) and go to the Console tab
3. Run the following snippet:

```js
JSON.parse(localStorage.getItem("userToken")).value
```

### 4. Configure environment

```bash
cp .env.example .env
```

Edit `.env` with your token, or export it directly:

```bash
# Linux / macOS
export DEEPSEEK_TOKEN=your_token_here

# Windows (PowerShell)
$env:DEEPSEEK_TOKEN="your_token_here"
```

---

## Running

### OpenAI-compatible proxy server

```bash
python proxy.py
```

---

## API Reference

The proxy runs at `http://localhost:3000`. All endpoints require the bearer token configured via `PROXY_API_KEY` (default is `Waguri-san`).

### `POST /v1/chat/completions` — Chat completions (OpenAI format)

Supports `deepseek-chat` and `deepseek-reasoner` models, with optional thinking, web search, and persistent session threading.

**Request Body Parameters:**
- `model` (string): `deepseek-chat` or `deepseek-reasoner`.
- `messages` (array): The array of message objects.
- `thinking` (boolean): Whether to enable DeepThink (for reasoning).
- `search` (boolean): Whether to enable web search.
- `stream` (boolean): Toggle response streaming.
- `session_id` (string, optional): A unique identifier (e.g. user ID or UUID). If passed, the proxy will persist the conversation history in the PostgreSQL database and preserve the context thread across requests.

**Example Request with `session_id`:**

```bash
curl -X POST http://localhost:3000/v1/chat/completions \
  -H "Authorization: Bearer Waguri-san" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "deepseek-chat",
    "session_id": "user-session-123",
    "messages": [{"role": "user", "content": "My name is John"}],
    "thinking": false,
    "search": false,
    "stream": false
  }'
```

**Follow-up Request (continues conversation context):**

```bash
curl -X POST http://localhost:3000/v1/chat/completions \
  -H "Authorization: Bearer Waguri-san" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "deepseek-chat",
    "session_id": "user-session-123",
    "messages": [{"role": "user", "content": "What is my name?"}],
    "thinking": false,
    "search": false,
    "stream": false
  }'
```

---

## Acknowledgements

- [github.com/xtekky/deepseek4free](https://github.com/xtekky/deepseek4free)
