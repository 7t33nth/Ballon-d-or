"""Тесты расчёта, загрузки данных и трофеев."""
import pandas as pd
import pytest
from scipy.stats import percentileofscore

from ballon import config, data, honours, model


def make_table(rows: dict[str, dict[str, float]]) -> pd.DataFrame:
    """Таблица «игрок за сезон» из ручных строк, пропуски - нули."""
    frame = pd.DataFrame(rows, dtype=float).T.reindex(columns=data.SCORING).fillna(0.0)
    frame.index.name = "player"
    return frame


def counts_frame(**values: float) -> pd.DataFrame:
    row = {name: 0.0 for name in data.COUNTS}
    row.update(values)
    return pd.DataFrame([row])


HAALAND_ROW = dict(
    minutes=900.0, goals=10.0, pen_goals=2.0, assists=5.0, shots=30.0, pens_taken=3.0,
    npxg=7.0, xa=4.0, chances_created=20.0, tackles=10.0, interceptions=5.0,
    recoveries=40.0, fouls=8.0, yellow=2.0, red=0.0,
)
EMPTY_ROW = {name: 0.0 for name in HAALAND_ROW}


def test_percentile_matches_scipy():
    pool = [3.0, 1.0, 2.0, 2.0, 4.0]
    values = [-1.0, 1.0, 2.0, 2.5, 3.0, 4.0, 5.0]
    expected = [percentileofscore(pool, value, kind="rank") for value in values]
    assert model.percentile(pool, values) == pytest.approx(expected)


def test_percentile_empty_pool():
    with pytest.raises(ValueError):
        model.percentile([], [1.0])


def test_value_scale_bounds():
    result = model.value_scale([0.0, 10.0], [-5.0, 0.0, 2.5, 10.0, 20.0])
    assert result == pytest.approx([0.0, 0.0, 25.0, 100.0, 100.0])


def test_value_scale_constant_pool():
    assert model.value_scale([5.0, 5.0, 5.0], [1.0, 5.0, 9.0]) == pytest.approx([50.0, 50.0, 50.0])


def test_metrics_counts_and_per90():
    table = make_table({"Haaland": HAALAND_ROW})
    result = model.metrics(table)
    # 900 минут: всё умножается на 0.1
    assert result.loc["Haaland", "npga_p90"] == pytest.approx(1.3)       # (8 голов без пенальти + 5 передач) * 0.1
    assert result.loc["Haaland", "xa_p90"] == pytest.approx(0.4)
    assert result.loc["Haaland", "chances_p90"] == pytest.approx(2.0)
    assert result.loc["Haaland", "conversion"] == pytest.approx(100 * 8 / 27)  # удары без пенальти: 27
    assert result.loc["Haaland", "overperformance"] == pytest.approx(1.0)
    assert result.loc["Haaland", "shots_p90"] == pytest.approx(2.7)
    assert result.loc["Haaland", "tackles_int_p90"] == pytest.approx(1.5)
    assert result.loc["Haaland", "recoveries_p90"] == pytest.approx(4.0)
    assert result.loc["Haaland", "discipline_p90"] == pytest.approx(1.4)  # (8 + 3*2 + 9*0) * 0.1


def test_metrics_zero_minutes():
    table = make_table({"Haaland": HAALAND_ROW, "Nobody": EMPTY_ROW})
    result = model.metrics(table)
    assert (result.loc["Nobody"].dropna() == 0).all()


def test_metrics_expected_goals():
    table = make_table({"Haaland": HAALAND_ROW})
    result = model.metrics(table, model.Options(expected_goals=True))
    assert result.loc["Haaland", "npga_p90"] == pytest.approx(1.1)  # (npxG 7 + xA 4) * 0.1
    assert result.loc["Haaland", "conversion"] == pytest.approx(100 * 7 / 27)
    assert result.loc["Haaland", "overperformance"] == pytest.approx(0.0)


def test_metrics_discipline_per_action():
    table = make_table({"Haaland": HAALAND_ROW, "Nobody": EMPTY_ROW})
    result = model.metrics(table, model.Options(discipline_per_action=True))
    # 14 нарушений на 15 действий, у второго игрока действий нет - делим на 1
    assert result.loc["Haaland", "discipline_p90"] == pytest.approx(14 / 15)
    assert result.loc["Nobody", "discipline_p90"] == pytest.approx(0.0)


