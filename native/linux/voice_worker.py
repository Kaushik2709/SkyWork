"""One-shot local Whisper.cpp adapter. No audio files or partial transcripts."""
import array
import ctypes as c
import os
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/companion"))
from voice import RATE, MAX_BYTES

HOME = Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")/"desktop-assistant/voice"
WHISPER = HOME/"whisper"
LIBRARY = WHISPER/"libwhisper.so.1"
MODEL = WHISPER/"ggml-small.en-q5_1.bin"
VAD = WHISPER/"ggml-silero-v6.2.0.bin"
ARCHIVE = "whisper-bin-ubuntu-x64.tar.gz"
THREADS = max(1, min(8, os.cpu_count() or 4))


def installed():
    return (LIBRARY.is_file() and MODEL.is_file() and VAD.is_file()
            and (WHISPER/"libggml.so.1").is_file()
            and (WHISPER/"libggml-base.so.1").is_file()
            and any(WHISPER.glob("libggml-cpu-*.so")))


class Aheads(c.Structure):
    _fields_ = [("n_heads", c.c_size_t), ("heads", c.c_void_p)]


class ContextParams(c.Structure):
    _fields_ = [
        ("use_gpu", c.c_bool), ("flash_attn", c.c_bool), ("gpu_device", c.c_int),
        ("dtw_token_timestamps", c.c_bool), ("dtw_aheads_preset", c.c_int),
        ("dtw_n_top", c.c_int), ("dtw_aheads", Aheads), ("dtw_mem_size", c.c_size_t)]


class Greedy(c.Structure):
    _fields_ = [("best_of", c.c_int)]


class BeamSearch(c.Structure):
    _fields_ = [("beam_size", c.c_int), ("patience", c.c_float)]


class VadParams(c.Structure):
    _fields_ = [
        ("threshold", c.c_float), ("min_speech_duration_ms", c.c_int),
        ("min_silence_duration_ms", c.c_int), ("max_speech_duration_s", c.c_float),
        ("speech_pad_ms", c.c_int), ("samples_overlap", c.c_float)]


class FullParams(c.Structure):
    _fields_ = [
        ("strategy", c.c_int), ("n_threads", c.c_int), ("n_max_text_ctx", c.c_int),
        ("offset_ms", c.c_int), ("duration_ms", c.c_int),
        ("translate", c.c_bool), ("no_context", c.c_bool), ("no_timestamps", c.c_bool),
        ("single_segment", c.c_bool), ("print_special", c.c_bool),
        ("print_progress", c.c_bool), ("print_realtime", c.c_bool),
        ("print_timestamps", c.c_bool),
        ("token_timestamps", c.c_bool), ("thold_pt", c.c_float), ("thold_ptsum", c.c_float),
        ("max_len", c.c_int), ("split_on_word", c.c_bool), ("max_tokens", c.c_int),
        ("debug_mode", c.c_bool), ("audio_ctx", c.c_int), ("tdrz_enable", c.c_bool),
        ("suppress_regex", c.c_char_p),
        ("initial_prompt", c.c_char_p), ("carry_initial_prompt", c.c_bool),
        ("prompt_tokens", c.c_void_p), ("prompt_n_tokens", c.c_int),
        ("language", c.c_char_p), ("detect_language", c.c_bool),
        ("suppress_blank", c.c_bool), ("suppress_nst", c.c_bool),
        ("temperature", c.c_float), ("max_initial_ts", c.c_float),
        ("length_penalty", c.c_float), ("temperature_inc", c.c_float),
        ("entropy_thold", c.c_float), ("logprob_thold", c.c_float),
        ("no_speech_thold", c.c_float),
        ("greedy", Greedy), ("beam_search", BeamSearch),
        ("new_segment_callback", c.c_void_p), ("new_segment_callback_user_data", c.c_void_p),
        ("progress_callback", c.c_void_p), ("progress_callback_user_data", c.c_void_p),
        ("encoder_begin_callback", c.c_void_p), ("encoder_begin_callback_user_data", c.c_void_p),
        ("abort_callback", c.c_void_p), ("abort_callback_user_data", c.c_void_p),
        ("logits_filter_callback", c.c_void_p), ("logits_filter_callback_user_data", c.c_void_p),
        ("grammar_rules", c.c_void_p), ("n_grammar_rules", c.c_size_t),
        ("i_start_rule", c.c_size_t), ("grammar_penalty", c.c_float),
        ("vad", c.c_bool), ("vad_model_path", c.c_char_p), ("vad_params", VadParams)]


_library = None


def library():
    global _library
    if _library is None:
        ptr, integer, text = c.c_void_p, c.c_int, c.c_char_p
        c.CDLL(str(WHISPER/"libggml-base.so.1"), mode=c.RTLD_GLOBAL)
        ggml = c.CDLL(str(WHISPER/"libggml.so.1"), mode=c.RTLD_GLOBAL)
        ggml.ggml_backend_load_all_from_path.argtypes = [text]
        ggml.ggml_backend_load_all_from_path.restype = None
        ggml.ggml_backend_load_all_from_path(os.fsencode(WHISPER))
        lib = c.CDLL(str(LIBRARY))

        def bind(name, result, *args):
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = result, args
            return fn

        bind("whisper_context_default_params", ContextParams)
        bind("whisper_init_from_file_with_params", ptr, text, ContextParams)
        bind("whisper_full_default_params", FullParams, integer)
        bind("whisper_full", integer, ptr, FullParams, c.POINTER(c.c_float), integer)
        bind("whisper_full_n_segments", integer, ptr)
        bind("whisper_full_n_tokens", integer, ptr, integer)
        bind("whisper_full_get_token_p", c.c_float, ptr, integer, integer)
        bind("whisper_full_get_segment_text", text, ptr, integer)
        bind("whisper_free", None, ptr)
        _library = lib
    return _library


