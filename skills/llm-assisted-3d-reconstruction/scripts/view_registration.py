"""Keep visual-only photo rows out of registered computations."""


def registration(view):
    status = view.get("registration", "verified")
    if status not in ("verified", "visual_only"):
        raise ValueError("registration must be verified or visual_only")
    return status


def require_registered(view):
    if registration(view) == "visual_only":
        name = view.get("id", view.get("image", view.get("camera", "view")))
        raise ValueError(f"{name}: visual_only cannot be used in a registered-only manifest")
