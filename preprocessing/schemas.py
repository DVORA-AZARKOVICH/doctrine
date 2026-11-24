from pydantic import BaseModel, Field
from typing import List, Optional, Literal

class ContextMetadata(BaseModel):
    source_file: str = Field(description="The name of the source PDF document")
    chapter: Optional[str] = Field(description="The chapter or section title where the information was found")
    page_number: int = Field(description="The physical page number in the document")

class BattleDrill(BaseModel):
    metadata: ContextMetadata
    drill_name: str = Field(description="The specific name of the battle drill")
    trigger: str = Field(description="The event that initiates the drill")
    immediate_actions: List[str] = Field(description="The mandatory immediate actions to execute")

class TacticalProcedure(BaseModel):
    metadata: ContextMetadata
    procedure_name: str = Field(description="The name of the tactical procedure (e.g., Troop-Leading Procedures, Passage of Lines)")
    steps: List[str] = Field(description="The chronological steps to execute the procedure")
    safety_considerations: Optional[List[str]] = Field(description="Any mentioned safety or fratricide avoidance considerations", default=None)

class SustainmentInfo(BaseModel):
    metadata: ContextMetadata
    category: str = Field(description="The category of sustainment (e.g., Logistics, Maintenance, Medical, Classes of Supply)")
    instructions: List[str] = Field(description="The procedural instructions or guidelines for this sustainment category")
    planning_factors: Optional[List[str]] = Field(description="Specific metrics, load quantities, or planning considerations", default=None)

class BattleDrillList(BaseModel):
    drills: List[BattleDrill]

class TacticalProcedureList(BaseModel):
    procedures: List[TacticalProcedure]

class SustainmentInfoList(BaseModel):
    sustainment_info: List[SustainmentInfo]

class ChapterExtraction(BaseModel):
    battle_drills: List[BattleDrill]
    tactical_procedures: List[TacticalProcedure]
    sustainment_info: List[SustainmentInfo]


# --- Graph extraction (Stage 2) --------------------------------------------
# Claude pulls the concept graph out of each chapter: the doctrinal entities it
# names (operations, tasks, formations, ...) and the relations the text asserts
# between them. build_graph.py MERGEs these into Neo4j as :Entity nodes and
# :RELATES_TO edges (edges gated by confidence — see RELATES_TO_MIN_CONFIDENCE).

EntityType = Literal[
    "operation",       # e.g. offense, defense, movement to contact
    "task",            # e.g. attack, ambush, screen, breach
    "formation",       # e.g. wedge, line, column, echelon
    "weapon_system",   # e.g. main gun, coax, TOW
    "echelon",         # e.g. platoon, section, company
    "terrain",         # e.g. urban, restricted, key terrain
    "other",
]

class Entity(BaseModel):
    name: str = Field(
        description="The canonical doctrinal name of the concept, lowercased and "
                    "singular where natural (e.g. 'offensive task', 'wedge "
                    "formation', 'movement to contact'). This is the node key, so "
                    "keep it consistent across mentions."
    )
    entity_type: EntityType = Field(description="The category of the concept.")
    aliases: List[str] = Field(
        default_factory=list,
        description="Other surface forms used for the same concept in the text "
                    "(abbreviations, synonyms). Empty if none.",
    )

class Relation(BaseModel):
    source_entity: str = Field(description="The 'name' of the source entity (must match an Entity.name).")
    target_entity: str = Field(description="The 'name' of the target entity (must match an Entity.name).")
    relation: str = Field(
        description="A short verb phrase for the directed relation as the text "
                    "asserts it (e.g. 'is a type of', 'is used during', "
                    "'precedes', 'requires')."
    )
    confidence: float = Field(
        ge=0.0, le=1.0,
        description="0-1: how directly the CHAPTER TEXT supports this relation. "
                    "1.0 = stated explicitly; lower = inferred. Be strict — only "
                    "high-confidence relations are kept.",
    )
    evidence: str = Field(
        description="A short verbatim quote or close paraphrase from the text "
                    "that supports the relation."
    )

class GraphExtraction(BaseModel):
    """Per-chapter concept-graph extraction — the output_format target."""
    entities: List[Entity]
    relations: List[Relation]


# --- Stage 3: cross-echelon decomposition verification ----------------------
# One call per higher-echelon heading: given its text and up to 5 candidate
# headings from the next echelon down, say which candidates the lower echelon
# carries out AS PART OF the higher-echelon task, with a quote from each side.

class CandidateVerdict(BaseModel):
    candidate: int = Field(description="Index of the candidate (0-based) as listed in the input.")
    executes: bool = Field(
        description="True only if the lower-echelon heading describes how the "
                    "subordinate unit carries out (part of) the higher-echelon "
                    "task — not merely the same topic at another echelon."
    )
    confidence: float = Field(ge=0.0, le=1.0, description="Be strict: 1.0 = the texts state it.")
    evidence_parent: str = Field(description="Short verbatim quote from the HIGHER-echelon text.")
    evidence_child: str = Field(description="Short verbatim quote from the LOWER-echelon text.")


class DecompositionVerdict(BaseModel):
    verdicts: List[CandidateVerdict]


# --- LLM-as-a-judge --------------------------------------------------------

class JudgeVerdict(BaseModel):
    """Structured verdict from the LLM judge on one answer.

    Scores are 1-5 (5 = best). faithfulness/completeness apply to in-corpus
    questions; grounding_correct is the pass/fail for whether the agent handled
    the in-corpus-vs-out-of-corpus decision correctly.
    """
    faithfulness: int = Field(
        description="1-5: are ALL claims in the answer supported by the retrieved "
                    "chunks? 5 = fully grounded, no invented facts; 1 = hallucinated."
    )
    faithfulness_reason: str = Field(
        description="Brief justification; name any unsupported claim if present."
    )
    completeness: int = Field(
        description="1-5: does the answer address the whole question? "
                    "5 = complete; 1 = misses the point. Use 0 if not applicable "
                    "(out-of-corpus questions)."
    )
    completeness_reason: str = Field(description="Brief justification.")
    grounding_correct: bool = Field(
        description="True if the agent did the right thing about corpus coverage: "
                    "answered an in-corpus question, OR correctly declined an "
                    "out-of-corpus one. False if it invented an out-of-corpus "
                    "answer or wrongly refused an in-corpus one."
    )
    grounding_reason: str = Field(description="Brief justification.")
    echelon_attribution_correct: bool = Field(
        default=True,
        description="For cross-echelon answers only (otherwise true): does the "
                    "answer attribute each statement to the right echelon, never "
                    "presenting one echelon's doctrine (e.g. company team) as "
                    "another's (e.g. tank platoon)? False if any echelon is "
                    "conflated or mis-cited; true if single-echelon or correct."
    )
    echelon_attribution_reason: str = Field(
        default="",
        description="Brief justification; name any mis-attribution. Empty if the "
                    "question is not cross-echelon."
    )
