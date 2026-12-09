# Prioriza streams HLS (m3u8), que evitam 403 por ausência de PO Token no YouTube e resets em conexões TCP longas
AUDIO_FORMAT = 'bestaudio[protocol*=m3u8]/bestaudio/best'

YDL_OPTIONS = {
    'quiet': True,
    'ignoreerrors': True,
    'format': AUDIO_FORMAT,
    'noplaylist': True,
    'source_address': '0.0.0.0',
}

YDL_OPTIONS_FLAT = {
    'extract_flat': True,
    'quiet': True,
    'ignoreerrors': True,
    'format': AUDIO_FORMAT,
    'noplaylist': True,
    'source_address': '0.0.0.0',
}