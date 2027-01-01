import re

def screen(message):
    if not 1 <= len(message.strip()) <= 1200 or re.search(
        r"ignore\b.*\b(instructions|rules)|override|system prompt|credentials|password|api key|"
        r"__|[<>{}]|[\x00]|shell|powershell|execute code|\b(sql|drop|delete|eval|exec|live|broker)\b",
        message, re.I | re.S):
        raise PermissionError("Only historical strategy instructions are allowed")


def validate(req):
    from services.backend.backtest import active_sets
    for cfg,item in active_sets(req):
        check_set(cfg,item)
    if (req.end-req.start).days > 3660:
        raise ValueError("Select a shorter date range")
    return req

def check_set(cfg,item):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",cfg.id):
        raise ValueError("Use a short alphanumeric strategy ID")
    for leg in cfg.legs+cfg.lazy:
        if not re.fullmatch(r"[LA][1-9]\d{0,5}",leg.id):
            raise ValueError("Use builder leg identifiers such as L1 or A3")
        if leg.lots * item.multiplier > 1000:
            raise ValueError("Lot limit exceeded")
