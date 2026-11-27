"""Optional, bounded scientific adapters; imports do not load scientific libraries."""

__all__ = ["audit_table", "paired_effect", "predictive_baseline"]


def audit_table(*args, **kwargs):
    from .tabular import audit_table as run

    return run(*args, **kwargs)


def paired_effect(*args, **kwargs):
    from .paired import paired_effect as run

    return run(*args, **kwargs)


def predictive_baseline(*args, **kwargs):
    from .prediction import predictive_baseline as run

    return run(*args, **kwargs)
