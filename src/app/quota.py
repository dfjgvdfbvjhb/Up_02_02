from __future__ import annotations


def can_accept_upload(used_bytes: int, upload_size: int, quota_bytes: int) -> bool:
    """Return whether a positive upload fits into the user's remaining quota."""
    return (
        upload_size > 0
        and used_bytes >= 0
        and quota_bytes > 0
        and used_bytes + upload_size <= quota_bytes
    )


def remaining_quota(used_bytes: int, quota_bytes: int) -> int:
    return max(quota_bytes - used_bytes, 0)
