from dataclasses import dataclass


@dataclass(frozen=True)
class EvaluationRequest:
    model_name: str
    dataset_split: str
