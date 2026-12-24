"""Handlers for content_plan_save, content_script_save, content_note_save and content_find.
Text being saved goes through textfix first, so a slipped Cyrillic word never reaches the database or the exports."""

import json
import logging

from . import store
from ..common.textfix import fix_args

logger = logging.getLogger(__name__)


def _call(fn, args: dict, next_step: str = None) -> str:
    try:
        result = fn(args or {})
    except ValueError as exc:
        return json.dumps({"success": False, "error": str(exc)}, ensure_ascii=False)
    except Exception as exc:
        logger.warning("%s failed: %s", fn.__name__, exc)
        return json.dumps({"success": False, "error": f"Could not write to / read from the database: {exc}"}, ensure_ascii=False)
    out = {"success": True, **result}
    if next_step:
        out["next_step"] = next_step
    return json.dumps(out, ensure_ascii=False)


def content_plan_save(args: dict, **kwargs) -> str:
    args = fix_args(args or {})
    step = "Give the user the plan as a table and its plan id. Scripts for its items: content_script_save with item_id."
    assumed = str(args.get("assumptions") or "").strip()
    if assumed and assumed.lower().strip(" .") not in store.NOTHING_ASSUMED:
        step += (" REQUIRED in the answer (and in Kanban's metadata.text), as its own line right under the first "
                 f"two lines, before the numbers: \"Taxminlar: {assumed}\" — the client must see what you decided "
                 "for them and be able to correct it in one reply.")
    return _call(store.save_plan, args, step)


def content_script_save(args: dict, **kwargs) -> str:
    return _call(store.save_script, fix_args(args or {}))


def content_find(args: dict, **kwargs) -> str:
    return _call(store.find, args)


def content_note_save(args: dict, **kwargs) -> str:
    return _call(store.save_note, fix_args(args or {}))
