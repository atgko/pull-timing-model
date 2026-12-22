"""Tests on simulated and hand-made data."""

import numpy as np
import polars as pl
import pytest

from pull_timing import brill, multinomial, reproduce

TRUE = np.array([[-1.0, -2.0], [0.02, 0.03], [0.5, -0.4]])
WEIGHTS = np.array([0, 0.69, 0.72, 0.87, 1.217, 1.529, 1.94])


def simulate(rows=60_000, seed=1):
    rng = np.random.default_rng(seed)
    design = np.column_stack([np.ones(rows), rng.integers(1, 28, rows), rng.normal(size=rows)])
    cumulative = multinomial.probabilities(design, TRUE).cumsum(axis=1)
    return design, (rng.random((rows, 1)) > cumulative).sum(axis=1)


def test_fit_recovers_known_coefficients():
    design, outcome = simulate()
    fitted = multinomial.fit(design, outcome, np.ones(TRUE.shape))
    errors = np.sqrt(np.diag(fitted.covariance)).reshape(2, 3).T
    assert (np.abs(fitted.coefficients - TRUE) < 4 * errors).all()


def test_weights_match_repeated_rows():
    design, outcome = simulate(500)
    copies = np.random.default_rng(2).integers(0, 4, 500)
    precision = np.ones(TRUE.shape)
    weighted = multinomial.fit(design, outcome, precision, copies.astype(float))
    repeated = multinomial.fit(
        np.repeat(design, copies, axis=0), np.repeat(outcome, copies), precision
    )
    np.testing.assert_allclose(weighted.coefficients, repeated.coefficients, atol=1e-6)


def test_sample_matches_fit_without_constraint():
    fitted = multinomial.Fit(np.array([[0.0, 1.0]]), np.diag([1.0, 0.25]))
    draws = multinomial.sample(fitted, 40_000, np.random.default_rng(3))
    assert draws.mean(axis=0) == pytest.approx(fitted.coefficients, abs=0.03)
    assert draws.var(axis=0) == pytest.approx(np.array([[1.0, 0.25]]), rel=0.05)


def test_constrained_sample_matches_rejection_sampling():
    root = np.random.default_rng(6).normal(size=(4, 4))
    covariance = root @ root.T + np.eye(4)
    # Two features by two outcomes. Entries 0 and 2 are the constrained feature.
    center = np.array([-1.0, 0.5, -0.5, 0.2])
    fitted = multinomial.Fit(center.reshape(2, 2).T, covariance)
    ours = multinomial.sample(fitted, 8_000, np.random.default_rng(7), positive_feature=0)
    ours = ours.transpose(0, 2, 1).reshape(-1, 4)
    plain = np.random.default_rng(8).multivariate_normal(center, covariance, 400_000)
    expected = plain[(plain[:, 0] > 0) & (plain[:, 2] > 0)]
    assert ours[:, [0, 2]].min() > 0
    np.testing.assert_allclose(ours.mean(axis=0), expected.mean(axis=0), atol=0.12)
    np.testing.assert_allclose(ours.std(axis=0), expected.std(axis=0), rtol=0.06)


def test_constrained_sample_works_far_from_the_fit():
    fitted = multinomial.Fit(np.array([[-8.0]]), np.eye(1))
    draws = multinomial.sample(fitted, 2_000, np.random.default_rng(4), positive_feature=0)
    assert draws.min() > 0
    assert draws.mean() == pytest.approx(0.1212, abs=0.015)


def appearances(outcomes, year=2017, player="b1", first_row=0):
    return pl.DataFrame(
        {
            "row_idx": range(first_row, first_row + len(outcomes)),
            "YEAR": year,
            "DATE": f"{year}-05-01",
            "BAT_ID": player,
            "EVENT_WOBA_19": outcomes,
        }
    )


@pytest.mark.parametrize("strict", [True, False])
def test_quality_starts_at_last_season_and_moves(strict):
    frame = pl.concat([appearances([0.2, 0.4], 2016), appearances([0.0, 2.0], 2017, first_row=2)])
    rated = brill.add_quality(frame, "BAT_ID", "quality", strict=strict).sort("row_idx")
    first, second = rated["quality"].to_list()[2:]
    assert first == pytest.approx(0.3)
    seen = 0.0 if strict else 1.0  # the published version averages in the current outcome
    assert second == pytest.approx((seen * 4 + 0.3 * 400) / 404)


