def mask_student_name(full_name: str) -> str:
    """Mask each word of a student's full name for default public disclosure."""
    parts = [part.strip() for part in (full_name or "").split() if part.strip()]
    if not parts:
        return "Not Disclosed"
    masked_parts = []
    for part in parts:
        if len(part) == 1:
            masked_parts.append("*")
        else:
            masked_parts.append(part[0] + "*" * (len(part) - 1))
    return " ".join(masked_parts)
