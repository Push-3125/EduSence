"""Tests for SelectiveGZipMiddleware (B1: compresslevel=5, skip incompressible types, ENABLE_APP_GZIP flag)."""

from __future__ import annotations

import gzip

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response, StreamingResponse
from httpx import ASGITransport, AsyncClient

from app.middleware.selective_gzip import SelectiveGZipMiddleware


def _build_test_app(*, enabled: bool = True, minimum_size: int = 1000, compresslevel: int = 5) -> FastAPI:
    app = FastAPI()
    app.add_middleware(
        SelectiveGZipMiddleware,
        minimum_size=minimum_size,
        compresslevel=compresslevel,
        enabled=enabled,
    )

    @app.get("/large-json")
    async def large_json() -> JSONResponse:
        return JSONResponse({"items": [{"id": i, "text": "EduSense payload " * 10} for i in range(25)]})

    @app.get("/small-json")
    async def small_json() -> JSONResponse:
        return JSONResponse({"ok": True})

    @app.get("/pdf")
    async def pdf_endpoint() -> Response:
        return Response(content=b"%PDF-1.4 " + b"A" * 5000, media_type="application/pdf")

    @app.get("/docx")
    async def docx_endpoint() -> Response:
        return Response(
            content=b"PK\x03\x04" + b"B" * 5000,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

    @app.get("/zip")
    async def zip_endpoint() -> Response:
        return Response(content=b"PK\x03\x04" + b"Z" * 5000, media_type="application/zip")

    @app.get("/octet")
    async def octet_endpoint() -> Response:
        return Response(content=b"\x00" * 5000, media_type="application/octet-stream")

    @app.get("/image")
    async def image_endpoint() -> Response:
        return Response(content=b"\x89PNG" + b"I" * 5000, media_type="image/png")

    @app.get("/video")
    async def video_endpoint() -> Response:
        return Response(content=b"V" * 5000, media_type="video/mp4")

    @app.get("/audio")
    async def audio_endpoint() -> Response:
        return Response(content=b"M" * 5000, media_type="audio/mpeg")

    @app.get("/sse")
    async def sse_endpoint() -> StreamingResponse:
        async def gen():
            for i in range(5):
                yield f"data: event-{i} " + ("x" * 300) + "\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.get("/pre-encoded")
    async def pre_encoded() -> Response:
        raw = ("pre-encoded content " * 200).encode("utf-8")
        gz = gzip.compress(raw, compresslevel=5)
        return Response(
            content=gz,
            media_type="application/json",
            headers={"Content-Encoding": "gzip"},
        )

    return app


@pytest.mark.asyncio
async def test_large_json_compressed_when_enabled() -> None:
    app = _build_test_app(enabled=True)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res_raw = await client.get("/large-json", headers={"Accept-Encoding": "identity"})
        res_gz = await client.get("/large-json", headers={"Accept-Encoding": "gzip"})

    assert res_raw.status_code == 200
    assert "content-encoding" not in res_raw.headers
    assert res_gz.status_code == 200
    assert res_gz.headers.get("content-encoding") == "gzip"
    assert "accept-encoding" in (res_gz.headers.get("vary") or "").lower()
    # httpx automatically decompresses res_gz.content, verify Content-Length header shrunk
    assert int(res_gz.headers["content-length"]) < len(res_raw.content)
    assert res_gz.json() == res_raw.json()


@pytest.mark.asyncio
async def test_small_json_not_compressed() -> None:
    app = _build_test_app(enabled=True, minimum_size=1000)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/small-json", headers={"Accept-Encoding": "gzip"})

    assert res.status_code == 200
    assert "content-encoding" not in res.headers


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path",
    ["/pdf", "/docx", "/zip", "/octet", "/image", "/video", "/audio", "/sse"],
)
async def test_incompressible_content_types_are_skipped(path: str) -> None:
    app = _build_test_app(enabled=True)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get(path, headers={"Accept-Encoding": "gzip"})

    assert res.status_code == 200
    assert "content-encoding" not in res.headers


@pytest.mark.asyncio
async def test_pre_encoded_response_not_double_compressed() -> None:
    app = _build_test_app(enabled=True)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/pre-encoded", headers={"Accept-Encoding": "gzip"})

    assert res.status_code == 200
    assert res.headers.get("content-encoding") == "gzip"
    assert res.text.startswith("pre-encoded content ")


@pytest.mark.asyncio
async def test_disabled_flag_skips_backend_compression() -> None:
    app = _build_test_app(enabled=False)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/large-json", headers={"Accept-Encoding": "gzip"})

    assert res.status_code == 200
    assert "content-encoding" not in res.headers
