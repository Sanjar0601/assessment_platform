"""
Tests for the scoring module (backend/app/services/scoring.py).
Written first, before the implementation.
All formulas come from SPEC.md section 5.
"""
import pytest

from app.services.scoring import (
    apply_retake_cap,
    compute_assessment_score,
    score_limited,
    score_unlimited,
)


# ---------------------------------------------------------------------------
# score_limited — algorithm
# ---------------------------------------------------------------------------

class TestScoreLimitedAlgorithm:
    """N=5 examples from SPEC.md."""

    def test_attempt1_partial(self):
        # N=5, attempt 1: 3/5 tests => value = max(0, 3/5*100 - 0*100/5) = 60
        results = [{"passed": 3, "total": 5, "attempt_num": 1}]
        assert score_limited(results, N=5, task_type="algorithm") == pytest.approx(60.0)

    def test_attempt2_lower(self):
        # Attempt 2 with 2/5 => value = max(0, 2/5*100 - 1*100/5) = max(0, 40-20) = 20
        # score stays at max(60, 20) = 60
        results = [
            {"passed": 3, "total": 5, "attempt_num": 1},
            {"passed": 2, "total": 5, "attempt_num": 2},
        ]
        assert score_limited(results, N=5, task_type="algorithm") == pytest.approx(60.0)

    def test_attempt2_full_beats_attempt1(self):
        # Attempt 2 with 5/5 => value = max(0, 5/5*100 - 1*100/5) = 100-20 = 80
        # score becomes max(60, 80) = 80
        results = [
            {"passed": 3, "total": 5, "attempt_num": 1},
            {"passed": 5, "total": 5, "attempt_num": 2},
        ]
        assert score_limited(results, N=5, task_type="algorithm") == pytest.approx(80.0)

    def test_full_pass_attempt1(self):
        # N=1, attempt 1: 5/5 => 100
        results = [{"passed": 5, "total": 5, "attempt_num": 1}]
        assert score_limited(results, N=1, task_type="algorithm") == pytest.approx(100.0)

    def test_floor_at_zero(self):
        # N=5, attempt 5: 0/5 => max(0, 0 - 4*20) = max(0, -80) = 0
        results = [{"passed": 0, "total": 5, "attempt_num": 5}]
        assert score_limited(results, N=5, task_type="algorithm") == pytest.approx(0.0)

    def test_last_attempt_partial(self):
        # N=5, attempt 5: 2/5 => max(0, 40 - 80) = 0
        results = [{"passed": 2, "total": 5, "attempt_num": 5}]
        assert score_limited(results, N=5, task_type="algorithm") == pytest.approx(0.0)

    def test_no_attempts(self):
        assert score_limited([], N=5, task_type="algorithm") == pytest.approx(0.0)

    def test_best_of_multiple(self):
        # N=3, attempts: 1=1/3, 2=2/3, 3=3/3
        # values: max(0,33.33-0)=33.33, max(0,66.67-33.33)=33.33, max(0,100-66.67)=33.33
        results = [
            {"passed": 1, "total": 3, "attempt_num": 1},
            {"passed": 2, "total": 3, "attempt_num": 2},
            {"passed": 3, "total": 3, "attempt_num": 3},
        ]
        score = score_limited(results, N=3, task_type="algorithm")
        assert score == pytest.approx(100 / 3, rel=1e-5)

    def test_n1_full_pass(self):
        # N=1, attempt 1: 5/5 => 100
        results = [{"passed": 5, "total": 5, "attempt_num": 1}]
        assert score_limited(results, N=1, task_type="algorithm") == pytest.approx(100.0)

    def test_n1_zero_pass(self):
        results = [{"passed": 0, "total": 5, "attempt_num": 1}]
        assert score_limited(results, N=1, task_type="algorithm") == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# score_limited — theoretical
# ---------------------------------------------------------------------------

