"""Handlers: design_text_layer, design_check, design_carousel_slice."""

import json
import logging

from . import check, layer

logger = logging.getLogger(__name__)

DELIVER = ("Deliver: in Kanban list the final PNG paths in kanban_complete artifacts (they reach Telegram); in a direct "
           "chat end the reply with MEDIA:<path> on its own line.")


def _ok(data: dict, next_step: str) -> str:
    return json.dumps({"success": True, **data, "next_step": next_step}, ensure_ascii=False)


def _fail(exc) -> str:
    return json.dumps({"success": False, "error": str(exc)}, ensure_ascii=False)


def _run(name: str, fn, args: dict, next_step: str) -> str:
    try:
        return _ok(fn(args or {}), next_step)
    except ValueError as exc:
        return _fail(exc)
    except Exception as exc:
        logger.warning("%s failed: %s", name, exc)
        return _fail(f"{name} failed: {exc}")


def design_text_layer(args: dict, **kwargs) -> str:
    return _run("design_text_layer", layer.text_layer, args,
                "Fix every warning (re-run with the change), then vision_analyze the file and run design_check. "
                + DELIVER)


def design_check(args: dict, **kwargs) -> str:
    return _run("design_check", check.design_check, args,
                "Open the sheet with vision_analyze and score it with the design-review checklist; fix the lowest "
                "item only, then check again (at most 2 rounds). The sheet is for you — deliver the design itself.")


def design_carousel_slice(args: dict, **kwargs) -> str:
    return _run("design_carousel_slice", layer.carousel_slice, args,
                "Put each slide's text with design_text_layer (same template on every slide), then design_check.")
