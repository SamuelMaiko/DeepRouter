import json
import logging
import threading
from django.db.models import F
from django.http import StreamingHttpResponse, JsonResponse
from rest_framework.views import APIView
from rest_framework import status
from a_proxy.models import APIKey, DeepSeekToken, ConversationSession
from a_proxy.utils.api import DeepSeekAPI
from a_proxy.utils.openai_tools import build_prompt, parse_tool_calls

log = logging.getLogger("ds-proxy")

class ChatCompletionsView(APIView):
    """
    OpenAI-compatible streaming and blocking completion view.
    Authorized via Bearer ds-sk-live-... custom API Key.
    """
    authentication_classes = []  # Bypass default SimpleJWT / Session authentication
    permission_classes = []      # Handle custom API key validation manually

    def post(self, request):
        # 1. Validate custom API key
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return JsonResponse({"error": {"message": "Bearer API Key required", "type": "authentication_error"}}, status=status.HTTP_401_UNAUTHORIZED)
        
        raw_key = auth_header.split(" ")[1]
        key_hash = APIKey.hash_key(raw_key)

        try:
            api_key_obj = APIKey.objects.get(key_hash=key_hash, is_active=True)
        except APIKey.DoesNotExist:
            return JsonResponse({"error": {"message": "Invalid or inactive API Key", "type": "authentication_error"}}, status=status.HTTP_401_UNAUTHORIZED)

        user = api_key_obj.user

        # 2. Parse request payload
        body = request.data
        messages = body.get("messages", [])
        model = body.get("model", "deepseek-chat")
        stream = bool(body.get("stream", False))
        thinking = (
            body.get("thinking", False) or
            body.get("deepThink", False) or
            model == "deepseek-reasoner"
        )
        search = body.get("search", False)
        session_id = body.get("session_id")
        tools = body.get("tools") or []
        tool_choice = body.get("tool_choice")

        prompt = build_prompt(
            messages,
            tools=tools,
            tool_choice=tool_choice,
            stateful=bool(session_id and not tools),
        )

        # 3. Retrieve or assign conversation session
        chat_session = None
        ds_token_obj = None

        if session_id:
            try:
                chat_session = ConversationSession.objects.get(user=user, session_id=session_id)
                ds_token_obj = chat_session.ds_token
            except ConversationSession.DoesNotExist:
                pass

        # If no session or no assigned token, we must assign a DeepSeek token from the pool
        if not ds_token_obj:
            # Get an active token, prioritizing never-used (NULL) tokens, then least-recently-used
            ds_token_obj = (
                DeepSeekToken.objects.filter(is_active=True)
                .order_by(F('last_used_at').asc(nulls_first=True), 'id')
                .first()
            )
            if not ds_token_obj:
                return JsonResponse({"error": {"message": "No active DeepSeek account tokens available in pool", "type": "server_error"}}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        # Update last_used_at timestamp on token
        from django.utils import timezone
        ds_token_obj.last_used_at = timezone.now()
        ds_token_obj.save()

        # Initialize API client with the selected token
        try:
            api = DeepSeekAPI(ds_token_obj.token_value)
        except Exception as e:
            return JsonResponse({"error": {"message": f"Failed to initialize DeepSeek client: {str(e)}", "type": "server_error"}}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # Create DeepSeek session if not exists
        if not chat_session:
            try:
                ds_chat_session_id = api.create_chat_session()
                if session_id:
                    chat_session = ConversationSession.objects.create(
                        user=user,
                        session_id=session_id,
                        ds_chat_session_id=ds_chat_session_id,
                        ds_token=ds_token_obj
                    )
            except Exception as e:
                return JsonResponse({"error": {"message": f"Failed to create DeepSeek chat session: {str(e)}", "type": "upstream_error"}}, status=status.HTTP_502_BAD_GATEWAY)
        else:
            ds_chat_session_id = chat_session.ds_chat_session_id

        # 4. Invoke API completions
        parent_id = chat_session.parent_message_id if chat_session else None

        if stream:
            return self._stream_response(api, chat_session, ds_chat_session_id, parent_id, prompt, model, thinking, search, user, api_key_obj, tools=tools)
        else:
            return self._block_response(api, chat_session, ds_chat_session_id, parent_id, prompt, model, thinking, search, user, api_key_obj, tools=tools)

    def _stream_response(self, api, chat_session, ds_chat_session_id, parent_id, prompt, model, thinking, search, user, api_key_obj, *, tools=None):
        import uuid
        import time
        from a_proxy.models import APIRequestLog
        
        rid = "chatcmpl-" + uuid.uuid4().hex
        created = int(time.time())
        start_time = time.time()

        def event_generator():
            # Role payload
            yield f"data: {json.dumps({'id': rid, 'object': 'chat.completion.chunk', 'created': created, 'model': model, 'choices': [{'index': 0, 'delta': {'role': 'assistant', 'content': ''}, 'finish_reason': None}]})}\n\n"

            params = {
                "chat_session_id": ds_chat_session_id,
                "prompt": prompt,
                "thinking_enabled": thinking,
                "search_enabled": search,
            }
            if parent_id is not None:
                params["parent_message_id"] = parent_id

            accumulated_chunks = []
            try:
                for chunk in api.chat_completion(**params):
                    ctype = chunk.get("type", "")

                    if ctype == "ready":
                        mid = chunk.get("response_message_id")
                        if mid and chat_session:
                            chat_session.parent_message_id = mid
                            chat_session.save()

                    if ctype != "content":
                        continue

                    text = chunk.get("content", "")
                    if not text:
                        continue

                    accumulated_chunks.append(text)
                    if not tools:
                        chunk_data = {
                            "id": rid,
                            "object": "chat.completion.chunk",
                            "created": created,
                            "model": model,
                            "choices": [{
                                "index": 0,
                                "delta": {"content": text},
                                "finish_reason": None
                            }]
                        }
                        yield f"data: {json.dumps(chunk_data)}\n\n"

            except Exception as e:
                latency = int((time.time() - start_time) * 1000)
                pt = int(len(prompt.split()) * 1.3)
                ct = int(len("".join(accumulated_chunks).split()) * 1.3)
                APIRequestLog.objects.create(
                    user=user,
                    api_key=api_key_obj,
                    endpoint="/v1/chat/completions",
                    status_code=502,
                    latency=latency,
                    model=model,
                    prompt_tokens=pt,
                    completion_tokens=ct,
                    total_tokens=pt + ct
                )
                yield f"data: {json.dumps({'error': {'message': str(e), 'type': 'upstream_error'}})}\n\n"
                return

            # Stop / tool_calls payload
            finish_reason = "stop"
            if tools:
                full_answer = "".join(accumulated_chunks)
                text_out, parsed_calls, finish_reason = parse_tool_calls(full_answer, tools)
                if parsed_calls:
                    delta_calls = [
                        {
                            "index": idx,
                            "id": tc["id"],
                            "type": "function",
                            "function": tc["function"],
                        }
                        for idx, tc in enumerate(parsed_calls)
                    ]
                    yield f"data: {json.dumps({'id': rid, 'object': 'chat.completion.chunk', 'created': created, 'model': model, 'choices': [{'index': 0, 'delta': {'tool_calls': delta_calls}, 'finish_reason': None}]})}\n\n"
                elif text_out:
                    yield f"data: {json.dumps({'id': rid, 'object': 'chat.completion.chunk', 'created': created, 'model': model, 'choices': [{'index': 0, 'delta': {'content': text_out}, 'finish_reason': None}]})}\n\n"

            yield f"data: {json.dumps({'id': rid, 'object': 'chat.completion.chunk', 'created': created, 'model': model, 'choices': [{'index': 0, 'delta': {}, 'finish_reason': finish_reason}]})}\n\n"
            yield "data: [DONE]\n\n"

            # Log success
            latency = int((time.time() - start_time) * 1000)
            pt = int(len(prompt.split()) * 1.3)
            ct = int(len("".join(accumulated_chunks).split()) * 1.3)
            APIRequestLog.objects.create(
                user=user,
                api_key=api_key_obj,
                endpoint="/v1/chat/completions",
                status_code=200,
                latency=latency,
                model=model,
                prompt_tokens=pt,
                completion_tokens=ct,
                total_tokens=pt + ct
            )
            if not chat_session:
                self._cleanup_stateless_session(api, ds_chat_session_id)

        return StreamingHttpResponse(event_generator(), content_type="text/event-stream")

    @staticmethod
    def _cleanup_stateless_session(api, ds_chat_session_id: str) -> None:
        def _run():
            try:
                api.delete_chat_session(ds_chat_session_id)
            except Exception as exc:
                log.warning("Failed to delete stateless DeepSeek session %s: %s", ds_chat_session_id, exc)

        threading.Thread(target=_run, daemon=True).start()

    def _block_response(self, api, chat_session, ds_chat_session_id, parent_id, prompt, model, thinking, search, user, api_key_obj, *, tools=None):
        import uuid
        import time
        from a_proxy.models import APIRequestLog

        start_time = time.time()
        params = {
            "chat_session_id": ds_chat_session_id,
            "prompt": prompt,
            "thinking_enabled": thinking,
            "search_enabled": search,
        }
        if parent_id is not None:
            params["parent_message_id"] = parent_id

        parts = []
        try:
            for chunk in api.chat_completion(**params):
                ctype = chunk.get("type", "")
                if ctype == "ready":
                    mid = chunk.get("response_message_id")
                    if mid and chat_session:
                        chat_session.parent_message_id = mid
                        chat_session.save()
                if ctype == "content":
                    text = chunk.get("content", "")
                    if text:
                        parts.append(text)
        except Exception as e:
            latency = int((time.time() - start_time) * 1000)
            pt = int(len(prompt.split()) * 1.3)
            APIRequestLog.objects.create(
                user=user,
                api_key=api_key_obj,
                endpoint="/v1/chat/completions",
                status_code=502,
                latency=latency,
                model=model,
                prompt_tokens=pt,
                completion_tokens=0,
                total_tokens=pt
            )
            return JsonResponse({"error": {"message": str(e), "type": "upstream_error"}}, status=status.HTTP_502_BAD_GATEWAY)

        answer = "".join(parts)
        content_out, parsed_calls, finish_reason = parse_tool_calls(answer, tools)
        pt = int(len(prompt.split()) * 1.3)
        ct = int(len(answer.split()) * 1.3)
        latency = int((time.time() - start_time) * 1000)

        APIRequestLog.objects.create(
            user=user,
            api_key=api_key_obj,
            endpoint="/v1/chat/completions",
            status_code=200,
            latency=latency,
            model=model,
            prompt_tokens=pt,
            completion_tokens=ct,
            total_tokens=pt + ct
        )

        message_payload = {"role": "assistant", "content": content_out}
        if parsed_calls:
            message_payload["tool_calls"] = parsed_calls

        if not chat_session:
            self._cleanup_stateless_session(api, ds_chat_session_id)

        return JsonResponse({
            "id": "chatcmpl-" + uuid.uuid4().hex,
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{
                "index": 0,
                "message": message_payload,
                "finish_reason": finish_reason,
            }],
            "usage": {
                "prompt_tokens": pt,
                "completion_tokens": ct,
                "total_tokens": pt + ct
            }
        })