def test_team_scores_leader_100():
    points = pd.Series({"a": 12.0, "b": 6.0, "c": 0.0})
    assert model.team_scores(points).to_dict() == pytest.approx({"a": 100.0, "b": 50.0, "c": 0.0})
    # шкала задаётся reference, а не самими очками
    reference = pd.Series({"a": 5.0, "b": 10.0})
    assert model.team_scores(pd.Series({"a": 5.0}), reference).iloc[0] == pytest.approx(50.0)


def test_team_scores_share():
    points = pd.Series({"a": 10.0, "b": 30.0, "c": 60.0})
    result = model.team_scores(points, share=True)
    assert result.sum() == pytest.approx(100.0)
    assert result.to_dict() == pytest.approx({"a": 10.0, "b": 30.0, "c": 60.0})


def test_team_scores_all_zero():
    points = pd.Series({"a": 0.0, "b": 0.0})
    assert (model.team_scores(points) == 0).all()
    assert (model.team_scores(points, share=True) == 0).all()


def test_normalize_weights_scales_to_100():
    assert model.normalize_weights(dict(model.WEIGHTS)).to_dict() == pytest.approx(model.WEIGHTS)
    custom = model.normalize_weights({"Result": 1.0, "Team": 3.0})
    assert custom.sum() == pytest.approx(100.0)
    assert custom["Result"] == pytest.approx(25.0)
    assert custom["Team"] == pytest.approx(75.0)
    assert custom["Creation"] == pytest.approx(0.0)


def test_normalize_weights_rejects():
    with pytest.raises(ValueError):
        model.normalize_weights({"Result": -1.0, "Team": 2.0})
    with pytest.raises(ValueError):
        model.normalize_weights({"Result": 0.0, "Team": 0.0})


def test_score_total_is_sum_of_blocks():
    blocks = pd.DataFrame(
        {"Result": [50.0], "Creation": [100.0], "Finishing": [0.0], "Volume": [80.0],
         "Defence": [20.0], "Possession": [10.0], "Team": [60.0], "FairPlay": [40.0]},
        index=["p"],
    )
    points = model.score(blocks)
    assert points.loc["p", "Result"] == pytest.approx(10.0)  # 50 * 20 / 100
    assert points.loc["p", "Total"] == pytest.approx(points.loc["p", model.BLOCKS].sum())


def test_score_all_blocks_100():
    blocks = pd.DataFrame([{block: 100.0 for block in model.BLOCKS}], index=["p"])
    assert model.score(blocks).loc["p", "Total"] == pytest.approx(100.0)


def test_major_weights_keep_proportions():
    weights = model.major_weights(stats=25.0, team=30.0, fairplay=20.0)
    for block in model.STAT_BLOCKS:
        assert weights[block] == pytest.approx(25.0 * model.WEIGHTS[block] / 60)
    assert weights["Team"] == pytest.approx(30.0)
    assert weights["FairPlay"] == pytest.approx(20.0)


def test_normalize_name():
    assert data.normalize_name("Kylian Mbappé") == "kylian mbappe"
    assert data.normalize_name("Ángel Di María") == "angel di maria"
    assert data.normalize_name("  Erling HAALAND ") == "erling haaland"
    assert data.normalize_name("Müller") == "muller"


@pytest.mark.parametrize("case", ["missing", "column", "empty"])
def test_read_csv_errors(tmp_path, case):
    if case == "missing":
        path = tmp_path / "none.csv"
    elif case == "column":
        path = tmp_path / "columns.csv"
        path.write_text("season,player\n2025-26,Haaland\n", encoding="utf-8")
    else:
        path = tmp_path / "empty.csv"
        path.write_text("season,honour\n2025-26,\n", encoding="utf-8")
    with pytest.raises(data.DataError):
        data.read_csv(path, ["season", "honour"])


def test_check_counts_negative():
    with pytest.raises(data.DataError):
        data.check_counts(counts_frame(minutes=-1.0), "appearances.csv")
    # корректные данные проходят без ошибки
    data.check_counts(counts_frame(goals=3.0, pen_goals=3.0), "appearances.csv")


