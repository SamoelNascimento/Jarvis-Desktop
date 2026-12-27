# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Production UI compatibility routes formerly provided by Vite's proxy."""
from __future__ import annotations
import os
import httpx
from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask


def install_omni_proxy(app) -> None:
    @app.api_route('/omni/{path:path}', methods=['GET', 'POST'])
    async def omni_proxy(path: str, request: Request):
        from ultron.server.ultron_brain import _check
        _check(request, json_body=request.method == 'POST')
        # Only the configured gateway is reachable; callers cannot supply a host.
        base = os.environ.get('OMNIROUTE_URL', 'http://127.0.0.1:20128').rstrip('/')
        if base.endswith('/v1'):
            base = base[:-3]
        if '..' in path.split('/') or path.startswith('/'):
            raise HTTPException(400, 'Invalid proxy path')
        headers = {'Content-Type': request.headers.get('content-type', 'application/json')}
        key = os.environ.get('OMNIROUTE_API_KEY', '').strip()
        if key:
            headers['Authorization'] = f'Bearer {key}'
        client = httpx.AsyncClient(timeout=httpx.Timeout(180, connect=5))
        try:
            outgoing = client.build_request(request.method, f'{base}/{path}',
                                            params=request.query_params,
                                            headers=headers, content=await request.body())
            upstream = await client.send(outgoing, stream=True)
        except httpx.HTTPError:
            await client.aclose()
            raise HTTPException(503, 'Configured model gateway unavailable') from None

        async def close():
            await upstream.aclose()
            await client.aclose()
        async def chunks():
            try:
                async for chunk in upstream.aiter_bytes():
                    yield chunk
            finally:
                await close()
        return StreamingResponse(chunks(), status_code=upstream.status_code,
                                 headers={'Content-Type': upstream.headers.get('content-type', 'application/json')},
                                 background=BackgroundTask(close))
