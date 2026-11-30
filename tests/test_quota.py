from app.quota import can_accept_upload, remaining_quota


def test_quota_accepts_file_that_fits_exactly():
    assert can_accept_upload(80, 20, 100)
    assert remaining_quota(80, 100) == 20


def test_quota_rejects_file_that_overflows():
    assert not can_accept_upload(80, 21, 100)
    assert remaining_quota(120, 100) == 0
