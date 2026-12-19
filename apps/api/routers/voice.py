"""Voice notes: upload/list, optional transcription, optional TTS."""

from __future__ import annotations

from fastapi import APIRouter, Body, File, HTTPException, Request, UploadFile
from fastapi.responses import Response

from apps.api.deps import get_services

router = APIRouter()


@router.post("/projects/{project_id}/voice/notes")
async def upload_voice_note(project_id: str, request: Request, file: UploadFile = File(...)):
    services = get_services(request)
    data = await file.read()
    try:
        return await services.voice.save_note(project_id, file.filename or "note.webm", data)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/projects/{project_id}/voice/notes")
async def list_voice_notes(project_id: str, request: Request):
    services = get_services(request)
    return {"notes": await services.voice.list_notes(project_id)}


@router.post("/projects/{project_id}/voice/notes/{note_id}/transcribe")
async def transcribe_voice_note(project_id: str, note_id: str, request: Request):
    services = get_services(request)
    try:
        return await services.voice.transcribe(project_id, note_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/voice/tts")
async def text_to_speech(request: Request, body: dict = Body(...)):
    services = get_services(request)
    try:
        audio, content_type = await services.voice.synthesize(
            str(body.get("text") or ""), voice=str(body.get("voice") or "default")
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(501, str(exc)) from exc
    return Response(content=audio, media_type=content_type)
