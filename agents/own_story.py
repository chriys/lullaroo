"""Story Keeper — prepares a story the director wrote, without changing it."""

from __future__ import annotations

import re

from agents.base import AgentContext, system_for
from core.logging import get_logger
from memory.models import ConceptLead, SeriesConcept, StoryPerson, StoryPlan

logger = get_logger("lullaroo.agents.own_story")

ENGINE_ID = "own-story"
ROLE = "Story Keeper"
DETAIL = """A person has trusted you with a story of their own: something they lived, or something
they made up. You prepare it for audio production. You are its keeper, not its author.
- Keep the people, names, ages, places, events, their order and the ending as told.
- Never add a twist, a secret, a romance, a villain or a lesson the story does not have.
- When the story does not say something, leave the field empty rather than invent it.
- Never write sexual or romantic content involving anyone under 18."""


async def run(
    ctx: AgentContext,
    *,
    story: str,
    title: str,
    audience: str,
    platform: str,
    target_length_minutes: int,
    season_length: int,
    notes: str,
) -> SeriesConcept:
    if ctx.demo:
        plan = demo_plan(story, title, season_length)
    else:
        plan = await _plan(
            ctx,
            story=story,
            title=title,
            audience=audience,
            minutes=target_length_minutes,
            season_length=season_length,
            notes=notes,
        )
    return SeriesConcept(
        engine_id=ENGINE_ID,
        title=title or plan.title,
        logline=plan.logline,
        promise=plan.logline,
        premise=plan.premise,
        genre=plan.genre,
        tone=plan.tone,
        audience=audience,
        platform=platform,
        format=f"{platform} · {target_length_minutes} min",
        rating=plan.rating,
        heat=plan.heat,
        tension=plan.tension,
        humor=plan.humor,
        target_length_minutes=target_length_minutes,
        # The story decides: a season is never longer than the parts it has.
        season_length=len(plan.episodes),
        season_question=plan.season_question,
        episode_loop="Each episode tells the next part of the story, in the order it happened.",
        season_arc=plan.episodes,
        world_rules=plan.facts,
        motifs=plan.motifs,
        leads=[
            ConceptLead(
                name=person.name,
                role=person.role,
                age=person.age,
                archetype=person.portrait,
                want=person.want,
                chemistry=person.bond,
                speech=person.speech,
            )
            for person in plan.people
        ],
        visual_signature=plan.visual_signature,
        voice_signature=plan.voice_signature,
        content_notes=plan.content_notes,
        source_story=story,
    )


async def _plan(
    ctx: AgentContext,
    *,
    story: str,
    title: str,
    audience: str,
    minutes: int,
    season_length: int,
    notes: str,
) -> StoryPlan:
    parts = "1 episode" if season_length == 1 else f"{season_length} episodes"
    user = f"""THE STORY, IN THE DIRECTOR'S WORDS
<<<
{story}
>>>

WORKING TITLE: {title or "none: propose one that fits, in the story's own spirit"}
AUDIENCE: {audience}
LENGTH: {parts} of about {minutes} minutes
DIRECTOR'S NOTES: {notes or "None."}

TASK
Prepare this story for production.
- episodes: exactly {season_length} {"entry" if season_length == 1 else "entries"}. Together they
  cover the whole story once, from its beginning to its real ending, in the order it is told.
  Each says in 2-3 sentences what happens in that part, and nothing the story does not tell.
- facts: 3-10 precise facts (who, where, when, family ties, what is known by whom) that no
  episode may contradict.
- people: the people who matter, the most present first. If the story is told as "I" and
  never names that person, name them by their place in it ("The Grandson", "Le Petit-fils"),
  never "Narrator", which is the name of the show's own voice.
- heat (romance), tension and humor: 0-5, measured in the story, not wished for.
- visual_signature: palette, light and places seen in the story, in English, for image models.
- voice_signature: how the narration and the sound around it should feel.
Return the required JSON object only."""
    question = user
    for attempt in (1, 2):
        plan = await ctx.llm.generate_json(
            node="own_story",
            system=system_for(ROLE, DETAIL),
            user=question,
            schema=StoryPlan,
            temperature=0.4,
            max_tokens=5000,
        )
        if len(plan.episodes) == season_length:
            break
        logger.warning(
            "story split into %d part(s) instead of %d (attempt %d)",
            len(plan.episodes),
            season_length,
            attempt,
        )
        question = (
            f"{user}\n\nYour last answer had {len(plan.episodes)} episodes. "
            f"Return exactly {season_length}."
        )
    return plan


def demo_plan(story: str, title: str, season_length: int) -> StoryPlan:
    """Without a writing model: the story itself, cut into even parts."""
    sentences = [part for part in re.split(r"(?<=[.!?…])\s+", " ".join(story.split())) if part]
    count = max(1, min(season_length, len(sentences)))
    bounds = [round(index * len(sentences) / count) for index in range(count + 1)]
    episodes = [
        " ".join(sentences[start:end])[:600] for start, end in zip(bounds, bounds[1:], strict=False)
    ]
    return StoryPlan(
        title=title or " ".join(sentences[0].split()[:6]).rstrip(".,!?…"),
        logline=sentences[0][:300],
        premise=" ".join(sentences[:3])[:800],
        genre="Personal story",
        tone="Warm, close, honest",
        season_question="How does it end?",
        episodes=episodes,
        people=[StoryPerson(name="Sam", role="lead", portrait="The person this happened to.")],
    )
