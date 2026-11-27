"""Concept generation and scaffold contracts."""

from __future__ import annotations

import pytest

from agents import concept_strategist
from agents.base import AgentContext
from agents.demo import demo_outlines, demo_script
from api.genres import GENRE_ENGINES, get_genre
from core.config import Settings
from core.llm import LLMGateway
from memory.models import EpisodeBrief, SeriesBible


def ctx() -> AgentContext:
    settings = Settings(demo_mode="on")
    return AgentContext(settings=settings, llm=LLMGateway(settings))


def test_catalog_has_core_engines() -> None:
    ids = {engine["id"] for engine in GENRE_ENGINES}
    for expected in (
        "romance-mystery",
        "romance-thriller",
        "revenge-social-commentary",
        "supernatural-romance",
        "crime-emotional",
        "influencer-mystery",
        "romantasy-court",
    ):
        assert expected in ids
        assert get_genre(expected) is not None


@pytest.mark.asyncio
async def test_demo_concepts_are_valid_and_distinct() -> None:
    engine = get_genre("influencer-mystery")
    assert engine is not None
    concepts = await concept_strategist.run(
        ctx(),
        engines=[engine],
        audience="Gen Z · 18–24",
        platform="Serialized audio drama",
        target_length_minutes=12,
        season_length=8,
        heat=3,
        tension=5,
        humor=3,
        notes="A creator house with one dead group chat.",
        count=3,
    )
    assert len(concepts) == 3
    assert len({concept.title for concept in concepts}) == 3
    for concept in concepts:
        assert concept.engine_id == "influencer-mystery"
        assert len(concept.leads) >= 2
        assert len(concept.season_arc) >= 4
        assert len(concept.world_rules) >= 3
        assert concept.scores.overall > 0


def test_demo_writer_respects_series_world() -> None:
    series = SeriesBible(
        title="The Dead Group Chat",
        engine_id="influencer-mystery",
        genre="Digital mystery",
        tone="Bright, paranoid, screen-lit",
        visual_signature="Ring lights and phone glow.",
    )
    brief = EpisodeBrief(
        formula="Influencer mystery",
        goal="Open the dead group chat and make one friend lie about it.",
        target_length_minutes=12,
        tone="Bright, paranoid, screen-lit",
    )
    candidates = demo_outlines(
        brief=brief,
        series=series,
        characters=concept_strategist.concept_to_characters(
            concept_strategist.demo_concepts(
                engines=[get_genre("influencer-mystery")],
                audience="Gen Z · 18–24",
                platform="Serialized audio drama",
                target_length_minutes=12,
                season_length=8,
                heat=3,
                tension=5,
                humor=3,
                notes="",
                count=1,
            )[0]
        ),
        history=[],
        iteration=1,
        feedback="",
        count=1,
    )
    script = demo_script(
        brief=brief,
        series=series,
        characters=concept_strategist.concept_to_characters(
            concept_strategist.demo_concepts(
                engines=[get_genre("influencer-mystery")],
                audience="Gen Z · 18–24",
                platform="Serialized audio drama",
                target_length_minutes=12,
                season_length=8,
                heat=3,
                tension=5,
                humor=3,
                notes="",
                count=1,
            )[0]
        ),
        outline=candidates.candidates[0],
    )
    assert "CAUSEWAY" not in script.upper()
    assert "CREATOR HOUSE" in script.upper()


@pytest.mark.asyncio
async def test_concept_scaffolds_bible_and_cast() -> None:
    engine = get_genre("romance-thriller")
    assert engine is not None
    concept = (
        await concept_strategist.run(
            ctx(),
            engines=[engine],
            audience="Gen Z · 18–24",
            platform="Serialized audio drama",
            target_length_minutes=15,
            season_length=8,
            heat=5,
            tension=5,
            humor=1,
            notes="",
            count=1,
        )
    )[0]
    bible = concept_strategist.concept_to_bible(concept)
    characters = concept_strategist.concept_to_characters(concept)
    assert bible.title == concept.title
    assert bible.engine_id == "romance-thriller"
    assert bible.season_question == concept.season_question
    assert len(characters.characters) == len(concept.leads)
    assert all(character.voice for character in characters.characters)
    assert all(character.age for character in characters.characters)
