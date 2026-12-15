import asyncio
import contextlib
import json
import os
import signal
import sys
from typing import Any

_EXTRACT_FIELDS = (
    'url',
    'webpage_url',
    'title',
    'uploader',
    'artists',
    'duration',
    'is_live',
    'live_status',
    'thumbnail',
)

_active_processes: set[asyncio.subprocess.Process] = set()


def _compact_thumbnails(thumbnails: Any) -> list[dict[str, Any]]:
    """Mantém apenas URL e dimensões das thumbnails usadas na seleção 1:1."""
    if not isinstance(thumbnails, list):
        return []

    return [
        {
            'url': thumb['url'],
            'width': thumb.get('width'),
            'height': thumb.get('height'),
        }
        for thumb in thumbnails
        if isinstance(thumb, dict) and thumb.get('url')
    ]


def _compact_info(info: Any) -> dict[str, Any] | None:
    """Reduz o dicionário retornado pelo yt-dlp aos campos efetivamente usados pelo bot."""
    if not isinstance(info, dict):
        return None

    compact: dict[str, Any] = {
        key: info[key] for key in _EXTRACT_FIELDS if key in info
    }

    if 'thumbnails' in info:
        compact['thumbnails'] = _compact_thumbnails(info['thumbnails'])

    if 'entries' in info and info['entries'] is not None:
        compact['entries'] = [
            item for entry in info['entries']
            if entry and (item := _compact_info(entry))
        ]

    return compact


def _kill_process_group(proc: asyncio.subprocess.Process) -> None:
    """Encerra o grupo de processos (Python + deno) evitando subprocessos órfãos."""
    if proc.returncode is not None:
        return

    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, AttributeError, OSError):
        try:
            proc.kill()
        except ProcessLookupError:
            pass


async def _cleanup_process(proc: asyncio.subprocess.Process) -> None:
    """Mata o grupo de processos e aguarda o encerramento sem propagar erros de coleta."""
    _kill_process_group(proc)

    try:
        await proc.wait()
    except ProcessLookupError:
        pass


async def extract_info(
    query: str,
    options: dict[str, Any],
    *,
    timeout: float = 60.0
) -> dict[str, Any] | None:
    """Executa o yt-dlp em subprocesso isolado fora do GIL do processo principal."""
    payload = json.dumps({'query': query, 'options': options}).encode('utf-8')

    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        '-m',
        'utils.ytdlp',
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        start_new_session=True,
    )
    _active_processes.add(proc)

    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(payload), timeout=timeout)
    except asyncio.CancelledError:
        await _cleanup_process(proc)
        raise
    except asyncio.TimeoutError:
        await _cleanup_process(proc)
        print(f'Timeout ao extrair via yt-dlp ({query})')
        return None
    finally:
        _active_processes.discard(proc)

    if proc.returncode != 0:
        err_msg = stderr.decode('utf-8', errors='replace').strip()
        if err_msg:
            print(f'Erro no subprocesso yt-dlp ({query}): {err_msg}')
        return None

    raw = stdout.decode('utf-8', errors='replace').strip()
    if not raw:
        return None

    return json.loads(raw)


async def terminate_all() -> None:
    """Encerra todos os subprocessos yt-dlp ativos durante o shutdown do bot."""
    for proc in list(_active_processes):
        await _cleanup_process(proc)
        _active_processes.discard(proc)


def _run_worker() -> None:
    """Ponto de entrada do subprocesso filho que executa o yt-dlp isolado."""
    import yt_dlp

    request = json.loads(sys.stdin.read())
    query = request['query']
    options = request['options']

    # Redireciona qualquer saída do yt-dlp para stderr para preservar JSON puro no stdout
    with contextlib.redirect_stdout(sys.stderr), yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(query, download=False)

    sys.stdout.write(json.dumps(_compact_info(info), ensure_ascii=False))
    sys.stdout.flush()


if __name__ == '__main__':
    _run_worker()