class TestScoreLimitedTheoretical:

    def test_pass_on_first_attempt(self):
        # N=5, attempt 1: 100 - 0*100/5 = 100
        results = [{"passed": 1, "total": 1, "attempt_num": 1}]
        assert score_limited(results, N=5, task_type="theoretical") == pytest.approx(100.0)

    def test_pass_on_second_attempt(self):
        # N=5, attempt 2: 100 - 1*100/5 = 80
        results = [
            {"passed": 0, "total": 1, "attempt_num": 1},
            {"passed": 1, "total": 1, "attempt_num": 2},
        ]
        assert score_limited(results, N=5, task_type="theoretical") == pytest.approx(80.0)

    def test_pass_on_last_attempt(self):
        # N=5, attempt 5: 100 - 4*100/5 = 100-80 = 20
        results = [
            {"passed": 0, "total": 1, "attempt_num": k}
            for k in range(1, 5)
        ] + [{"passed": 1, "total": 1, "attempt_num": 5}]
        assert score_limited(results, N=5, task_type="theoretical") == pytest.approx(20.0)

    def test_never_passed(self):
        results = [
            {"passed": 0, "total": 1, "attempt_num": k} for k in range(1, 6)
        ]
        assert score_limited(results, N=5, task_type="theoretical") == pytest.approx(0.0)

    def test_no_attempts(self):
        assert score_limited([], N=5, task_type="theoretical") == pytest.approx(0.0)

    def test_floor_at_zero(self):
        # N=1, attempt 1 fails; score 0 (never passed)
        results = [{"passed": 0, "total": 1, "attempt_num": 1}]
        assert score_limited(results, N=1, task_type="theoretical") == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# score_unlimited — time bands
# ---------------------------------------------------------------------------

