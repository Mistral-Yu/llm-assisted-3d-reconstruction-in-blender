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


def require_measurement_camera(row, camera):
    """Do not let a working manifest override a reserved or visual-only bundle."""
    require_registered(camera)
    role = camera.get("role", "fit")
    if role not in {"fit", "review"} or (role == "review" and row.get("role", "fit") != "review"):
        raise ValueError("reserved or incompatible camera role")
