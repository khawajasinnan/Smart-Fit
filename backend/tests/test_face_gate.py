

def test_an_uploaded_photo_may_lean_more_when_qwen_draws():
    """3 Dec 2026: two good photos with a slight lean were refused ("Keep your head straight"); Qwen redraws
    the head at any angle, so the service allows 25 degrees then (the camera guide keeps 12)."""
    import math

    from services.hairstyle.face_gate import head_pose

    a = math.radians(18)
    eyes = [(0, 0), (20, 0), (60, 0), (80, 0)]
    rot = [(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in eyes]
    nose_mid = ((rot[0][0] + rot[3][0]) / 2 - 30 * math.sin(a), (rot[0][1] + rot[3][1]) / 2 + 30 * math.cos(a))
    pts = [*rot, nose_mid]
    assert head_pose(pts) == "HEAD_TILTED"
    assert head_pose(pts, max_tilt=25.0) is None
