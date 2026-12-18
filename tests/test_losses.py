from __future__ import annotations

from dataclasses import asdict
from typing import Any

import pytest

torch = pytest.importorskip("torch")

from spinham_ml.training import (  # noqa: E402
    MultiTaskLoss,
    TargetScales,
    TrainingDataError,
    compute_ensemble_metrics,
    compute_physical_metrics,
)


def _batch() -> dict[str, Any]:
    nodes = 11
    graph = torch.tensor([0] * 10 + [1], dtype=torch.long)
    return {
        "record_id": ["many", "one"],
        "source": ["qpod", "jarvis_efg"],
        "host": ["diamond", "4h-sic"],
        "fidelity": ["high", "low"],
        "batch": graph,
        "mask_zfs": torch.tensor([True, True]),
        "zfs_D_matrix": torch.stack(
            (
                torch.diag(torch.tensor([2.0, -1.0, -1.0])),
                torch.diag(torch.tensor([4.0, -2.0, -2.0])),
            )
        ),
        "mask_hyperfine": torch.tensor([True, True]),
        "mask_hyperfine_atoms": torch.ones(nodes, dtype=torch.bool),
        "hyperfine_elec": torch.ones(nodes, 3, 3) * 2.0,
        "mask_hyperfine_eigenvalues": torch.tensor([False, False]),
        "mask_hyperfine_eigenvalues_atoms": torch.zeros(
            nodes, dtype=torch.bool
        ),
        "hyperfine_eigenvalues": torch.zeros(nodes, 3),
        "mask_efg": torch.tensor([True, True]),
        "mask_efg_atoms": torch.ones(nodes, dtype=torch.bool),
        "efg_V_matrix": torch.zeros(nodes, 3, 3),
        "mask_strain": torch.tensor([False, False]),
        "spin_strain_M": torch.zeros(2, 3, 3, 3, 3),
        "hyperfine_convention": ["physical", "nuclear_decoupled"],
        "zfs_D_matrix_low": torch.zeros(2, 3, 3),
        "hyperfine_elec_low": torch.zeros(nodes, 3, 3),
        "efg_V_matrix_low": torch.zeros(nodes, 3, 3),
        "available_zfs_low": torch.tensor([True, False]),
        "available_hyperfine_low": torch.tensor([True, True]),
        "available_efg_low": torch.tensor([False, False]),
    }


@pytest.mark.model
def test_scale_fit_and_round_trip_are_train_only() -> None:
    scales = TargetScales.fit(
        [_batch()], tasks=("zfs_D_matrix", "hyperfine_elec")
    )

    assert scales.values["zfs_D_matrix"] == pytest.approx((5 / 3) ** 0.5)
    assert scales.values["hyperfine_elec"] == pytest.approx(2.0)
    assert TargetScales.from_dict(scales.to_dict()) == scales
    with pytest.raises(TrainingDataError, match="train-only"):
        TargetScales.from_dict(
            {**asdict(scales), "source": "test"}
        )


@pytest.mark.model
@pytest.mark.parametrize("schema_version", (2.0, "2", True, None))
def test_scale_restore_requires_exact_present_version(
    schema_version: object,
) -> None:
    scales = TargetScales({"zfs_D_matrix": 1.0}).to_dict()
    if schema_version is None:
        del scales["schema_version"]
    else:
        scales["schema_version"] = schema_version

    with pytest.raises(TrainingDataError, match="expected 2"):
        TargetScales.from_dict(scales)


@pytest.mark.model
def test_masked_huber_balances_records_not_atom_count() -> None:
    batch = _batch()
    scales = TargetScales({"hyperfine_elec": 1.0})
    loss = MultiTaskLoss(scales, tasks=("hyperfine_elec",))
    predictions = {
        "hyperfine_elec": torch.zeros_like(batch["hyperfine_elec"])
    }
    predictions["hyperfine_elec"][:10] = 1.0
    predictions["hyperfine_elec"][10:] = 3.0

    result = loss.compute(predictions, batch)

    per_record = (0.5, 0.5)
    assert result.total.item() == pytest.approx(sum(per_record) / 2.0)
    assert result.records == {"hyperfine_elec": 2}


