from lolboard import colors


def test_readable_lightens_dark_colors_only():
    assert colors.readable("#FA4D56") == "#FA4D56"
    assert colors._luminance(colors._rgb(colors.readable("#101020"))) >= colors.MIN_LUMINANCE


def test_distance_flags_similar_colors():
    assert colors._distance("#0072C3", "#1192e8") < colors.MIN_DISTANCE
    assert colors._distance("#FA4D56", "#0072C3") > colors.MIN_DISTANCE
