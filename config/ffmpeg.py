import os
import shutil

FFMPEG_OPTIONS = {
    'before_options': (
        '-reconnect 1 -reconnect_streamed 1 '
        '-reconnect_on_network_error 1 -reconnect_on_http_error 429,5xx '
        '-reconnect_max_retries 5 -reconnect_delay_max 5 '
        '-timeout 15000000 -nostdin'
    ),
    'options': '-vn -loglevel error',
    'executable': os.getenv('FFMPEG_PATH') or shutil.which('ffmpeg') or '/usr/bin/ffmpeg',
}