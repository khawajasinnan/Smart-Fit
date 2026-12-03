"""25 Nov 2026, the hairstyle's "wig" look: the new hair gets the photo's light, range and grain; its
edge carries its own colour; a thin rim is trimmed; the old hair becomes the background behind it, never
a ghost of hair."""

import numpy as np

from services.hairstyle import paste_back as pb


def _scene(h=200, w=200):
    rng = np.random.default_rng(0)
    photo = np.full((h, w, 3), 200, np.uint8)
    photo += (rng.standard_normal((h, w, 3)) * 6).astype(np.int8).astype(np.uint8)  # camera grain
    return photo


def test_the_new_hair_takes_the_light_of_the_users_own_hair():
    photo = _scene()
    own = np.zeros((200, 200), bool)
    own[20:80, 20:180] = True
    lum = np.linspace(170, 50, 160).astype(np.uint8)  # lit on the left, in shade on the right
    photo[20:80, 20:180] = lum[None, :, None]
    new = np.full((200, 200, 3), 60, np.float32)  # the model's even, flat hair
    alpha = np.zeros((200, 200), np.float32)
    alpha[25:75, 30:170] = 1
    out = pb.finish_hair(new, photo, alpha, own)
    left, right = out[40:60, 35:60].mean(), out[40:60, 140:165].mean()
    assert left > right + 10  # brighter where the scene was lit
    assert np.array_equal(out[150:, :], new[150:, :])  # nothing outside the new hair changes
    assert out[40:60, 80:120, 0].std() > 1  # it has grain now


def test_without_the_users_own_hair_nothing_changes():
    new = np.full((100, 100, 3), 60, np.float32)
    alpha = np.ones((100, 100), np.float32)
    assert np.array_equal(pb.finish_hair(new, _scene(100, 100), alpha, np.zeros((100, 100), bool)), new)


def test_the_soft_edge_carries_the_hairs_colour_not_the_models_background():
    new = np.full((120, 120, 3), 240, np.float32)  # the model's pale background ...
    new[30:90, 30:90] = 40  # ... and its dark hair
    alpha = np.zeros((120, 120), np.float32)
    alpha[30:90, 30:90] = 1
    alpha[27:30, 30:90] = 0.5  # the soft edge above the hair, over the pale background
    out = pb.clean_edge(new, alpha)
    assert out[28, 40:80].mean() < 120  # dark like the hair, no pale rim
    assert np.array_equal(out[50:70, 50:70], new[50:70, 50:70])


def test_the_rim_is_trimmed_and_the_middle_kept():
    alpha = np.zeros((200, 200), np.float32)
    alpha[50:150, 50:150] = 1
    out = pb.trim_rim(alpha)
    assert out[100, 100] == 1 and out[50, 100] < 0.5 and (out <= alpha).all()


def test_the_old_hair_becomes_background_not_a_ghost_of_hair():
    h, w = 120, 120
    labels = np.zeros((h, w), np.uint8)
    labels[40:110, 40:80] = 1  # face
    labels[20:40, 30:90] = pb.HAIR  # hair on top
    labels[40:60, 20:40] = pb.HAIR  # hair at the side, next to the face
    photo = np.full((h, w, 3), 230, np.uint8)  # pale wall
    photo[labels == 1] = (190, 140, 120)
    photo[labels == pb.HAIR] = 30

    def fake_lama(rgb, mask):  # fills with the mean of what it can see: a head nearby pulls it darker
        out = rgb.copy()
        out[mask] = rgb[~mask].mean(axis=0).astype(np.uint8)
        return out

    plate = pb.rebuild_background(photo, labels, inpaint=fake_lama, max_side=4096)
    top = plate[20:30, 50:70].mean()
    assert top > 220  # far from the face: the wall itself (the person was hidden from the fill)
    assert (plate[labels == 1] == photo[labels == 1]).all()  # the face is never touched


def test_a_small_face_gets_a_notice_with_how_to_fix_it():
    from services.hairstyle.face_analysis import FaceFeatures, limits

    base = dict(forehead="average", jaw="average", chin="rounded", cheekbones="average", forehead_height="average",
                fringe=False, tilted=False, turned=False, hair_hidden=False)
    assert limits(FaceFeatures(**base, face_px=320)) == []
    notes = limits(FaceFeatures(**base, face_px=120))
    assert len(notes) == 1 and "closer selfie" in notes[0]
    assert limits(FaceFeatures(**base)) == []  # size unknown: no guess


def test_hair_over_the_clothes_is_noticed():
    labels = np.zeros((200, 200), np.uint8)
    labels[20:80, 60:140] = pb.HAIR
    labels[120:200, 40:160] = pb.CLOTH
    assert not pb.hair_over_clothes(labels)  # short hair, well above the clothes
    labels[80:150, 60:140] = pb.HAIR  # long hair falling onto the shirt
    assert pb.hair_over_clothes(labels)


def test_hair_tips_over_the_clothes_are_removed_too():
    labels = np.zeros((200, 200), np.uint8)
    labels[20:100, 60:140] = pb.HAIR
    labels[100:200, 40:160] = pb.CLOTH
    photo = np.zeros((200, 200, 3), np.uint8)
    photo[labels == pb.HAIR] = (230, 210, 170)  # blonde
    photo[labels == pb.CLOTH] = (200, 20, 30)  # red shirt
    photo[100:108, 70:90] = (228, 208, 168)  # blonde tips the parsing called shirt
    old = pb.old_hair(labels, photo)
    assert old[103, 80] and not old[150, 100]  # the tips go, the shirt stays


def test_a_clearly_turned_head_is_asked_for_a_straight_photo():
    """29 Nov 2026: the user's 3/4-view photo (turn 0.23) came out as a wig; good results were 0.02-0.09."""
    from services.hairstyle.face_analysis import MAX_HAIR_TURN, TURN

    assert TURN < MAX_HAIR_TURN < 0.228
    assert 0.087 < MAX_HAIR_TURN
