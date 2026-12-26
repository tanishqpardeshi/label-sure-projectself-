from sqlalchemy import select

from . import core
from .models import Analysis, ReviewFlag


def summary(a):
    return {
        **{
            k: getattr(a, k)
            for k in [
                "id",
                "owner_id",
                "assigned_id",
                "kind",
                "name",
                "context",
                "created_at",
                "updated_at",
                "status",
                "error",
                "stage",
                "version",
                "outcome",
                "needs_review",
                "parent_id",
            ]
        },
        "images": [],
        "snapshot": None,
        "flags": [],
        "children": [],
    }


def detail(s, a):
    s.flush()
    d = summary(a)
    d["snapshot"] = a.snapshot
    if a.snapshot:
        from .compliance import enrich_snapshot_explainability

        d["explainability"] = enrich_snapshot_explainability(a.snapshot)
    else:
        d["explainability"] = None
    d["images"] = (
        a.snapshot["images"]
        if a.snapshot
        else [core.image_data(i) for i in core.assets(s, a)]
    )
    d["flags"] = [
        dict(
            f.data,
            id=f.id,
            created_at=f.created_at,
            status=f.status,
            revision_id=f.revision_id,
            decided_at=f.decided_at,
        )
        for f in s.scalars(select(ReviewFlag).filter_by(analysis_id=a.id))
    ]
    d["children"] = [
        dict(id=c.id, name=c.name)
        for c in s.scalars(
            select(Analysis).filter_by(
                parent_id=a.id, owner_id=a.owner_id, assigned_id=a.assigned_id
            )
        )
    ]
    return d