def test_newcomer_starts_at_typical_player():
    frame = pl.concat(
        [
            appearances([0.3], 2016, "old"),
            appearances([0.5], 2017, "old", 1),
            appearances([1.0], 2017, "new", 2),
        ]
    )
    rated = brill.add_quality(frame, "BAT_ID", "quality", strict=True)
    assert rated.filter(BAT_ID="new", YEAR=2017)["quality"].item() == pytest.approx(0.3)


def make_season(games=60, batters=27, seed=5):
    rng = np.random.default_rng(seed)
    number = np.tile(np.arange(1, batters + 1), games)
    game = np.repeat(np.arange(games), batters)
    size = number.size
    return pl.DataFrame(
        {
            "row_idx": np.arange(size),
            "YEAR": 2017,
            "DATE": "2017-05-01",
            "GAME_ID": [f"g{g}" for g in game],
            "PIT_ID": [f"p{g % 10}" for g in game],
            "BAT_ID": [f"b{n % 9}" for n in number],
            "BAT_HOME_IND": game % 2,
            "BATTER_SEQ_NUM": number,
            "ORDER_CT": (number - 1) // 9 + 1,
            "HAND_MATCH": [None if n == 5 else bool(n % 2) for n in number],
            "EVENT_WOBA_19": rng.choice(
                WEIGHTS, size, p=[0.66, 0.08, 0.02, 0.15, 0.05, 0.01, 0.03]
            ),
            "batter_quality": 0.3 + 0.01 * (number % 4),
            "pitcher_quality": 0.3 + 0.01 * (game % 5),
        }
    )


def test_season_drops_short_starts_and_pitchers_batting():
    full, short = make_season(1), make_season(1, batters=17).with_columns(GAME_ID=pl.lit("short"))
    pitcher_batting = full.head(1).with_columns(BAT_ID=pl.lit("p0"))
    kept = brill.long_starts(
        brill.eligible_appearances(pl.concat([full, short, pitcher_batting]), 2017)
    )
    assert kept.height == 27
    assert set(kept["GAME_ID"]) == {"g0"}


def test_missing_hand_counts_as_half():
    design = brill.design_matrix(make_season(1))
    assert design[4, brill.FEATURES.index("same_hand")] == 0.5
    assert design.shape == (27, len(brill.FEATURES))


def test_penalty_is_zero_without_decline_and_positive_with_it():
    flat = np.zeros((len(brill.FEATURES), 6))
    np.testing.assert_allclose(brill.penalties(flat, WEIGHTS), 0, atol=1e-9)
    declining = flat.copy()
    declining[brill.SLOPE] = 0.01
    assert (brill.penalties(declining, WEIGHTS) > 0).all()


def test_reproduce_command_converts_and_reports(tmp_path, monkeypatch, capsys):
    season = make_season()
    monkeypatch.setattr(reproduce, "data_dir", lambda: tmp_path)
    source = tmp_path / reproduce.CSV
    source.parent.mkdir(parents=True)
    flags = [
        pl.col(name).cast(pl.String).str.to_uppercase().fill_null("NA")
        for name in ("HAND_MATCH", "SP_IND", "WOBA_APP")
    ]
    pl.concat([season.with_columns(YEAR=pl.lit(2016, pl.Int32)), season]).with_columns(
        SP_IND=True, WOBA_APP=True
    ).with_columns(flags).write_csv(source)
    full = brill.reproduce
    monkeypatch.setattr(brill, "reproduce", lambda s: full(s, draws=50, resamples=3))
    assert reproduce.main() in (0, 1)
    assert "starts: 60 (paper 4,860)" in capsys.readouterr().out
    converted = pl.read_parquet(tmp_path / reproduce.SOURCE)
    assert converted["HAND_MATCH"].null_count() == season["HAND_MATCH"].null_count() * 2


def test_hessian_matches_numerical_gradient_change():
    rng = np.random.default_rng(9)
    design, precision = rng.normal(size=(200, 3)), np.ones((3, 2))
    outcome = rng.integers(0, 3, 200)
    fitted = multinomial.fit(design, outcome, precision)

    def gradient(flat):
        coefficients = flat.reshape(2, 3).T
        probs = multinomial.probabilities(design, coefficients)
        residual = probs[:, 1:] - np.eye(3)[outcome][:, 1:]
        return (design.T @ residual + precision * coefficients).T.ravel()

    at, step = fitted.coefficients.T.ravel(), 1e-5
    numeric = np.array(
        [(gradient(at + step * e) - gradient(at - step * e)) / (2 * step) for e in np.eye(6)]
    )
    np.testing.assert_allclose(np.linalg.inv(fitted.covariance), numeric, rtol=1e-5, atol=1e-5)
