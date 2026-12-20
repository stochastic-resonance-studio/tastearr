from fastapi import APIRouter, Depends
from sqlmodel import Session, select
from tastearr.db import get_session
from tastearr.models import Suggestion, BannedArtist

router = APIRouter()


@router.get("/artists.json")
def feed(session: Session = Depends(get_session)):
    banned = {b.artist_mbid for b in session.exec(select(BannedArtist)).all()}
    rows = session.exec(select(Suggestion).where(Suggestion.state == "approved")).all()
    return [{"MusicBrainzId": r.artist_mbid, "ArtistName": r.artist_name}
            for r in rows if r.artist_mbid not in banned]
