"""Human-readable summary generator for pipeline run configurations."""

from __future__ import annotations

from typing import Any

from datacraft.engine.config import PipelineConfig

_FS_METHOD_LABELS: dict[str, str] = {
    "hybrid": "Hybrid PSO",
    "standard": "Standard PSO",
    "rfe": "RFE",
}


def summarize_config(config_source: str | dict[str, Any] | PipelineConfig) -> str:
    """Return a concise single-line summary of a ``PipelineConfig``.

    Explicitly labels ``rfe`` as ``RFE`` (fixing the legacy mislabeling bug) and
    summarizes target, split, quality, outliers, encoding, scaling, feature
    selection, and target handling.
    """
    if isinstance(config_source, PipelineConfig):
        cfg = config_source
    elif isinstance(config_source, str):
        cfg = PipelineConfig.model_validate_json(config_source)
    else:
        cfg = PipelineConfig.model_validate(config_source)

    parts: list[str] = [
        f"Target: {cfg.target_column}",
        f"Split: {cfg.train_percent}/{100 - cfg.train_percent}"
        + (" stratified" if cfg.stratify else " unstratified"),
    ]

    quality_bits: list[str] = []
    active_missing = [col for col, mode in cfg.missing_values.items() if mode != "none"]
    if active_missing:
        quality_bits.append(f"missing={len(active_missing)}")
    if cfg.remove_duplicates:
        quality_bits.append("dedup")
    active_case = [col for col, mode in cfg.case_normalization.items() if mode != "none"]
    if active_case:
        quality_bits.append(f"case={len(active_case)}")
    if cfg.delete_columns:
        quality_bits.append(f"drop={len(cfg.delete_columns)}")
    if quality_bits:
        parts.append("Quality: " + ", ".join(quality_bits))

    outlier_bits: list[str] = []
    if cfg.outlier_iqr:
        outlier_bits.append(f"IQR({len(cfg.outlier_iqr)})")
    if cfg.outlier_zscore:
        outlier_bits.append(f"Z-score({len(cfg.outlier_zscore)})")
    if cfg.outlier_winsor:
        outlier_bits.append(f"Winsor({len(cfg.outlier_winsor)})")
    if outlier_bits:
        parts.append("Outliers: " + ", ".join(outlier_bits))

    enc_bits: list[str] = []
    if cfg.onehot_columns:
        enc_bits.append(f"onehot({len(cfg.onehot_columns)})")
    if cfg.label_encode_columns:
        enc_bits.append(f"label({len(cfg.label_encode_columns)})")
    if enc_bits:
        parts.append("Encoding: " + ", ".join(enc_bits))

    scale_bits: list[str] = []
    if cfg.minmax_columns:
        scale_bits.append(f"minmax({len(cfg.minmax_columns)})")
    if cfg.standard_columns:
        scale_bits.append(f"standard({len(cfg.standard_columns)})")
    if cfg.log_transform_columns:
        scale_bits.append(f"log({len(cfg.log_transform_columns)})")
    if scale_bits:
        parts.append("Scaling: " + ", ".join(scale_bits))

    fs = cfg.feature_selection
    if fs.enabled:
        label = _FS_METHOD_LABELS[fs.method]
        if fs.method == "rfe":
            parts.append(
                f"Selection: {label} (k={fs.target_count}, step={fs.rfe_step}, "
                f"est={fs.rfe_estimator})"
            )
        else:
            parts.append(
                f"Selection: {label} (k={fs.target_count}, p={fs.particles}, "
                f"iter={fs.iterations})"
            )

    if cfg.target_handling != "none":
        parts.append(f"Target handling: {cfg.target_handling}")

    return " | ".join(parts)
