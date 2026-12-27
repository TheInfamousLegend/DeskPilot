"""Zero-token deterministic playbook replay with automatic LLM self-healing handoff."""
import json, logging, os
import actions, browser_cdp, capture, core, tools

def _exec_step(raw, undo_stack, stop):
    kind = raw["type"]
    if kind == "uia_invoke":
        return capture.uia_invoke(raw["name"], raw.get("automation_id", ""))
    if kind == "uia_set_value":
        return capture.uia_set_value(raw["name"], raw["text"], raw.get("automation_id", ""))
    if kind == "browser_open":
        return browser_cdp.open_url(raw["url"])
    if kind == "browser_click":
        return browser_cdp.click(raw["selector"])
    if kind == "browser_fill":
        return browser_cdp.fill(raw["selector"], raw["text"])
    if kind == "file_ops":
        return tools.file_op(raw, undo_stack)
    return actions.execute(raw, stop)

def run(playbook, session, ui, stop):
    """Return ('done' | 'heal' | 'stopped', completed_notes, reason)."""
    steps = playbook.get("steps") or []
    if not steps:
        return "heal", [], "playbook has no steps"
    undo_stack = session.setdefault("undo", [])
    allow = session.setdefault("allow", set())
    done = []
    for idx, raw in enumerate(steps, 1):
        if stop.is_set():
            return "stopped", done, "Stopped"
        kind = raw.get("type", "")
        if kind not in core.REPLAYABLE:
            return "heal", done, f"step {idx} ({kind}) needs vision"
        if core.is_redacted_placeholder(raw.get("text")):
            return "heal", done, f"step {idx} ({kind}) has redacted input"
        title = capture.active_title()
        if core.blocked(title, os.environ):
            return "heal", done, f"blocked window: {title}"
        if os.getenv("DRY_RUN") == "1":
            ui.log(f"replay {idx}. {kind}: dry run")
            done.append(f"{kind} (dry run)")
            continue
        reason = core.risk(raw, title, raw.get("target") or raw.get("name") or "",
                           trusted=core.typed_hosts(session.get("asks") or []))
        if reason:
            akey = core.approval_key(raw, title, raw.get("name", ""))
            if not akey or akey not in allow:
                detail = core.approval_detail(raw)
                if kind == "file_ops":
                    detail = tools.preview(raw)
                    if raw["op"] == "write":
                        detail += "\n" + core.approval_detail({"text": raw["text"]})
                choice = ui.confirm(f"[Replay] {reason}. Allow?\n{detail}", stop, session_ok=bool(akey))
                if stop.is_set():
                    return "stopped", done, "Stopped"
                if choice == "deny":
                    return "stopped", done, "Not allowed, so I stopped."
                if choice == "session" and akey:
                    allow.add(akey)
        ui.status(f"Replay {idx}/{len(steps)}: {kind}")
        try:
            result = _exec_step(raw, undo_stack, stop)
        except Exception as e:
            result = f"failed: {e}"
        ui.log(f"replay {idx}. {kind}: {result}")
        logging.info("replay %s %s -> %s", idx, kind, result)
        if str(result).startswith("failed"):
            return "heal", done, f"step {idx} ({kind}) failed: {result}"
        done.append(f"{kind}: {str(result)[:80]}")
        stop.wait(0.15)
    return "done", done, ""
