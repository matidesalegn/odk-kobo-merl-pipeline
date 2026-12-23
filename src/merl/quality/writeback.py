"""Send the check results back to the server, so supervisors see them next to the record.

On ODK Central a flagged submission gets the review state hasIssues and one comment that names the
checks. A record is written once per set of flags: running this again does nothing until flags change.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from merl import store
from merl.config import FORM_ID
from merl.quality.hfc import rules

PREFIX = "HFC"


def comment(flags: list[tuple[str, str]]) -> str:
    labels = {k: v["label"] for k, v in rules()["checks"].items()}
    lines = [f"{labels[check]} ({check}): {detail}." for check, detail in flags]
    return f"{PREFIX}: {len(flags)} check{'s' if len(flags) != 1 else ''} failed. " + " ".join(lines)


def pending(con, source: str) -> list[tuple[str, str, list[tuple[str, str]]]]:
    rows = con.execute(
        "select f.instance_id, f.check_name, f.detail from quality.hfc_flags f "
        "join silver.submissions s using (source, instance_id) "
        "where f.source = ? and s.deleted_at is null order by 1, 2", [source]
    ).fetchall()
    grouped: dict[str, list[tuple[str, str]]] = {}
    for instance_id, check, detail in rows:
        grouped.setdefault(instance_id, []).append((check, detail))
    done = dict(con.execute("select instance_id, flags_hash from ops.writebacks where source = ?", [source]).fetchall())
    return [
        (i, store.digest(flags), flags) for i, flags in grouped.items() if done.get(i) != store.digest(flags)
    ]


def run(source: str, send: Callable[[str, str], None]) -> int:
    """`send(instance_id, message)` does the server call for one record."""
    with store.connect() as con:
        todo = pending(con, source)
        for instance_id, flags_hash, flags in todo:
            send(instance_id, comment(flags))
            store.upsert(
                con, "ops.writebacks", ["source", "instance_id"],
                [{"source": source, "instance_id": instance_id, "flags_hash": flags_hash,
                  "written_at": datetime.now(UTC)}],
            )
    return len(todo)


def central_sender(client) -> Callable[[str, str], None]:
    def send(instance_id: str, message: str) -> None:
        client.submissions.add_comment(instance_id=instance_id, comment=message, form_id=FORM_ID)
        client.submissions.review(instance_id=instance_id, review_state="hasIssues", form_id=FORM_ID)

    return send


def retraining_list(client) -> list[str]:
    """Close the loop: read back from Central which enumerators have many records with issues.

    This uses only what a supervisor sees on the server, the review state and the HFC comment.
    """
    base = f"/projects/{client.project_id}/forms/{FORM_ID}"
    params = {"$select": "__id,__system,visit/enumerator_id"}
    issues: dict[str, int] = {}
    totals: dict[str, int] = {}
    url, body = f"{base}.svc/Submissions", None
    while body is None or "@odata.nextLink" in body:
        if body is not None:
            url, params = f"{base}.svc/Submissions?" + body["@odata.nextLink"].split("?", 1)[1], None
        body = client.get(url, params=params).json()
        for row in body["value"]:
            who = row["visit"]["enumerator_id"]
            totals[who] = totals.get(who, 0) + 1
            if row["__system"]["reviewState"] == "hasIssues":
                notes = client.submissions.list_comments(instance_id=row["__id"], form_id=FORM_ID)
                issues[who] = issues.get(who, 0) + any(n.body.startswith(PREFIX) for n in notes)
    limit = rules()["retraining_flag_rate"]
    return sorted(w for w, n in totals.items() if issues.get(w, 0) / n >= limit)
