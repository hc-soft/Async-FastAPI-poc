"""
matching_generator.models
-------------------------

Data models for the matching generator.
Minimal dataclasses used by the processor.
"""

from dataclasses import dataclass
from typing import List, Dict


@dataclass
class MatchItem:
    id: str
    score: float
    explanations: List[str]
    breakdown: Dict[str, float]

    def to_dict(self):
        return { "id":self.id, "score":self.score, "explanations":self.explanations, "breakdown":self.breakdown}

    def __str__(self):
        return f"{{ id={self.id}, score={self.score}, explanations={self.explanations}, breakdown={self.breakdown}}}"

@dataclass
class Matches:
    matches: List[MatchItem]

    def to_dict(self):
        return { "matches": [match.to_dict() for match in self.matches] }