def test_check_counts_pen_goals():
    with pytest.raises(data.DataError):
        data.check_counts(counts_frame(goals=2.0, pen_goals=3.0), "appearances.csv")


def test_find_player_prefers_more_minutes():
    table = pd.DataFrame(
        {"player": ["Lionel Messi", "Lionel Messi", "Cristiano Ronaldo"], "minutes": [1000, 2500, 2000]},
        index=["m1", "m2", "c1"],
    )
    assert data.find_player(table, "lionel mesSI") == "m2"
    assert data.find_player(table, "Cristiano Ronaldo") == "c1"


def test_find_player_absent():
    table = pd.DataFrame({"player": ["Lionel Messi"], "minutes": [1000]}, index=["m1"])
    assert data.find_player(table, "Pelé") is None


HONOUR_COLUMNS = ["season", "player", "honour", "competition", "tier", "source"]


def honours_frame() -> pd.DataFrame:
    rows = [
        ("2025-26", "Erling Haaland", "league_title", "Premier League", "main", "https://a"),
        ("2025-26", "Erling Haaland", "golden_shoe", "Europe", "main", "https://a"),
        ("2025-26", "Erling Haaland", "super_cup", "UEFA", "minor", "https://a"),
        ("2024-25", "Erling Haaland", "league_title", "Premier League", "main", "https://a"),
    ]
    return pd.DataFrame(rows, columns=HONOUR_COLUMNS)


def test_honours_points_main_and_minor():
    names = pd.Series(["Erling Haaland", "Nobody"], index=["h", "n"])
    main_only = honours.points(honours_frame(), "2025-26", names)
    assert main_only.to_dict() == pytest.approx({"h": 6.0, "n": 0.0})  # титул 3 + бутса 3
    with_minor = honours.points(honours_frame(), "2025-26", names, include_minor=True)
    assert with_minor["h"] == pytest.approx(7.0)


def test_honours_points_without_individual():
    names = pd.Series(["Erling Haaland", "Nobody"], index=["h", "n"])
    result = honours.points(honours_frame(), "2025-26", names, individual=False)
    assert result.to_dict() == pytest.approx({"h": 3.0, "n": 0.0})


def _write_honours(tmp_path, monkeypatch, rows: list[str]):
    text = "\n".join([",".join(HONOUR_COLUMNS), *rows]) + "\n"
    (tmp_path / "honours.csv").write_text(text, encoding="utf-8")
    monkeypatch.setattr(config, "MANUAL", tmp_path)
    return honours.load()


def test_honours_load_ok(tmp_path, monkeypatch):
    frame = _write_honours(tmp_path, monkeypatch, [
        "2025-26,Erling Haaland,league_title,Premier League,main,https://example.com/a",
        "2025-26,Erling Haaland,super_cup,UEFA,minor,https://example.com/b",
    ])
    assert list(frame["honour"]) == ["league_title", "super_cup"]


def test_honours_load_unknown(tmp_path, monkeypatch):
    with pytest.raises(data.DataError):
        _write_honours(tmp_path, monkeypatch, [
            "2025-26,Erling Haaland,ballon_dor,Europe,main,https://example.com/a",
        ])


def test_honours_load_wrong_tier(tmp_path, monkeypatch):
    with pytest.raises(data.DataError):
        _write_honours(tmp_path, monkeypatch, [
            "2025-26,Erling Haaland,league_title,Premier League,minor,https://example.com/a",
        ])


def test_honours_load_source_without_https(tmp_path, monkeypatch):
    with pytest.raises(data.DataError):
        _write_honours(tmp_path, monkeypatch, [
            "2025-26,Erling Haaland,league_title,Premier League,main,http://example.com/a",
        ])


def test_honours_load_duplicate(tmp_path, monkeypatch):
    row = "2025-26,Erling Haaland,league_title,Premier League,main,https://example.com/a"
    with pytest.raises(data.DataError):
        _write_honours(tmp_path, monkeypatch, [row, row])


def test_blend_scale_is_half_rank_half_size():
    pool = [0.0, 1.0, 10.0]
    mixed = (model.percentile(pool, [1.0]) + model.value_scale(pool, [1.0])) / 2
    assert model.blend_scale(pool, [1.0]) == pytest.approx(mixed)