@pytest.mark.model
def test_invalid_masked_values_do_not_enter_loss_or_scale() -> None:
    batch = _batch()
    batch["mask_hyperfine_atoms"][:10] = False
    batch["hyperfine_elec"][:10] = torch.nan
    scales = TargetScales.fit([batch], tasks=("hyperfine_elec",))
    prediction = torch.full_like(
        batch["hyperfine_elec"], 2.0, requires_grad=True
    )

    value = MultiTaskLoss(scales, tasks=("hyperfine_elec",))(
        {"hyperfine_elec": prediction}, batch
    )

    assert torch.isfinite(value)
    assert value.item() == pytest.approx(0.0)
    value.backward()
    assert torch.isfinite(prediction.grad).all()


@pytest.mark.model
def test_missing_all_tasks_returns_differentiable_zero() -> None:
    batch = _batch()
    batch["mask_zfs"][:] = False
    scales = TargetScales({"zfs_D_matrix": 1.0})
    prediction = torch.nn.Parameter(torch.zeros(2, 3, 3))

    result = MultiTaskLoss(scales, tasks=("zfs_D_matrix",)).compute(
        {"zfs_D_matrix": prediction}, batch
    )
    result.total.backward()

    assert result.total.item() == 0.0
    assert result.tasks == {}
    assert prediction.grad is not None
    assert torch.count_nonzero(prediction.grad) == 0


@pytest.mark.model
def test_scale_fit_allows_tasks_absent_from_training_split() -> None:
    batch = _batch()
    batch["mask_strain"][:] = False

    scales = TargetScales.fit([batch], tasks=("spin_strain_M",))

    assert scales.values == {}


@pytest.mark.model
def test_residual_loss_requires_paired_prior_retention() -> None:
    batch = _batch()
    batch["available_zfs_low"][:] = True
    batch["zfs_D_matrix_low"] = batch["zfs_D_matrix"].clone()
    scales = TargetScales({"zfs_D_matrix": 1.0})
    loss = MultiTaskLoss(
        scales,
        tasks=("zfs_D_matrix",),
        residual_tasks=("zfs_D_matrix",),
    )

    result = loss.compute(
        {
            "zfs_D_matrix": batch["zfs_D_matrix_low"].clone(),
            "prior_keep": torch.tensor([True, False]),
        },
        batch,
    )

    assert result.total.item() == 0.0
    assert result.records == {"zfs_D_matrix": 2}


@pytest.mark.model
def test_loss_gradient_matches_finite_difference() -> None:
    target = _batch()
    target["mask_zfs"][1] = False
    scales = TargetScales({"zfs_D_matrix": 3.0})
    loss = MultiTaskLoss(scales, tasks=("zfs_D_matrix",))
    value = torch.tensor(0.3, dtype=torch.float64, requires_grad=True)
    prediction = {
        "zfs_D_matrix": torch.zeros(2, 3, 3, dtype=torch.float64) + value
    }
    derivative = torch.autograd.grad(
        loss(prediction, target), value
    )[0]
    epsilon = 1e-6
    high = loss(
        {
            "zfs_D_matrix": torch.zeros(
                2, 3, 3, dtype=torch.float64
            )
            + (value.detach() + epsilon)
        },
        target,
    )
    low = loss(
        {
            "zfs_D_matrix": torch.zeros(
                2, 3, 3, dtype=torch.float64
            )
            + (value.detach() - epsilon)
        },
        target,
    )

    assert derivative.item() == pytest.approx(
        ((high - low) / (2 * epsilon)).item(), rel=1e-4, abs=1e-7
    )


@pytest.mark.model
def test_physical_metrics_match_manual_d_e_and_groups() -> None:
    batch = _batch()
    batch["mask_zfs"][1] = False
    prediction = {
        "zfs_D_matrix": batch["zfs_D_matrix"].clone()
    }
    prediction["zfs_D_matrix"][0, 1, 1] += 0.3

    metrics = compute_physical_metrics(
        prediction,
        batch,
        tasks=("zfs_D_matrix",),
    )
    zfs = metrics["all"]["zfs_D_matrix"]

    assert zfs["D_mae"] == pytest.approx(0.15)
    assert zfs["E_mae"] == pytest.approx(0.15)
    assert zfs["frobenius_rmse"] == pytest.approx(0.3)
    qpod = next(
        group for group in metrics["groups"]["source"] if group.name == "qpod"
    )
    assert list(qpod.tasks) == ["zfs_D_matrix"]


