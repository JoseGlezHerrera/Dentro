"""For whoever runs Dentro, from their own computer:  python -m dentro_api.admin --help"""

import argparse
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .db import get_engine
from .models import Invite, Place, Use
from .routes import get_keys
from .security import new_code
from .storage import get_storage


def invite(session: Session, label: str, places_per_day: int, days: int | None) -> str:
    """The code is shown this once: the database only keeps its digest."""
    code = new_code()
    new = Invite(code=get_keys().code(code), label=label, places_per_day=places_per_day)
    new.expires_at = func.now() + timedelta(days=days) if days else None
    session.add(new)
    session.commit()
    return code


def revoke(session: Session, invite_id: UUID) -> bool:
    stop = update(Invite).where(Invite.id == invite_id, Invite.revoked_at.is_(None)).values(revoked_at=func.now())
    done = session.scalar(stop.returning(Invite.id))
    session.commit()
    return done is not None


def summary(session: Session) -> list[str]:
    lines = []
    for one in session.scalars(select(Invite).order_by(Invite.created_at)):
        state = "revoked" if one.revoked_at else f"until {one.expires_at:%Y-%m-%d}" if one.expires_at else "no end"
        lines.append(f"{one.id}  {one.places_per_day}/day  {state}  {one.label}")
    today = session.scalar(select(func.count(Use.id)).where(Use.created_at > func.now() - timedelta(days=1)))
    count, stored = session.execute(
        select(func.count(Place.id), func.coalesce(func.sum(Place.video_bytes + Place.scene_bytes), 0))
    ).one()
    return [*lines, f"{today} places in the last day, {count} in total, {int(stored) / 1e6:.0f} MB stored"]


def main() -> None:
    parser = argparse.ArgumentParser(prog="dentro_api.admin", description="Invites and storage.")
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("invite", help="create an invite code")
    new.add_argument("label", help="a note to recognise it, such as neighbours")
    new.add_argument("--places-per-day", type=int, default=2)
    new.add_argument("--days", type=int, help="how long it works; for ever by default")
    commands.add_parser("list", help="invites, and how much is in use")
    commands.add_parser("revoke", help="stop an invite").add_argument("id", type=UUID)
    storage = commands.add_parser("prepare-storage", help="create the bucket and let the pages use it")
    storage.add_argument("origins", nargs="+", metavar="ORIGIN", help="such as https://dentro.example")
    args = parser.parse_args()

    if args.command == "prepare-storage":
        get_storage().prepare(args.origins)
        return print("Ready.")
    with Session(get_engine()) as session:
        match args.command:
            case "invite":
                print(invite(session, args.label, args.places_per_day, args.days))
            case "list":
                print("\n".join(summary(session)))
            case "revoke":
                print("Revoked." if revoke(session, args.id) else "No such invite, or already revoked.")


if __name__ == "__main__":
    main()
