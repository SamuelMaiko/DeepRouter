#!/usr/bin/env bash
uvicorn core.asgi:application --host 0.0.0.0 --port $PORT