def normalize(pcm):
    """Return peak-normalized mono samples, or None when there is only silence."""
    samples = array.array("h")
    samples.frombytes(pcm)
    if sys.byteorder != "little":
        samples.byteswap()
    count = len(samples)
    mean = sum(samples)/count
    centred = [value - mean for value in samples]
    peak = max(max(centred), -min(centred))
    if peak < 16:
        return None
    scale = 0.9 / peak
    return [value * scale for value in centred]


class Whisper:
    def __init__(self):
        self._context = None
        self._lib = None

    def load(self):
        if self._context is None:
            lib = library()
            context_params = lib.whisper_context_default_params()
            context_params.use_gpu = False
            context = lib.whisper_init_from_file_with_params(os.fsencode(MODEL), context_params)
            if not context:
                raise ValueError
            self._lib = lib
            self._context = context
        return self._lib, self._context

    def close(self):
        if self._context is not None:
            self._lib.whisper_free(self._context)
            self._context = None

    def transcribe(self, pcm):
        if not 0 < len(pcm) <= MAX_BYTES or len(pcm) % 2:
            raise ValueError
        values = normalize(pcm)
        if not values:
            return ""
        samples = (c.c_float * len(values))(*values)
        lib, context = self.load()
        params = lib.whisper_full_default_params(0)
        language, vad_path = b"en", os.fsencode(VAD)
        params.n_threads = THREADS
        params.language = language
        params.no_context = True
        params.no_timestamps = True
        params.single_segment = True
        params.print_special = False
        params.print_progress = False
        params.print_realtime = False
        params.print_timestamps = False
        params.suppress_nst = True
        params.temperature_inc = 0.2
        params.max_tokens = 64
        params.vad = True
        params.vad_model_path = vad_path
        params.vad_params.speech_pad_ms = 100
        params.audio_ctx = 0
        text, confidence = self._decode(samples, params)
        # Short dictation lacks sentence context. Only retry uncertain audio,
        # never silence. Keep clear homophones on the unprompted path.
        if text and len(values) <= 2 * RATE and confidence < 0.20:
            params.initial_prompt = (b"I want to find a button, to copy text, "
                                     b"to quote a passage, or to explain a setting.")
            alternative, score = self._decode(samples, params)
            if alternative and score >= 0.30:
                return alternative
        return text

    def _decode(self, samples, params):
        lib, context = self.load()
        if lib.whisper_full(context, params, samples, len(samples)):
            raise ValueError
        parts = []
        confidence = 1.0
        for index in range(lib.whisper_full_n_segments(context)):
            text = lib.whisper_full_get_segment_text(context, index)
            if text:
                for token in range(lib.whisper_full_n_tokens(context, index)):
                    confidence = min(confidence, lib.whisper_full_get_token_p(context, index, token))
                parts.append(text.decode("utf-8", "replace"))
        text = " ".join("".join(parts).split())
        if not any(character.isalnum() for character in text):
            return "", confidence
        if ((text.startswith("[") and text.endswith("]"))
                or (text.startswith("(") and text.endswith(")"))):
            return "", confidence
        return text, confidence


def _read_exact(stream, size):
    data = bytearray()
    while len(data) < size:
        chunk = stream.read(size - len(data))
        if not chunk:
            return None
        data.extend(chunk)
    return bytes(data)


def serve():
    """Keep the Whisper context loaded for length-prefixed turns until EOF."""
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    engine = Whisper()
    try:
        while True:
            header = _read_exact(stdin, 4)
            if header is None:
                break
            (size,) = struct.unpack(">I", header)
            if size == 0:
                engine.load()
                stdout.write(b"\x00\x00\x00\x00\x00")
                stdout.flush()
                continue
            if size > MAX_BYTES or size % 2:
                stdout.write(b"\x01\x00\x00\x00\x00")
                stdout.flush()
                raise SystemExit(1)
            pcm = _read_exact(stdin, size)
            if pcm is None:
                break
            payload = engine.transcribe(pcm).encode("utf-8")
            stdout.write(struct.pack(">BI", 0, len(payload)) + payload)
            stdout.flush()
    finally:
        engine.close()


if __name__ == "__main__":
    import resource
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from worker_limits import restrict
    if "--server" in sys.argv[1:]:
        restrict(True, voice_data=HOME, cpu_limit=1800)
        serve()
    else:
        restrict(True, voice_data=HOME)
        resource.setrlimit(resource.RLIMIT_CPU, (45, 45))
        engine = Whisper()
        try:
            result = engine.transcribe(sys.stdin.buffer.read(MAX_BYTES+1))
        finally:
            engine.close()
        sys.stdout.buffer.write(result.encode("utf-8"))
