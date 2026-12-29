"""Closed provider registry. A selection cannot mix cloud services."""
from gemini import MODELS as GEMINI, GeminiLocator
from groq_vision import MODEL as GROQ, GroqLocator
from nvidia_vision import DEFAULTS as NVIDIA, NvidiaLocator
from vision import VisionError


def provider_name(models):
    selection = tuple(models)
    if selection == GEMINI or (len(selection) == 1 and selection[0] in GEMINI):
        return "Gemini"
    if selection == (GROQ,):
        return "Groq"
    if selection == NVIDIA:
        return "NVIDIA"
    raise VisionError("Invalid cloud selection")


def cloud_locator(models, get_key, usage):
    name = provider_name(models)
    if name == "Gemini":
        return GeminiLocator(models, get_key, usage)
    if name == "Groq":
        return GroqLocator(get_key, usage)
    return NvidiaLocator(models, get_key, usage)