class TestScoreUnlimited:
    TIME_BANDS = {"best": 5.0, "average": 10.0, "worst": 20.0}

    # Algorithm tests
    def test_band_at_best_boundary(self):
        # T == best -> band=100, all tests passed
        results = [{"passed": 5, "total": 5, "t_minutes": 5.0}]
        score = score_unlimited(results, self.TIME_BANDS, task_type="algorithm")
        assert score == pytest.approx(100.0)

    def test_band_before_best(self):
        # T < best -> band=100
        results = [{"passed": 5, "total": 5, "t_minutes": 2.0}]
        score = score_unlimited(results, self.TIME_BANDS, task_type="algorithm")
        assert score == pytest.approx(100.0)

    def test_band_between_best_and_average(self):
        # T = 7.5 (midpoint between 5 and 10) -> linear 100..80 => 90
        results = [{"passed": 5, "total": 5, "t_minutes": 7.5}]
        score = score_unlimited(results, self.TIME_BANDS, task_type="algorithm")
        assert score == pytest.approx(90.0)

    def test_band_at_average_boundary(self):
        # T == average -> band=80
        results = [{"passed": 5, "total": 5, "t_minutes": 10.0}]
        score = score_unlimited(results, self.TIME_BANDS, task_type="algorithm")
        assert score == pytest.approx(80.0)

    def test_band_between_average_and_worst(self):
        # T = 15 (midpoint between 10 and 20) -> linear 80..60 => 70
        results = [{"passed": 5, "total": 5, "t_minutes": 15.0}]
        score = score_unlimited(results, self.TIME_BANDS, task_type="algorithm")
        assert score == pytest.approx(70.0)

    def test_band_at_worst_boundary(self):
        # T == worst -> band=60
        results = [{"passed": 5, "total": 5, "t_minutes": 20.0}]
        score = score_unlimited(results, self.TIME_BANDS, task_type="algorithm")
        assert score == pytest.approx(60.0)

    def test_band_over_worst(self):
        # T > worst -> band=40
        results = [{"passed": 5, "total": 5, "t_minutes": 30.0}]
        score = score_unlimited(results, self.TIME_BANDS, task_type="algorithm")
        assert score == pytest.approx(40.0)

    def test_partial_pass_with_band(self):
        # band=100, 3/5 passed -> 100 * 3/5 = 60
        results = [{"passed": 3, "total": 5, "t_minutes": 2.0}]
        score = score_unlimited(results, self.TIME_BANDS, task_type="algorithm")
        assert score == pytest.approx(60.0)

    def test_best_of_multiple_submissions(self):
        # Two subs: band=100,3/5=60 and band=80,5/5=80 => best=80
        results = [
            {"passed": 3, "total": 5, "t_minutes": 2.0},
            {"passed": 5, "total": 5, "t_minutes": 10.0},
        ]
        score = score_unlimited(results, self.TIME_BANDS, task_type="algorithm")
        assert score == pytest.approx(80.0)

    def test_no_submissions(self):
        score = score_unlimited([], self.TIME_BANDS, task_type="algorithm")
        assert score == pytest.approx(0.0)

    # Theoretical tests
    def test_theoretical_pass_at_best(self):
        results = [{"passed": 1, "total": 1, "t_minutes": 3.0}]
        score = score_unlimited(results, self.TIME_BANDS, task_type="theoretical")
        assert score == pytest.approx(100.0)

    def test_theoretical_pass_at_average(self):
        results = [{"passed": 1, "total": 1, "t_minutes": 10.0}]
        score = score_unlimited(results, self.TIME_BANDS, task_type="theoretical")
        assert score == pytest.approx(80.0)

    def test_theoretical_never_passed(self):
        results = [{"passed": 0, "total": 1, "t_minutes": 2.0}]
        score = score_unlimited(results, self.TIME_BANDS, task_type="theoretical")
        assert score == pytest.approx(0.0)

    def test_theoretical_no_submissions(self):
        score = score_unlimited([], self.TIME_BANDS, task_type="theoretical")
        assert score == pytest.approx(0.0)

    def test_theoretical_best_of_multiple_passes(self):
        # Two passing submissions: t=15 (band=70) and t=5 (band=100)
        # Score = best of [70, 100] = 100
        results = [
            {"passed": 0, "total": 1, "t_minutes": 2.0},
            {"passed": 1, "total": 1, "t_minutes": 15.0},
            {"passed": 1, "total": 1, "t_minutes": 5.0},
        ]
        score = score_unlimited(results, self.TIME_BANDS, task_type="theoretical")
        assert score == pytest.approx(100.0)  # best of passing submissions

    def test_theoretical_first_pass_only(self):
        # Only first passing submission counts for scoring when subsequent fail
        # t=15 passes (band=70), t=2 fails => score = 70
        results = [
            {"passed": 0, "total": 1, "t_minutes": 2.0},
            {"passed": 1, "total": 1, "t_minutes": 15.0},
        ]
        score = score_unlimited(results, self.TIME_BANDS, task_type="theoretical")
        assert score == pytest.approx(70.0)


# ---------------------------------------------------------------------------
# compute_assessment_score
# ---------------------------------------------------------------------------

class TestComputeAssessmentScore:

    def test_plain_average(self):
        assert compute_assessment_score([80.0, 60.0, 40.0]) == pytest.approx(60.0)

    def test_unattempted_counts_as_zero(self):
        # 3 tasks: 90, 0 (unattempted), 60 => avg = 50
        assert compute_assessment_score([90.0, 0.0, 60.0]) == pytest.approx(50.0)

    def test_all_zero(self):
        assert compute_assessment_score([0.0, 0.0, 0.0]) == pytest.approx(0.0)

    def test_single_task(self):
        assert compute_assessment_score([75.0]) == pytest.approx(75.0)

    def test_empty_list(self):
        assert compute_assessment_score([]) == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# apply_retake_cap
# ---------------------------------------------------------------------------

class TestRetakeCap:

    def test_above_cap(self):
        assert apply_retake_cap(85.0) == pytest.approx(70.0)

    def test_at_cap(self):
        assert apply_retake_cap(70.0) == pytest.approx(70.0)

    def test_below_cap(self):
        assert apply_retake_cap(55.0) == pytest.approx(55.0)

    def test_zero(self):
        assert apply_retake_cap(0.0) == pytest.approx(0.0)

    def test_hundred(self):
        assert apply_retake_cap(100.0) == pytest.approx(70.0)
