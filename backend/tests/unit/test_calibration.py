import pytest

from basira.domain.calibration import DistanceCorrection, Measure, fit_correction


def measures(scale: float, offset_m: float, *real_m: float) -> list[Measure]:
    """What a camera with this fault would measure."""
    return [Measure(real_m=real, measured_m=(real - offset_m) / scale) for real in real_m]


def test_correction_is_a_straight_line() -> None:
    assert DistanceCorrection(scale=2.0, offset_m=0.5).apply(3.0) == 6.5


def test_corrected_distance_is_never_negative() -> None:
    assert DistanceCorrection(scale=1.0, offset_m=-1.0).apply(0.5) == 0.0


@pytest.mark.parametrize(("scale", "offset_m"), [(1.0, 0.0), (0.5, 0.3), (1.8, -0.4)])
def test_fit_finds_the_fault_of_the_camera(scale: float, offset_m: float) -> None:
    correction = fit_correction(measures(scale, offset_m, 1, 2, 3, 5, 8))

    assert correction.scale == pytest.approx(scale)
    assert correction.offset_m == pytest.approx(offset_m)


def test_fit_cares_about_the_error_in_percent() -> None:
    """One meter wrong at 8 m matters much less than one meter wrong at 1 m."""
    points = measures(1.0, 0.0, 1, 2, 3, 5)
    points.append(Measure(real_m=8.0, measured_m=10.0))

    correction = fit_correction(points)

    assert correction.apply(1.0) == pytest.approx(1.0, abs=0.1)


def test_fit_needs_three_different_distances() -> None:
    with pytest.raises(ValueError, match="three"):
        fit_correction(measures(1.0, 0.0, 1, 1, 5, 5))


def test_fit_refuses_measures_that_do_not_grow_with_the_distance() -> None:
    with pytest.raises(ValueError, match="grow"):
        fit_correction([Measure(1.0, 5.0), Measure(3.0, 3.0), Measure(5.0, 1.0)])


def test_fit_refuses_measures_that_are_all_equal() -> None:
    with pytest.raises(ValueError, match="grow"):
        fit_correction([Measure(1.0, 4.0), Measure(3.0, 4.0), Measure(5.0, 4.0)])


@pytest.mark.parametrize(("real_m", "measured_m"), [(0.0, 1.0), (-1.0, 1.0), (1.0, -1.0)])
def test_impossible_measures_are_refused(real_m: float, measured_m: float) -> None:
    with pytest.raises(ValueError, match="measure"):
        Measure(real_m=real_m, measured_m=measured_m)


def test_error_is_a_share_of_the_real_distance() -> None:
    assert Measure(real_m=4.0, measured_m=5.0).relative_error == pytest.approx(0.25)
    assert Measure(real_m=4.0, measured_m=3.0).relative_error == pytest.approx(-0.25)
