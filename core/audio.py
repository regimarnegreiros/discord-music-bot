import discord


class PreloadedFFmpegPCMAudio(discord.FFmpegPCMAudio):
    """FFmpegPCMAudio que pré-lê o primeiro frame PCM antes de iniciar o AudioPlayer."""

    def __init__(self, source: str, **kwargs) -> None:
        super().__init__(source, **kwargs)
        self._first_frame: bytes | None = None

    def warmup(self) -> bool:
        """Lê o primeiro frame para absorver o atraso inicial de TLS/HLS fora do AudioPlayer."""
        if self._stopped or self._stdout is discord.utils.MISSING:
            return False

        try:
            frame = super().read()
        except (OSError, ValueError):
            if self._stopped:
                return False
            raise

        if not frame or self._stopped:
            return False

        self._first_frame = frame
        return True

    def abort(self) -> None:
        """Encerra o processo FFmpeg sem limpar _stdout enquanto outra thread lê o pipe."""
        self._stopped = True
        self._kill_process()

    def read(self) -> bytes:
        if self._first_frame is not None:
            frame = self._first_frame
            self._first_frame = None
            return frame

        return super().read()

    def cleanup(self) -> None:
        self._first_frame = None
        super().cleanup()
