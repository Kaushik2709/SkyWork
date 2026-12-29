"""One bounded lookup on an anonymous pipe. Never write user content to diagnostics."""
import sys

from PIL import Image
from guide import Point
from controls import locate_local, symbol
from spatial import split_query
from vision import target_words
from guide_wire import identity, pack, read
from platform_contract import valid_size
from vision import DenseMiss, MissingLabel, OcrFailure, OllamaLocator, VisionError


def run(message, source, get_key, semantic=None):
    kind = message.get("kind")
    fields = set(message) - set(identity(message))
    if kind in ("plan", "assess", "intent", "next"):
        return run_task(message, fields, source, get_key)
    base = {"kind", "size", "question", "model"}
    valid_locate = kind == "locate" and base <= fields <= base | {"semantic", "visual"}
    valid_explain = kind == "explain" and fields == base | {"anchor"}
    if not (valid_locate or valid_explain):
        raise ValueError("Invalid request")
    visual = message.get("visual", False)
    if type(visual) is not bool:
        raise ValueError("Invalid locator strategy")
    width, height = message["size"]
    if not valid_size(width, height):
        raise ValueError("Invalid size")
    question = message["question"]
    if not isinstance(question, str) or not 1 <= len(question) <= 96 or not question.strip():
        raise ValueError("Invalid question")
    size = width * height * 3
    pixels = source.read(size)
    if len(pixels) != size or source.read(1):
        raise ValueError("Invalid frame")
    frame = Image.frombytes("RGB", (width, height), pixels)
    if kind == "explain":
        from gemini import GeminiLocator
        from providers import provider_name
        from quota import Usage
        models = message["model"]
        if (not isinstance(models, dict) or set(models) != {"models"}
                or not isinstance(models["models"], list) or provider_name(models["models"]) != "Gemini"):
            raise VisionError("Choose Gemini to explain shared content")
        value = message["anchor"]
        if value is not None and (not isinstance(value, list) or len(value) != 2):
            raise ValueError("Invalid anchor")
        point = Point(*value) if value is not None else None
        locator = GeminiLocator(models["models"], get_key, Usage())
        answer = locator.explain(frame, question, point)
        return {"kind": "answer", "answer": answer, "engine": locator.used}
    if semantic and message.get("semantic"):
        point = semantic(frame, question, message["semantic"])
        if point is not None:
            return {"kind": "point", "points": [[point.x, point.y]], "engine": "AT-SPI"}
    if visual and target_words(question) == ["new", "tab", "button"]:
        question = "New-tab (+) control at the end of the browser tab strip"
    model = message["model"]
    if (isinstance(model, dict) and set(model) in ({"models"}, {"models", "automatic"})
            and isinstance(model["models"], list) and type(model.get("automatic", False)) is bool):
        from grounding import TemporaryFailure
        from quota import Usage
        from providers import provider_name, cloud_locator
        automatic = model.get("automatic", False)
        # Recognize common symbols without waiting for a network round trip.
        provider = provider_name(model["models"])
        local_first = provider != "NVIDIA" or "automatic" in model or bool(symbol(split_query(target_words(question))[0]))
        if local_first and not visual:
            try:
                point = locate_local(frame, question, timeout=4)
            except (MissingLabel, DenseMiss, OcrFailure):
                pass
            else:
                return {"kind": "point", "points": [[point.x, point.y]], "engine": "OCR"}
        usage = Usage(automatic=automatic)
        locator = cloud_locator(model["models"], get_key, usage)
        try:
            point = locator.locate(frame, question)
        except TemporaryFailure as error:
            if local_first or visual:
                raise
            try:
                point = locate_local(frame, question, timeout=8)
            except (MissingLabel, DenseMiss, OcrFailure):
                raise error from None
            return {"kind": "point", "points": [[point.x, point.y]], "engine": "OCR"}
    elif model is None:
        if visual:
            raise MissingLabel("No clear match · this control needs visual grounding")
        point = locate_local(frame, question)
        return {"kind": "point", "points": [[point.x, point.y]], "engine": None}
    elif isinstance(model, str) and 1 <= len(model) <= 100 and "cloud" not in model.lower():
        locator = OllamaLocator(model)
        point = locator.locate(frame, question)
    else:
        raise ValueError("Invalid provider")
    return {"kind": "point", "points": [[point.x, point.y]], "engine": getattr(locator, "used", None)}


def run_task(message, fields, source, get_key):
    from grounding import TemporaryFailure
    from intent_planner import GeminiPlanner
    from quota import Usage

    kind = message["kind"]
    base = {"kind", "question", "model"}
    expected = base | {
        "plan": {"context"}, "intent": {"context"},
        "assess": {"goal", "action", "size", "recovery"},
        "next": {"context", "intent", "observation", "history", "mode"},
    }[kind]
    if kind == "next" and "size" in fields:
        expected.add("size")
    model = message["model"]
    if (fields != expected or not isinstance(model, dict) or set(model) != {"models"}
            or not isinstance(model["models"], list)):
        raise ValueError("Invalid task request")

    planner = GeminiPlanner(model["models"], get_key, Usage())
    frame = None
    if "size" in fields:
        width, height = message["size"]
        if not valid_size(width, height):
            raise ValueError("Invalid observation")
        size = width * height * 3
        pixels = source.read(size)
        if len(pixels) != size or source.read(1):
            raise ValueError("Invalid frame")
        frame = Image.frombytes("RGB", (width, height), pixels)
    elif source.read(1):
        raise ValueError("Unexpected task payload")

    instruction = message["question"]
    try:
        if kind == "assess":
            proposal = planner.assess(instruction, message["goal"], message["action"], frame,
                                      recovery=message["recovery"])
        elif kind == "next":
            proposal = planner.decide(instruction, message["context"], message["intent"], message["observation"],
                                      message["history"], message["mode"], frame)
        elif kind == "intent":
            proposal = planner.intent(instruction, message["context"])
        else:
            proposal = planner.plan(instruction, message["context"])
    except TemporaryFailure as error:
        return {"kind": "unavailable", "error": str(error)}
    return {"kind": kind, "proposal": proposal}


def main(get_key, semantic=None, restrict=None):
    try:
        message = read(sys.stdin.buffer)
    except (ValueError, RecursionError):
        raise SystemExit(2) from None
    try:
        if restrict:
            try:
                restrict(message.get("model") is None, isinstance(message.get("model"), dict))
            except (OSError, ValueError, AttributeError):
                raise VisionError("Check Landlock and libseccomp worker limits") from None
        result = run(message, sys.stdin.buffer, get_key, semantic)
    except VisionError as error:
        result = {"kind": "error", "error": str(error)}
    except Exception:
        result = {"kind": "error", "error": "Vision worker failed"}
    sys.stdout.buffer.write(pack(identity(message) | result))
