"""Extracts the audio track from a video file into a standalone WAV file, so it can be fed
through the EXACT SAME transcription pipeline already built for audio uploads
(`transcription_client.transcribe`) — video's only genuinely new step.

Uses `imageio-ffmpeg`'s bundled static ffmpeg binary rather than shelling out to a system
`ffmpeg` — this host has no system-wide ffmpeg install, and a pip-installed static binary keeps
the whole capability inside this service's own dependencies (no host-level change)."""
import os
import subprocess
import tempfile

import imageio_ffmpeg


class AudioExtractionFailed(Exception):
    pass


def extract_audio_track(video_path: str) -> str:
    """Returns the path to a fresh temp WAV file (mono, 16kHz PCM — matches what the
    transcription worker's own faster-whisper model expects on the audio side, same rate
    real audio uploads' original files already commonly are). Caller owns the returned file
    and must remove it once transcription is done — it is a transient intermediate, unlike
    the raw video (which stays in UPLOAD_DIR permanently, same storage-fix rule as every
    other Source type)."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    fd, wav_path = tempfile.mkstemp(suffix=".wav", prefix="kb_video_audio_")
    os.close(fd)
    cmd = [
        ffmpeg_exe, "-y", "-i", video_path,
        "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
        wav_path,
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        try:
            os.remove(wav_path)
        except OSError:
            pass
        stderr = result.stderr.decode(errors="replace")[-1500:]
        raise AudioExtractionFailed(f"ffmpeg audio extraction failed (exit {result.returncode}): {stderr}")
    return wav_path