@pytest.mark.model
def test_efg_metrics_explicitly_report_missing_q_scalar_metadata() -> None:
    batch = _batch()
    prediction = {"efg_V_matrix": batch["efg_V_matrix"].clone()}

    metrics = compute_physical_metrics(
        prediction, batch, tasks=("efg_V_matrix",)
    )

    assert (
        metrics["all"]["efg_V_matrix"]["Q_scalar_status"]
        == "unavailable_missing_quadrupole_moment_mb"
    )


@pytest.mark.model
def test_ensemble_metrics_report_calibration_not_only_variance() -> None:
    batch = _batch()
    batch["mask_zfs"][1] = False
    target = batch["zfs_D_matrix"]
    predictions = [
        {"zfs_D_matrix": target + offset}
        for offset in (-0.2, 0.0, 0.2)
    ]

    result = compute_ensemble_metrics(
        predictions, batch, task="zfs_D_matrix", confidence=0.9
    )

    assert result.mae == pytest.approx(0.0)
    assert result.variance.shape == target.shape
    assert result.negative_log_likelihood < float("inf")
    assert 0.0 <= result.coverage <= 1.0
    assert result.calibration_error == pytest.approx(
        abs(result.coverage - 0.9)
    )


@pytest.mark.model
def test_auxiliary_eigenvalues_require_matching_convention() -> None:
    batch = _batch()
    batch["mask_hyperfine_eigenvalues"][:] = True
    batch["mask_hyperfine_eigenvalues_atoms"][:] = True
    scales = TargetScales({"hyperfine_eigenvalues": 1.0})
    prediction = {"hyperfine_eigenvalues": torch.zeros(11, 3)}

    result = MultiTaskLoss(
        scales, tasks=("hyperfine_eigenvalues",)
    ).compute(prediction, batch)

    assert result.records == {"hyperfine_eigenvalues": 1}


@pytest.mark.model
def test_zfs_ss_is_masked_when_absent_and_supports_residual_prior() -> None:
    batch = _batch()
    batch["zfs_D_ss"] = batch["zfs_D_matrix"].clone() * 0.5
    batch["mask_zfs_ss"] = torch.tensor([False, False])
    batch["zfs_D_ss_low"] = batch["zfs_D_ss"].clone()
    batch["available_zfs_ss_low"] = torch.tensor([True, True])
    scales = TargetScales({"zfs_D_ss": 1.0})
    loss = MultiTaskLoss(scales, tasks=("zfs_D_ss",))

    absent = loss.compute({"zfs_D_ss": torch.ones(2, 3, 3) * 9.0}, batch)
    assert absent.total.item() == 0.0
    assert absent.records == {}

    batch["mask_zfs_ss"] = torch.tensor([True, True])
    residual = MultiTaskLoss(
        scales, tasks=("zfs_D_ss",), residual_tasks=("zfs_D_ss",)
    )
    result = residual.compute(
        {
            "zfs_D_ss": batch["zfs_D_ss_low"].clone(),
            "prior_keep": torch.tensor([True, True]),
        },
        batch,
    )
    assert result.total.item() == 0.0
    assert result.records == {"zfs_D_ss": 2}


@pytest.mark.model
def test_default_loss_and_scale_tasks_include_zfs_d_ss() -> None:
    batch = _batch()
    batch["zfs_D_ss"] = batch["zfs_D_matrix"].clone() * 0.5
    batch["mask_zfs_ss"] = torch.tensor([True, True])
    batch["mask_strain"] = torch.tensor([False, False])
    scales = TargetScales.fit([batch], tasks=("zfs_D_matrix", "zfs_D_ss"))
    assert "zfs_D_ss" in scales.values
    assert "zfs_D_ss" in MultiTaskLoss(None).tasks
    import inspect

    default = inspect.signature(TargetScales.fit).parameters["tasks"].default
    assert "zfs_D_ss" in default


@pytest.mark.model
def test_zfs_ss_scalar_metrics_use_distinct_keys() -> None:
    batch = _batch()
    batch["zfs_D_ss"] = batch["zfs_D_matrix"].clone() * 0.5
    batch["mask_zfs_ss"] = torch.tensor([True, True])
    prediction = {"zfs_D_ss": batch["zfs_D_ss"].clone()}
    prediction["zfs_D_ss"][0, 1, 1] += 0.3
    metrics = compute_physical_metrics(prediction, batch, tasks=("zfs_D_ss",))
    entry = metrics["all"]["zfs_D_ss"]
    assert "D_SS_mae" in entry and "E_SS_rmse" in entry
    assert "D_mae" not in entry and "E_mae" not in entry
